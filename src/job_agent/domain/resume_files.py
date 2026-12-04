from io import BytesIO
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_PAGES = 30
MAX_EXTRACTED_CHARACTERS = 150_000
MAX_DOCX_EXPANDED_BYTES = 25 * 1024 * 1024
MAX_DOCX_MEMBERS = 2_000


class ResumeFileError(ValueError):
    """Raised when an uploaded resume cannot be safely or usefully parsed."""


class UnsupportedResumeFileError(ResumeFileError):
    """Raised when an uploaded file extension is not supported."""


def sanitize_filename(filename: str | None) -> str:
    basename = PurePosixPath((filename or "resume").replace("\\", "/")).name
    cleaned = "".join(character for character in basename if character.isprintable())
    return cleaned[:255] or "resume"


def extract_resume_text(filename: str, content: bytes) -> str:
    if not content:
        raise ResumeFileError("The uploaded resume is empty.")
    if len(content) > MAX_RESUME_BYTES:
        raise ResumeFileError("Resume files must be 5 MB or smaller.")

    suffix = PurePosixPath(filename.casefold()).suffix
    if suffix == ".pdf":
        text = _extract_pdf(content)
    elif suffix == ".docx":
        text = _extract_docx(content)
    else:
        raise UnsupportedResumeFileError("Unsupported file type. Upload a PDF or DOCX resume.")

    normalized = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not normalized:
        raise ResumeFileError(
            "No selectable text was found. Scanned/image-only resumes are not supported yet."
        )
    if len(normalized) > MAX_EXTRACTED_CHARACTERS:
        raise ResumeFileError("The extracted resume text exceeds the supported size.")
    return normalized


def _extract_pdf(content: bytes) -> str:
    if b"%PDF-" not in content[:1024]:
        raise ResumeFileError("The uploaded file does not appear to be a valid PDF.")
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise ResumeFileError("Password-protected PDF resumes are not supported.")
        if len(reader.pages) > MAX_RESUME_PAGES:
            raise ResumeFileError(f"Resume PDFs must have {MAX_RESUME_PAGES} pages or fewer.")
        chunks = [page.extract_text() or "" for page in reader.pages]
    except ResumeFileError:
        raise
    except (PdfReadError, ValueError, EOFError) as error:
        raise ResumeFileError(
            "The PDF could not be read. Please check the file and try again."
        ) from error
    return "\n".join(chunks)


def _extract_docx(content: bytes) -> str:
    try:
        with ZipFile(BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > MAX_DOCX_MEMBERS:
                raise ResumeFileError("The DOCX contains too many internal files.")
            if sum(member.file_size for member in members) > MAX_DOCX_EXPANDED_BYTES:
                raise ResumeFileError("The expanded DOCX exceeds the supported size.")
            if (
                "[Content_Types].xml" not in archive.namelist()
                or "word/document.xml" not in archive.namelist()
            ):
                raise ResumeFileError("The uploaded file is not a valid DOCX document.")
        document = Document(BytesIO(content))
    except ResumeFileError:
        raise
    except (
        AttributeError,
        BadZipFile,
        KeyError,
        PackageNotFoundError,
        SyntaxError,
        ValueError,
    ) as error:
        raise ResumeFileError(
            "The DOCX could not be read. Please check the file and try again."
        ) from error

    paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))
    return "\n".join(paragraphs)
