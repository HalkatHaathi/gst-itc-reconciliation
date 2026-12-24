import io
import zipfile

import pytest
from fastapi import HTTPException

from app.policy.api import _file_text


def _docx(xml: str) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", xml)
    return b.getvalue()


def test_docx_text_keeps_paragraphs_and_decodes_entities():
    data = _docx("<w:document><w:p><w:r><w:t>Claim within 30 days &amp; keep records</w:t></w:r></w:p><w:p><w:r><w:t>Second</w:t></w:r></w:p></w:document>")
    assert _file_text("p.docx", data) == "Claim within 30 days & keep records\nSecond\n"


def test_plain_text_is_read_and_other_types_or_damaged_files_are_refused():
    assert _file_text("a.txt", b"hello") == "hello"
    for name, data in (("x.exe", b"1"), ("bad.docx", b"not a zip"), ("bad.pdf", b"not a pdf")):
        with pytest.raises(HTTPException) as e:
            _file_text(name, data)
        assert e.value.status_code == 422
