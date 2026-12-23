"""Validation and safe storage of uploaded documents.

The file type is detected from the file content (magic bytes); the client-supplied
content type is ignored and the filename extension must agree with the content.
"""

import hashlib
import re
import secrets
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ALLOWED_TYPES: dict[str, tuple[bytes, tuple[str, ...]]] = {
    # content type: (magic bytes, allowed extensions)
    "application/pdf": (b"%PDF-", (".pdf",)),
    "image/png": (b"\x89PNG\r\n\x1a\n", (".png",)),
    "image/jpeg": (b"\xff\xd8\xff", (".jpg", ".jpeg")),
}
CHUNK_SIZE = 1024 * 1024


class UploadError(ValueError):
    """The upload was rejected; the message is safe to show to the user."""


@dataclass(frozen=True)
class StoredFile:
    original_filename: str
    stored_filename: str
    content_type: str
    size_bytes: int
    sha256: str


def sanitize_filename(raw: str | None) -> str:
    """Return a display-safe filename (no path parts, no control characters)."""
    name = re.split(r"[\\/]", raw or "")[-1]
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip()
    if not name or name in {".", ".."}:
        raise UploadError("The file has no valid name.")
    if len(name) > 255:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 255 - len(ext) - 1] + dot + ext) if dot and len(ext) <= 10 else name[:255]
    return name


def detect_content_type(head: bytes) -> str | None:
    for content_type, (magic, _extensions) in ALLOWED_TYPES.items():
        if head.startswith(magic):
            return content_type
    return None


def save_upload(stream, raw_filename: str | None, upload_dir: Path, max_bytes: int) -> StoredFile:
    """Validate and store an uploaded file stream. Raises UploadError if rejected.

    The file is written to a temporary name and only renamed into place after all
    checks pass, so rejected uploads never leave files behind.
    """
    filename = sanitize_filename(raw_filename)
    extension = Path(filename).suffix.lower()
    allowed_extensions = {ext for _magic, exts in ALLOWED_TYPES.values() for ext in exts}
    if extension not in allowed_extensions:
        raise UploadError("Unsupported file type. Allowed: PDF, PNG, JPEG.")

    upload_dir.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(16)
    tmp_path = upload_dir / f".{token}.part"
    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        with tmp_path.open("wb") as out:
            while chunk := stream.read(CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadError(
                        f"The file is too large. Maximum size: {max_bytes // (1024 * 1024)} MB."
                    )
                if len(head) < 16:
                    head += chunk[: 16 - len(head)]
                digest.update(chunk)
                out.write(chunk)

        if size == 0:
            raise UploadError("The file is empty.")
        content_type = detect_content_type(head)
        if content_type is None:
            raise UploadError("The file content is not a valid PDF, PNG or JPEG.")
        if extension not in ALLOWED_TYPES[content_type][1]:
            raise UploadError("The file extension does not match the file content.")

        stored_filename = token + ALLOWED_TYPES[content_type][1][0]
        tmp_path.rename(upload_dir / stored_filename)
    finally:
        tmp_path.unlink(missing_ok=True)

    return StoredFile(
        original_filename=filename,
        stored_filename=stored_filename,
        content_type=content_type,
        size_bytes=size,
        sha256=digest.hexdigest(),
    )
