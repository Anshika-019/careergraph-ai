import pytest

from careergraph.parsing import InputError, read_upload, validate_text

from conftest import SAMPLES


def test_reads_text_pdf():
    data = (SAMPLES / "pdf" / "priya_nair_devops.pdf").read_bytes()
    text = read_upload("resume.pdf", data)
    assert "Priya Nair" in text and "Kubernetes" in text


def test_reads_txt_with_bom_and_crlf():
    raw = ("﻿Name Here\r\nSKILLS\r\n" + "Python, Docker, AWS " * 10).encode("utf-8")
    text = read_upload("r.txt", raw)
    assert "\r" not in text and text.startswith("Name Here")


@pytest.mark.parametrize("name,data,msg", [
    ("r.txt", b"", "empty"),
    ("r.docx", b"x" * 200, "Unsupported"),
    ("r.pdf", b"not really a pdf" * 20, "Could not read"),
    ("r.txt", b"too short", "too short"),
])
def test_rejects_bad_uploads(name, data, msg):
    with pytest.raises(InputError, match=msg):
        read_upload(name, data)


def test_rejects_huge_text():
    with pytest.raises(InputError, match="too long"):
        validate_text("a" * 70_000)
