"""Small but genuine files of the kinds an Employee might upload."""

import io
import zipfile
from pathlib import Path

_SAMPLES = Path(__file__).parent.parent / "samples"


def sample(name: str) -> bytes:
    """
    A real file from tests/samples. Ghostscript made handbook.pdf from
    PostScript text, and scan.pdf by rendering it as an image, so scan.pdf
    has no text; pypdf encrypted handbook.pdf as protected.pdf, which opens
    only with the password "secret", and as restricted.pdf, which opens with
    none but restricts what a reader may do. pandoc made handbook.docx from
    Markdown, its table included.
    """
    return (_SAMPLES / name).read_bytes()


# A one-page PDF with text
PDF = sample("handbook.pdf")

# The text of handbook.pdf, as it is extracted
HANDBOOK_PDF_TEXT = (
    "Sabbatical policy\n"
    "After five years every Employee may take a sabbatical of eight weeks.\n"
    "Ask your manager three months ahead."
)

# The OLE2 signature legacy Word .doc files start with
LEGACY_DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 504


def _zip(entries: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in entries.items():
            archive.writestr(name, text)
    return buffer.getvalue()


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Override PartName="/word/document.xml" ContentType="application/'
    'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)

DOCX = _zip(
    {
        "[Content_Types].xml": _CONTENT_TYPES,
        "word/document.xml": (
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hello</w:t>'
            "</w:r></w:p></w:body></w:document>"
        ),
    }
)

# A macro-enabled Word document, which carries code a .docx cannot
DOCM = _zip(
    {
        "[Content_Types].xml": _CONTENT_TYPES.replace(
            "officedocument.wordprocessingml.document.main",
            "ms-word.document.macroEnabled.main",
        ),
        "word/document.xml": "<w:document/>",
        "word/vbaProject.bin": "macro",
    }
)

# A zip, like a .docx, but a spreadsheet
XLSX = _zip(
    {
        "[Content_Types].xml": _CONTENT_TYPES.replace("word", "xl"),
        "xl/workbook.xml": "<workbook/>",
    }
)

# How Word saves a .docx with a password: an OLE2 container, not a zip,
# holding the encrypted package in a stream of this name
ENCRYPTED_DOCX = LEGACY_DOC + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 64

# A .docx that declares a main document but whose main document is cut off
DOCX_WITHOUT_XML = _zip(
    {
        "[Content_Types].xml": _CONTENT_TYPES,
        "word/document.xml": "<w:document><w:body><w:p>",
    }
)
