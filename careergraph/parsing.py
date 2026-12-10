"""Read uploaded resumes (PDF / TXT) and validate text input.

Uploaded files are processed in memory only; nothing is written to disk.
"""
from __future__ import annotations

import io
import re

from . import config


class InputError(ValueError):
    """User-facing validation error (shown as a friendly message in the UI)."""


def read_upload(filename: str, data: bytes) -> str:
    """Return plain text from an uploaded .pdf or .txt/.md file."""
    if not data:
        raise InputError("The uploaded file is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise InputError(f"File is larger than {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        text = _pdf_to_text(data)
    elif name.endswith((".txt", ".md")):
        text = _decode(data)
    else:
        raise InputError("Unsupported file type. Please upload a .pdf or .txt resume.")
    return validate_text(text, what="resume")


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise InputError("Could not decode the text file. Save it as UTF-8 and retry.")


def _pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InputError("This PDF is password-protected. Please upload an unlocked copy.")
        pages = [page.extract_text() or "" for page in reader.pages[:10]]
    except InputError:
        raise
    except (PdfReadError, Exception) as exc:  # pypdf raises several error types on bad files
        raise InputError(f"Could not read this PDF ({type(exc).__name__}). Try exporting it again or upload a .txt.") from exc
    text = "\n".join(pages)
    if len(text.strip()) < config.MIN_TEXT_CHARS:
        raise InputError("No selectable text found in this PDF (it may be a scanned image). Upload a text-based PDF or a .txt file.")
    return text


def validate_text(text: str | None, what: str = "text") -> str:
    """Normalise whitespace and enforce size limits."""
    if text is None:
        raise InputError(f"Please provide a {what}.")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < config.MIN_TEXT_CHARS:
        raise InputError(f"The {what} is too short (minimum {config.MIN_TEXT_CHARS} characters).")
    if len(text) > config.MAX_TEXT_CHARS:
        raise InputError(f"The {what} is too long (maximum {config.MAX_TEXT_CHARS:,} characters).")
    return text
