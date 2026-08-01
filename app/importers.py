"""File import: .txt / .md / .docx -> Quill Delta.

Design note worth stating plainly: all three formats converge on a single list of
`Block` objects, and one function turns blocks into a Delta. That means there is one
place where formatting semantics live and one code path to test, instead of three
parallel converters that drift apart.

Supported formats are deliberately narrow (see README). `.docx` is handled with
python-docx, which exposes paragraph styles ("Heading 1", "List Bullet") and per-run
bold/italic/underline - a direct mapping onto Delta attributes. The alternative
(mammoth -> HTML -> parse back to Delta) was rejected: converting to HTML and
re-parsing it loses fidelity and adds an HTML sanitisation problem we otherwise
do not have.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

import mistune
from docx import Document as DocxDocument

SUPPORTED_EXTENSIONS = (".txt", ".md", ".markdown", ".docx")

# Shown in the UI and the README. Kept next to the logic so they cannot disagree.
SUPPORTED_LABEL = ".txt, .md, .docx"

_DOCX_MIMETYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",  # some browsers send this for .docx
    "",
}
_TEXT_MIMETYPES = {
    "text/plain",
    "text/markdown",
    "text/x-markdown",
    "application/octet-stream",
    "",
}


class UnsupportedFileError(Exception):
    """Raised when a file's extension is not one we can import."""


@dataclass
class Run:
    """A span of text with inline formatting."""

    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False

    def attributes(self) -> dict[str, bool]:
        attrs = {}
        if self.bold:
            attrs["bold"] = True
        if self.italic:
            attrs["italic"] = True
        if self.underline:
            attrs["underline"] = True
        return attrs


@dataclass
class Block:
    """A paragraph-level unit: plain text, a heading, or a list item."""

    runs: list[Run] = field(default_factory=list)
    header: Optional[int] = None          # 1, 2, or 3
    list_type: Optional[str] = None       # "bullet" | "ordered"
    indent: int = 0

    def line_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {}
        if self.header:
            attrs["header"] = self.header
        if self.list_type:
            attrs["list"] = self.list_type
        if self.indent:
            attrs["indent"] = self.indent
        return attrs


# --------------------------------------------------------------------------- public API


def extension_of(filename: str) -> str:
    match = re.search(r"(\.[A-Za-z0-9]+)$", filename or "")
    return match.group(1).lower() if match else ""


def is_supported(filename: str) -> bool:
    return extension_of(filename) in SUPPORTED_EXTENSIONS


def import_to_delta(filename: str, data: bytes) -> dict:
    """Convert an uploaded file to a Quill Delta.

    Raises UnsupportedFileError for extensions we do not handle, and ValueError if
    the file is the right extension but unreadable (e.g. a corrupt .docx).
    """
    ext = extension_of(filename)
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileError(
            f"Unsupported file type {ext or '(none)'}. Supported: {SUPPORTED_LABEL}."
        )

    if ext == ".docx":
        blocks = _docx_blocks(data)
    elif ext in (".md", ".markdown"):
        blocks = _markdown_blocks(_decode(data))
    else:
        blocks = _plaintext_blocks(_decode(data))

    return blocks_to_delta(blocks)


def title_from_filename(filename: str) -> str:
    """`Q3 Report.docx` -> `Q3 Report`."""
    ext = extension_of(filename)
    stem = filename[: -len(ext)] if ext else filename
    stem = stem.replace("_", " ").replace("-", " ").strip()
    return " ".join(stem.split()) or "Imported document"


def blocks_to_delta(blocks: Iterable[Block]) -> dict:
    """The one place blocks become a Delta.

    Quill's model: inline runs carry character formats, and the newline that *ends* a
    line carries that line's block format (header/list). Getting this wrong is the
    classic Delta bug - a heading attribute on the text instead of on the newline
    silently does nothing.
    """
    ops: list[dict[str, Any]] = []

    for block in blocks:
        for run in block.runs:
            if not run.text:
                continue
            op: dict[str, Any] = {"insert": run.text}
            attrs = run.attributes()
            if attrs:
                op["attributes"] = attrs
            ops.append(op)

        newline: dict[str, Any] = {"insert": "\n"}
        line_attrs = block.line_attributes()
        if line_attrs:
            newline["attributes"] = line_attrs
        ops.append(newline)

    if not ops:
        ops = [{"insert": "\n"}]

    return {"ops": _merge_adjacent(ops)}


def _merge_adjacent(ops: list[dict]) -> list[dict]:
    """Collapse consecutive ops with identical attributes; keeps stored deltas tidy."""
    merged: list[dict] = []
    for op in ops:
        if merged:
            prev = merged[-1]
            same_attrs = prev.get("attributes") == op.get("attributes")
            # Never merge across a formatted newline: it carries line formatting.
            plain_pair = "\n" not in prev["insert"] and "\n" not in op["insert"]
            if same_attrs and plain_pair:
                prev["insert"] += op["insert"]
                continue
        merged.append(dict(op))
    return merged


# --------------------------------------------------------------------------- decoding


def _decode(data: bytes) -> str:
    """Best-effort text decode. UTF-8 first, then latin-1 which never fails."""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


# --------------------------------------------------------------------------- .txt


def _plaintext_blocks(text: str) -> list[Block]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [Block(runs=[Run(text=line)]) for line in lines] or [Block(runs=[Run("")])]


# --------------------------------------------------------------------------- .docx


_DOCX_HEADING_RE = re.compile(r"heading\s*([1-9])", re.IGNORECASE)


def _docx_blocks(data: bytes) -> list[Block]:
    try:
        document = DocxDocument(io.BytesIO(data))
    except Exception as exc:  # python-docx raises several types for bad zips
        raise ValueError(
            "That .docx file could not be read. It may be corrupt or password protected."
        ) from exc

    blocks: list[Block] = []
    for paragraph in document.paragraphs:
        style_name = (paragraph.style.name if paragraph.style else "") or ""
        block = Block(
            header=_docx_header_level(style_name),
            list_type=_docx_list_type(style_name),
            indent=_docx_indent(style_name),
        )

        for run in paragraph.runs:
            if not run.text:
                continue
            block.runs.append(
                Run(
                    text=run.text,
                    bold=bool(run.bold),
                    italic=bool(run.italic),
                    underline=bool(run.underline),
                )
            )

        # Keep empty paragraphs: they are the author's spacing.
        blocks.append(block)

    return blocks or [Block(runs=[Run("")])]


def _docx_header_level(style_name: str) -> Optional[int]:
    if style_name.lower() == "title":
        return 1
    match = _DOCX_HEADING_RE.search(style_name)
    if not match:
        return None
    # We only support h1-h3; deeper Word headings collapse to h3.
    return min(int(match.group(1)), 3)


def _docx_list_type(style_name: str) -> Optional[str]:
    lowered = style_name.lower()
    if "list number" in lowered or "numbered" in lowered:
        return "ordered"
    if "list bullet" in lowered or "list paragraph" in lowered:
        return "bullet"
    return None


def _docx_indent(style_name: str) -> int:
    """Word encodes nesting in the style name: "List Bullet 2" -> indent 1."""
    match = re.search(r"list (?:bullet|number)\s*(\d)", style_name.lower())
    if match:
        return max(0, min(int(match.group(1)) - 1, 8))
    return 0


# --------------------------------------------------------------------------- .md


def _markdown_blocks(text: str) -> list[Block]:
    """Walk mistune's AST rather than its HTML output.

    mistune can emit an AST directly, which keeps us in structured-data land the whole
    way and avoids ever handling untrusted HTML.
    """
    parser = mistune.create_markdown(renderer=None)
    tokens = parser(text)
    blocks: list[Block] = []
    _walk_markdown(tokens, blocks)
    return blocks or [Block(runs=[Run("")])]


def _walk_markdown(
    tokens: list[dict],
    blocks: list[Block],
    *,
    list_type: Optional[str] = None,
    indent: int = 0,
) -> None:
    for token in tokens or []:
        kind = token.get("type")

        if kind == "heading":
            level = min(int(token.get("attrs", {}).get("level", 1)), 3)
            blocks.append(Block(runs=_inline_runs(token.get("children", [])), header=level))

        elif kind == "paragraph":
            runs = _inline_runs(token.get("children", []))
            blocks.append(Block(runs=runs, list_type=list_type, indent=indent))

        elif kind == "list":
            ordered = bool(token.get("attrs", {}).get("ordered"))
            _walk_markdown(
                token.get("children", []),
                blocks,
                list_type="ordered" if ordered else "bullet",
                indent=indent,
            )

        elif kind == "list_item":
            # A list item's own paragraph inherits the list format; nested lists go deeper.
            for child in token.get("children", []):
                if child.get("type") == "list":
                    nested_ordered = bool(child.get("attrs", {}).get("ordered"))
                    _walk_markdown(
                        child.get("children", []),
                        blocks,
                        list_type="ordered" if nested_ordered else "bullet",
                        indent=min(indent + 1, 8),
                    )
                else:
                    _walk_markdown([child], blocks, list_type=list_type, indent=indent)

        elif kind == "block_text":
            blocks.append(
                Block(
                    runs=_inline_runs(token.get("children", [])),
                    list_type=list_type,
                    indent=indent,
                )
            )

        elif kind == "block_code":
            code = token.get("raw", "")
            for line in code.rstrip("\n").split("\n"):
                blocks.append(Block(runs=[Run(text=line)]))

        elif kind == "block_quote":
            _walk_markdown(token.get("children", []), blocks, list_type=list_type, indent=indent)

        elif kind == "thematic_break":
            blocks.append(Block(runs=[Run(text="---")]))

        elif kind == "blank_line":
            continue

        elif token.get("children"):
            _walk_markdown(token["children"], blocks, list_type=list_type, indent=indent)


def _inline_runs(
    tokens: list[dict], *, bold: bool = False, italic: bool = False, underline: bool = False
) -> list[Run]:
    runs: list[Run] = []
    for token in tokens or []:
        kind = token.get("type")

        if kind == "text":
            runs.append(Run(text=token.get("raw", ""), bold=bold, italic=italic, underline=underline))
        elif kind == "strong":
            runs.extend(_inline_runs(token.get("children", []), bold=True, italic=italic, underline=underline))
        elif kind == "emphasis":
            runs.extend(_inline_runs(token.get("children", []), bold=bold, italic=True, underline=underline))
        elif kind == "codespan":
            runs.append(Run(text=token.get("raw", ""), bold=bold, italic=italic, underline=underline))
        elif kind == "link":
            # Links are out of scope for the toolbar; keep the visible text.
            runs.extend(_inline_runs(token.get("children", []), bold=bold, italic=italic, underline=underline))
        elif kind in ("linebreak", "softbreak"):
            runs.append(Run(text=" ", bold=bold, italic=italic, underline=underline))
        elif token.get("children"):
            runs.extend(_inline_runs(token["children"], bold=bold, italic=italic, underline=underline))
        elif token.get("raw"):
            runs.append(Run(text=token["raw"], bold=bold, italic=italic, underline=underline))

    return runs
