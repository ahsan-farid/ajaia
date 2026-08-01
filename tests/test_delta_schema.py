"""Validation of document content arriving from the browser.

Document content is untrusted input that gets written to the database and later
rendered for anyone the document is shared with, so the allowlist in
app.schemas.validate_delta is a security boundary, not just a data-hygiene step.
"""

import pytest

from app.errors import ApiError
from app.schemas import clean_title, empty_delta, validate_delta


def test_accepts_a_realistic_document():
    delta = {
        "ops": [
            {"insert": "Title"},
            {"insert": "\n", "attributes": {"header": 1}},
            {"insert": "bold", "attributes": {"bold": True}},
            {"insert": " and "},
            {"insert": "italic", "attributes": {"italic": True}},
            {"insert": "\n"},
            {"insert": "item"},
            {"insert": "\n", "attributes": {"list": "bullet", "indent": 1}},
        ]
    }
    assert validate_delta(delta) == delta


def test_empty_delta_is_valid():
    assert validate_delta(empty_delta()) == empty_delta()


@pytest.mark.parametrize(
    "bad,reason",
    [
        ("a string", "not an object"),
        ({}, "missing ops"),
        ({"ops": "nope"}, "ops not a list"),
        ({"ops": ["plain string"]}, "op not an object"),
        ({"ops": [{"delete": 3}]}, "delete op in a stored document"),
        ({"ops": [{"retain": 3}]}, "retain op in a stored document"),
    ],
)
def test_rejects_malformed_structure(bad, reason):
    with pytest.raises(ApiError) as exc:
        validate_delta(bad)
    assert exc.value.status_code in (413, 422), reason


def test_rejects_unknown_attributes():
    """An attribute our toolbar cannot produce must not reach the database."""
    with pytest.raises(ApiError):
        validate_delta({"ops": [{"insert": "x", "attributes": {"onclick": "steal()"}}]})


@pytest.mark.parametrize(
    "attributes",
    [
        {"header": 9},          # only h1-h3 supported
        {"header": "1"},        # wrong type
        {"list": "checked"},    # not a list style we render
        {"indent": -1},
        {"indent": 99},
        {"bold": "yes"},        # must be a real boolean
        {"bold": False},        # absent means not bold; False is not sent by Quill
        {"link": "javascript:alert(1)"},
    ],
)
def test_rejects_bad_attribute_values(attributes):
    with pytest.raises(ApiError):
        validate_delta({"ops": [{"insert": "x", "attributes": attributes}]})


def test_rejects_embeds():
    """Images/video are out of scope; storing them unvalidated would be a hole."""
    with pytest.raises(ApiError) as exc:
        validate_delta({"ops": [{"insert": {"image": "https://example.com/a.png"}}]})
    assert exc.value.status_code == 422


def test_rejects_oversized_document():
    huge = {"ops": [{"insert": "x" * 2_000_000}]}
    with pytest.raises(ApiError) as exc:
        validate_delta(huge)
    assert exc.value.status_code == 413


def test_rejects_too_many_ops():
    with pytest.raises(ApiError) as exc:
        validate_delta({"ops": [{"insert": "a"} for _ in range(20_001)]})
    assert exc.value.status_code == 413


def test_strips_empty_attribute_objects():
    """`attributes: {}` is noise; normalise it away rather than storing it."""
    result = validate_delta({"ops": [{"insert": "x", "attributes": {}}]})
    assert result == {"ops": [{"insert": "x"}]}


def test_script_text_is_preserved_not_executed():
    """Text that looks like markup stays literal text.

    Because we store Delta rather than HTML, `</script>` is just characters. The
    template's tojson_safe filter escapes it at render time.
    """
    delta = {"ops": [{"insert": "</script><img onerror=alert(1)>"}]}
    assert validate_delta(delta) == delta


class TestCleanTitle:
    def test_collapses_whitespace(self):
        assert clean_title("  My   Document  ") == "My Document"

    def test_blank_falls_back(self):
        assert clean_title("") == "Untitled document"
        assert clean_title("   ") == "Untitled document"
        assert clean_title(None) == "Untitled document"

    def test_custom_fallback_preserves_existing_title(self):
        assert clean_title("  ", fallback="Previous") == "Previous"

    def test_truncates_to_max_length(self):
        assert len(clean_title("x" * 500)) == 200
