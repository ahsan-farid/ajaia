"""File-import fidelity.

The bar for import is not "text came through" but "formatting survived". These tests
assert on the Delta structure, including the detail that is easy to get wrong: in
Quill's model, block formatting (heading, list) belongs on the newline that ends a
line, not on the text itself.
"""

import io

import pytest
from docx import Document as DocxDocument

from app.importers import (
    UnsupportedFileError,
    extension_of,
    import_to_delta,
    is_supported,
    title_from_filename,
)


def line_attrs(delta):
    """Block attributes, in order, for every line in the delta."""
    return [op.get("attributes", {}) for op in delta["ops"] if op["insert"].endswith("\n")]


def text_of(delta):
    return "".join(op["insert"] for op in delta["ops"])


def formatted_runs(delta):
    return [(op["insert"], op["attributes"]) for op in delta["ops"] if op.get("attributes") and not op["insert"].endswith("\n")]


# --------------------------------------------------------------------------- .txt


def test_plaintext_keeps_line_structure():
    delta = import_to_delta("notes.txt", b"first line\nsecond line\n")
    assert text_of(delta) == "first line\nsecond line\n"
    assert line_attrs(delta) == [{}, {}]


def test_plaintext_handles_windows_line_endings():
    delta = import_to_delta("notes.txt", b"one\r\ntwo\r\n")
    assert text_of(delta) == "one\ntwo\n"


def test_plaintext_decodes_utf8_and_bom():
    delta = import_to_delta("notes.txt", "﻿café — ok\n".encode("utf-8"))
    assert "café — ok" in text_of(delta)


def test_undecodable_bytes_do_not_crash():
    delta = import_to_delta("notes.txt", b"\xff\xfe\x00bad bytes")
    assert isinstance(text_of(delta), str)


# --------------------------------------------------------------------------- .md


def test_markdown_headings_land_on_the_newline():
    delta = import_to_delta("doc.md", b"# One\n\n## Two\n\n### Three\n")
    assert line_attrs(delta) == [{"header": 1}, {"header": 2}, {"header": 3}]
    assert "One" in text_of(delta)


def test_markdown_inline_formatting_becomes_run_attributes():
    delta = import_to_delta("doc.md", b"Some **bold** and *italic* words.\n")
    runs = dict((t, a) for t, a in formatted_runs(delta))
    assert runs["bold"] == {"bold": True}
    assert runs["italic"] == {"italic": True}


def test_markdown_bullet_and_ordered_lists():
    delta = import_to_delta("doc.md", b"- a\n- b\n\n1. x\n2. y\n")
    assert line_attrs(delta) == [
        {"list": "bullet"},
        {"list": "bullet"},
        {"list": "ordered"},
        {"list": "ordered"},
    ]


def test_markdown_nested_list_gets_indent():
    delta = import_to_delta("doc.md", b"- top\n  - nested\n")
    attrs = line_attrs(delta)
    assert attrs[0] == {"list": "bullet"}
    assert attrs[1] == {"list": "bullet", "indent": 1}


def test_markdown_deep_heading_collapses_to_h3():
    """We only render h1-h3, so h4+ must clamp rather than emit an invalid level."""
    delta = import_to_delta("doc.md", b"##### deep\n")
    assert line_attrs(delta) == [{"header": 3}]


def test_markdown_link_keeps_visible_text():
    delta = import_to_delta("doc.md", b"See [the docs](https://example.com) here.\n")
    assert "the docs" in text_of(delta)
    assert "https://example.com" not in text_of(delta)


def test_markdown_extension_variants_are_accepted():
    for name in ("a.md", "a.markdown", "A.MD"):
        assert is_supported(name), name


# --------------------------------------------------------------------------- .docx


def build_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Report Title", level=1)
    paragraph = doc.add_paragraph("plain ")
    bold = paragraph.add_run("bold")
    bold.bold = True
    paragraph.add_run(" then ")
    underlined = paragraph.add_run("underlined")
    underlined.underline = True
    italic = paragraph.add_run(" and italic")
    italic.italic = True
    doc.add_heading("Section", level=2)
    doc.add_paragraph("first bullet", style="List Bullet")
    doc.add_paragraph("second bullet", style="List Bullet")
    doc.add_paragraph("first number", style="List Number")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_docx_preserves_headings_and_lists():
    delta = import_to_delta("Report.docx", build_docx())
    attrs = line_attrs(delta)
    assert {"header": 1} in attrs
    assert {"header": 2} in attrs
    assert attrs.count({"list": "bullet"}) == 2
    assert {"list": "ordered"} in attrs


def test_docx_preserves_inline_formatting():
    delta = import_to_delta("Report.docx", build_docx())
    runs = dict((t, a) for t, a in formatted_runs(delta))
    assert runs["bold"] == {"bold": True}
    assert runs["underlined"] == {"underline": True}
    assert runs[" and italic"] == {"italic": True}


def test_docx_keeps_all_text():
    text = text_of(import_to_delta("Report.docx", build_docx()))
    for expected in ("Report Title", "plain", "bold", "Section", "first bullet"):
        assert expected in text


def test_corrupt_docx_raises_value_error_with_a_useful_message():
    with pytest.raises(ValueError, match="could not be read"):
        import_to_delta("broken.docx", b"this is definitely not a zip archive")


# --------------------------------------------------------------------------- guards


@pytest.mark.parametrize("name", ["resume.pdf", "sheet.xlsx", "script.js", "image.png", "noextension"])
def test_unsupported_extensions_are_rejected(name):
    assert not is_supported(name)
    with pytest.raises(UnsupportedFileError):
        import_to_delta(name, b"whatever")


def test_extension_matching_is_case_insensitive():
    assert extension_of("REPORT.DOCX") == ".docx"
    assert is_supported("REPORT.DOCX")


def test_double_extension_uses_the_last_one():
    """`payload.docx.pdf` must be treated as a .pdf and rejected."""
    assert extension_of("payload.docx.pdf") == ".pdf"
    assert not is_supported("payload.docx.pdf")


def test_every_import_ends_with_a_newline_op():
    """Quill documents must end in a newline or the last line has no block format."""
    for name, data in [("a.txt", b"x"), ("a.md", b"# x"), ("Report.docx", build_docx())]:
        delta = import_to_delta(name, data)
        assert delta["ops"][-1]["insert"].endswith("\n"), name


def test_empty_file_still_produces_a_valid_delta():
    delta = import_to_delta("empty.txt", b"")
    assert delta["ops"] == [{"insert": "\n"}]


class TestTitleFromFilename:
    @pytest.mark.parametrize(
        "filename,expected",
        [
            ("Q3 Report.docx", "Q3 Report"),
            ("meeting_notes.md", "meeting notes"),
            ("my-draft.txt", "my draft"),
            ("Q3_Report-final.docx", "Q3 Report final"),
        ],
    )
    def test_derives_a_readable_title(self, filename, expected):
        assert title_from_filename(filename) == expected

    def test_falls_back_when_there_is_no_stem(self):
        assert title_from_filename(".txt") == "Imported document"


def test_imported_delta_passes_the_api_validator():
    """Import and browser input share one validation gate; imports must clear it."""
    from app.schemas import validate_delta

    for name, data in [("a.md", b"# H\n\n- **b**\n"), ("Report.docx", build_docx())]:
        delta = import_to_delta(name, data)
        assert validate_delta(delta) == delta, name
