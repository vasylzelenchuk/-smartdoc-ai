import io

import pytest

from app.storage import UploadError, detect_content_type, sanitize_filename, save_upload
from tests.conftest import JPEG_BYTES, PDF_BYTES, PNG_BYTES


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("invoice.pdf", "invoice.pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\x\\scan.png", "scan.png"),
        ("bad\x00name\n.pdf", "badname.pdf"),
        ("  Rechnung Nr. 5.pdf  ", "Rechnung Nr. 5.pdf"),
    ],
)
def test_sanitize_filename(raw, expected):
    assert sanitize_filename(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "..", "dir/"])
def test_sanitize_filename_rejects_empty_names(raw):
    with pytest.raises(UploadError):
        sanitize_filename(raw)


def test_sanitize_filename_truncates_long_names_keeping_extension():
    name = sanitize_filename("a" * 400 + ".pdf")
    assert len(name) == 255 and name.endswith(".pdf")


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PDF_BYTES, "application/pdf"),
        (PNG_BYTES, "image/png"),
        (JPEG_BYTES, "image/jpeg"),
        (b"MZ\x90\x00", None),
        (b"", None),
    ],
)
def test_detect_content_type(data, expected):
    assert detect_content_type(data) == expected


def test_save_upload_stores_file_under_generated_name(tmp_path):
    stored = save_upload(io.BytesIO(PDF_BYTES), "../evil.pdf", tmp_path, 1024)
    assert stored.original_filename == "evil.pdf"
    assert stored.stored_filename != "evil.pdf" and stored.stored_filename.endswith(".pdf")
    assert (tmp_path / stored.stored_filename).read_bytes() == PDF_BYTES
    assert stored.size_bytes == len(PDF_BYTES)
    assert list(tmp_path.iterdir()) == [tmp_path / stored.stored_filename]


@pytest.mark.parametrize(
    ("data", "filename", "message"),
    [
        (PDF_BYTES, "invoice.exe", "Unsupported file type"),
        (b"", "invoice.pdf", "empty"),
        (b"just text", "invoice.pdf", "not a valid PDF"),
        (PNG_BYTES, "invoice.pdf", "does not match"),
        (PDF_BYTES * 100, "invoice.pdf", "too large"),
    ],
)
def test_save_upload_rejects_invalid_files_and_leaves_nothing_behind(
    tmp_path, data, filename, message
):
    with pytest.raises(UploadError, match=message):
        save_upload(io.BytesIO(data), filename, tmp_path, 1024)
    assert list(tmp_path.iterdir()) == []
