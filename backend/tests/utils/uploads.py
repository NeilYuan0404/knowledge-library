"""Small but genuine files of the kinds an Employee might upload."""

import io
import zipfile

# A one-page PDF; the trailing byte checks nothing is trimmed or re-encoded
PDF = (
    b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
    b"1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n"
    b"2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n"
    b"3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]>> endobj\n"
    b"trailer <</Root 1 0 R>>\n%%EOF\n\x00"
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
