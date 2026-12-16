"""
The file formats an Employee can upload as a Document, and how each is
recognized.

A file is accepted only when its name and its content agree on one of these
formats: a renamed file is not enough. Adding a format means adding an
`UploadFormat` to `FORMATS`; neither the Document model nor the rules for who
can publish and read change.
"""

import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class UploadFormat:
    # How the format is named to the Employee
    name: str
    extension: str
    content_type: str
    is_content: Callable[[bytes], bool]


def _is_pdf(content: bytes) -> bool:
    # Readers tolerate a little junk before the header, within the first KB
    return b"%PDF-" in content[:1024]


def _is_docx(content: bytes) -> bool:
    """
    A zip holding the parts every Word document has. A legacy .doc is not a
    zip at all, and another Office file lacks word/document.xml.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return False
    return {"[Content_Types].xml", "word/document.xml"} <= names


PDF = UploadFormat(
    name="PDF",
    extension=".pdf",
    content_type="application/pdf",
    is_content=_is_pdf,
)
DOCX = UploadFormat(
    name=".docx",
    extension=".docx",
    content_type=(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    is_content=_is_docx,
)

FORMATS: tuple[UploadFormat, ...] = (PDF, DOCX)


def recognize(filename: str, content: bytes) -> UploadFormat | None:
    """The format both the file's name and its content are in, if any."""
    extension = PurePosixPath(filename).suffix.lower()
    for upload_format in FORMATS:
        if extension == upload_format.extension and upload_format.is_content(content):
            return upload_format
    return None


def supported() -> str:
    """The accepted formats as a refusal names them, such as "PDF and .docx"."""
    names = [upload_format.name for upload_format in FORMATS]
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[:-1] else names)
