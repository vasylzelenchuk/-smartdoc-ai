"""Text extraction from stored documents."""

import logging
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

logger = logging.getLogger(__name__)
MAX_PAGES = 20


class TextExtractionError(RuntimeError):
    pass


def extract_pdf_text(path: Path) -> str:
    """Return the text layer of a PDF (empty string for scanned PDFs without text)."""
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise TextExtractionError("The PDF is encrypted.")
        pages = reader.pages[:MAX_PAGES]
        return "\n".join(page.extract_text(extraction_mode="layout") or "" for page in pages)
    except TextExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        logger.warning("PDF text extraction failed for %s: %s", path.name, exc)
        raise TextExtractionError("The PDF could not be read.") from exc
