"""
The file formats an Employee can upload as a Document, and how each is
recognized.

A file is accepted only when its name and its content agree on one of these
formats: a renamed file is not enough. Each format also extracts the file's
text, which Conversations answer from; a file with no text, such as a scanned
PDF, has none to extract and that is not an error. Adding a format means
adding an `UploadFormat`, with its extractor, to `FORMATS`; neither the
Document model, nor the rules for who can publish and read, nor indexing
change.
"""

import io
import logging
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath
from xml.etree import ElementTree

import pypdf

logger = logging.getLogger(__name__)


class UnreadableFile(Exception):
    """The file is in its format, but its text cannot be read."""


class Damaged(UnreadableFile):
    """The file is broken, or not what its format says it should be."""


class PasswordProtected(UnreadableFile):
    """The file opens only with a password, which the library is not given."""


@dataclass(frozen=True)
class UploadFormat:
    # How the format is named to the Employee
    name: str
    extension: str
    content_type: str
    is_content: Callable[[bytes], bool]
    # The file's text, in paragraphs separated by blank lines, or "" when it
    # has none; raises `UnreadableFile` when it cannot be read
    extract_text: Callable[[bytes], str]
    # Whether the file is in this format but locked with a password, which
    # may keep it from passing `is_content`
    is_locked: Callable[[bytes], bool] = lambda content: False


def _is_pdf(content: bytes) -> bool:
    # Readers tolerate a little junk before the header, within the first KB
    return b"%PDF-" in content[:1024]


def _is_docx(content: bytes) -> bool:
    """
    A zip whose declared main part is a plain Word document. A legacy .doc
    is not a zip at all; another Office file, a template, or a macro-enabled
    .docm declares another main part.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if "word/document.xml" not in archive.namelist():
                return False
            # Bounded, so a forged entry cannot claim a huge read
            with archive.open("[Content_Types].xml") as content_types:
                declared = content_types.read(64 * 1024)
    except zipfile.BadZipFile, KeyError:
        return False
    return _DOCX_MAIN_PART in declared


_DOCX_MAIN_PART = (
    b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
)

# Word saves a .docx with a password inside an OLE2 container, as a legacy
# .doc would be, holding the encrypted zip in a stream of this name
_OLE2_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ENCRYPTED_PACKAGE = "EncryptedPackage".encode("utf-16-le")


def _is_encrypted_office_file(content: bytes) -> bool:
    return content.startswith(_OLE2_SIGNATURE) and _ENCRYPTED_PACKAGE in content


def _pdf_text(content: bytes) -> str:
    """
    Each page's text, in order; a page that is only an image has none. A page
    that cannot be read is skipped, so one bad page does not cost the rest of
    the file; a file with no readable page at all is damaged.
    """
    try:
        reader = pypdf.PdfReader(io.BytesIO(content))
        # Many PDFs are encrypted only to restrict printing or copying, and
        # open with an empty password
        if reader.is_encrypted and not reader.decrypt(""):
            raise PasswordProtected
        pages = list(reader.pages)
    except PasswordProtected:
        raise
    # pypdf raises more than its own errors on a malformed file, and a file
    # it chokes on must be refused rather than fail the request
    except Exception:
        logger.warning("Could not read the text of a PDF", exc_info=True)
        raise Damaged
    texts: list[str] = []
    unreadable = 0
    for page in pages:
        try:
            texts.append(page.extract_text())
        except Exception:
            unreadable += 1
            logger.warning("Could not read the text of a PDF page", exc_info=True)
    # No page at all is a broken file, not a file with no text
    if not pages or unreadable == len(pages):
        raise Damaged
    return _paragraphs(texts)


# Word's main namespace, and the elements that carry a paragraph's text
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PARAGRAPH = f"{_W}p"
_TEXT = f"{_W}t"
_TAB = f"{_W}tab"
_BREAKS = (f"{_W}br", f"{_W}cr")

# Far beyond any real document, so a forged zip cannot inflate without end
_MAX_DOCX_XML_BYTES = 64 * 1024 * 1024


def _docx_text(content: bytes) -> str:
    """
    The text of each paragraph of the main document, tables included, in
    order. Deleted tracked changes and field codes are not text, nor are
    headers, footers, and notes, which live in other parts.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            with archive.open("word/document.xml") as part:
                xml = part.read(_MAX_DOCX_XML_BYTES + 1)
        if len(xml) > _MAX_DOCX_XML_BYTES:
            raise Damaged
        # A text box holds paragraphs within a paragraph: each keeps its own
        # text. Expat refuses entity expansion attacks, and ElementTree never
        # loads external entities.
        paragraphs: list[list[str]] = []
        open_paragraphs: list[list[str]] = []
        for event, element in ElementTree.iterparse(
            io.BytesIO(xml), events=("start", "end")
        ):
            if element.tag == _PARAGRAPH:
                if event == "start":
                    paragraphs.append([])
                    open_paragraphs.append(paragraphs[-1])
                else:
                    open_paragraphs.pop()
            elif event == "end" and open_paragraphs:
                if element.tag == _TEXT:
                    open_paragraphs[-1].append(element.text or "")
                elif element.tag == _TAB:
                    open_paragraphs[-1].append("\t")
                elif element.tag in _BREAKS:
                    open_paragraphs[-1].append("\n")
            # What an ended element held is read by now, so the tree is not
            # kept whole while it is parsed
            if event == "end":
                element.clear()
    # Zip/XML libraries raise more than the typed errors above on a forged or
    # truncated part (zlib.error, EOFError, …); treat any failure as Damaged
    # rather than a 500 on upload.
    except Exception as e:
        if isinstance(e, Damaged):
            raise
        logger.warning("Could not read the text of a .docx: %s", type(e).__name__)
        raise Damaged
    return _paragraphs("".join(paragraph) for paragraph in paragraphs)


def _paragraphs(texts: Iterable[str]) -> str:
    """The texts that are not blank, trimmed, as paragraphs."""
    return "\n\n".join(text.strip() for text in texts if text.strip())


PDF = UploadFormat(
    name="PDF",
    extension=".pdf",
    content_type="application/pdf",
    is_content=_is_pdf,
    extract_text=_pdf_text,
)
DOCX = UploadFormat(
    name=".docx",
    extension=".docx",
    content_type=(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    is_content=_is_docx,
    extract_text=_docx_text,
    is_locked=_is_encrypted_office_file,
)

FORMATS: tuple[UploadFormat, ...] = (PDF, DOCX)


def recognize(filename: str, content: bytes) -> UploadFormat | None:
    """
    The format both the file's name and its content are in, if any. A .docx
    saved with a password is not a zip at all, so it raises
    `PasswordProtected` rather than pass for a file in no format.
    """
    extension = PurePosixPath(filename).suffix.lower()
    for upload_format in FORMATS:
        if extension != upload_format.extension:
            continue
        if upload_format.is_locked(content):
            raise PasswordProtected
        if upload_format.is_content(content):
            return upload_format
    return None


def supported() -> str:
    """The accepted formats as a refusal names them, such as "PDF and .docx"."""
    names = [upload_format.name for upload_format in FORMATS]
    return " and ".join([", ".join(names[:-1]), names[-1]] if names[:-1] else names)


def extract_text(content_type: str, content: bytes) -> str:
    """
    The text of a file recognized as the format of this content type, as
    `UploadFormat.extract_text` gives it.
    """
    for upload_format in FORMATS:
        if upload_format.content_type == content_type:
            return upload_format.extract_text(content)
    raise Damaged
