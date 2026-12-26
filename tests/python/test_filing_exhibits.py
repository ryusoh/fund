"""Offline SEC submission, prospectus and slide deck fixtures."""

from __future__ import annotations

import binascii
import hashlib
import json
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter  # type: ignore[import-not-found]
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject  # type: ignore[import-not-found]

from scripts.analysis import filing_exhibits as exhibits
from scripts.analysis.filings_adapter import main


def _document(form: str, filename: str, body: bytes) -> bytes:
    return (
        f"<DOCUMENT>\r\n<TYPE>{form}\r\n<SEQUENCE>1\r\n<FILENAME>{filename}\r\n<TEXT>".encode()
        + body
        + b"</TEXT>\r\n</DOCUMENT>\r\n"
    )


@pytest.mark.parametrize("form", ["8-K", "6-K"])
def test_cli_unpacks_exact_bytes_without_using_remote_names(
    tmp_path: Path, form: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "submission.txt"
    out = tmp_path / "evidence"
    body = b"\r\n<p>Net revenue: 91</p>\r\n\xff\x00 \r\n"
    data = (
        b"<SEC-DOCUMENT>\r\n"
        + _document(form, "cover.htm", b"<p>Cover</p>")
        + _document("EX-99.1", "../escape.htm", body)
        + _document("EX-99.2", "../escape.htm", b"<p>Guidance</p>")
        + b"</SEC-DOCUMENT>"
    )
    source.write_bytes(data)
    monkeypatch.setattr(
        "sys.argv", ["adapter", "index", "--source", str(source), "--out", str(out)]
    )
    main()
    assert "index.json" in capsys.readouterr().out
    receipt = json.loads((out / "index.json").read_text())
    assert receipt["sha256"] == hashlib.sha256(data).hexdigest()
    cover, release, guidance = receipt["documents"]
    assert [cover["type"], release["type"], guidance["type"]] == [form, "EX-99.1", "EX-99.2"]
    assert release["filename"] == "../escape.htm"
    assert release["file"] != guidance["file"]
    assert not (tmp_path / "escape.htm").exists()
    assert (out / release["file"]).read_bytes() == body
    assert data[release["start"] : release["end"]] == body
    assert release["sha256"] == hashlib.sha256(body).hexdigest()
    assert release["items"][0]["text"] == "Net revenue: 91"
    with pytest.raises(FileExistsError):
        exhibits.index_local(source, out)


def test_prospectus_has_line_anchors_table_and_ix_facts(tmp_path: Path) -> None:
    source = tmp_path / "s1.htm"
    source.write_text(
        "<html><body>\n<h2 id='risk'>Risk factors</h2>\n"
        "<table><tr><td>Sales</td><td>"
        "<ix:nonFraction name='gaap:Sales' contextRef='Q1' unitRef='USD' scale='6'>12</ix:nonFraction>"
        "</td></tr></table>\n<div>Pricing <strong>pressure</strong></div>"
        "<script>hidden()</script></body></html>"
    )
    report = exhibits.index_local(source, tmp_path / "out")["documents"][0]
    assert not report["issues"]
    heading, fact, row, paragraph = report["items"]
    assert (heading["tag"], heading["line"], heading["id"]) == ("h2", 2, "risk")
    assert fact["name"] == "gaap:Sales" and fact["text"] == "12"
    assert (fact["contextref"], fact["unitref"], fact["scale"]) == ("Q1", "USD", "6")
    assert row["tag"] == "tr" and row["text"] == "Sales 12"
    assert paragraph["text"] == "Pricing pressure"


def _slides() -> bytes:
    pdf = PdfWriter()
    page = pdf.add_blank_page(width=600, height=400)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 100 200 Td (Revenue rose 12%) Tj ET")
    page[NameObject("/Contents")] = stream
    pdf.add_blank_page(width=600, height=400)
    buf = BytesIO()
    pdf.write(buf)
    return buf.getvalue()


def test_slide_pages_and_uuencoded_binary_receipt(tmp_path: Path) -> None:
    pdf = _slides()
    encoded = b"".join(binascii.b2a_uu(pdf[i : i + 45]) for i in range(0, len(pdf), 45))
    body = b"\r\n<PDF>\r\nbegin 644 deck.pdf\r\n" + encoded + b"`\nend\n</PDF>\n"
    source = tmp_path / "filing.txt"
    source.write_bytes(_document("EX-99.2", "slides.pdf", body))
    out = tmp_path / "evidence"
    doc = exhibits.index_local(source, out)["documents"][0]
    assert (out / doc["file"]).read_bytes() == body
    assert doc["items"][0]["page"] == 1
    assert "Revenue rose 12%" in doc["items"][0]["text"]
    assert doc["items"][1]["page"] == 2
    assert doc["issues"] == ["no extractable text on page 2"]


def test_limits_report_incomplete_indexes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "deck.pdf"
    source.write_bytes(_slides())
    monkeypatch.setattr(exhibits, "MAX_PAGES", 1)
    report = exhibits.index_local(source, tmp_path / "pages")["documents"][0]
    assert len(report["items"]) == 1 and "page limit" in report["issues"]
    source.write_bytes(b"not a pdf")
    assert exhibits.index_local(source, tmp_path / "bad")["documents"][0]["issues"]
    source = tmp_path / "filing.txt"
    body = b"<p>" + b"x" * 5000 + b"</p><p>second</p>"
    source.write_bytes(_document("S-1", "f.htm", body) + _document("GRAPHIC", "f.jpg", b"x"))
    monkeypatch.setattr(exhibits, "MAX_ITEMS", 1)
    doc, image = exhibits.index_local(source, tmp_path / "clipped")["documents"]
    assert len(doc["items"]) == 1 and doc["items"][0]["clipped"]
    assert "item limit" in doc["issues"]
    assert image["issues"] and image["file"]
    monkeypatch.setattr(exhibits, "MAX_BYTES", 12)
    with pytest.raises(ValueError, match="byte limit"):
        exhibits.index_local(source, tmp_path / "too-large")
    assert not (tmp_path / "too-large").exists()


@pytest.mark.parametrize(
    "bad",
    [
        b"no submission",
        b"<DOCUMENT>\n<TYPE>8-K\n<TEXT>incomplete",
        b"<DOCUMENT>\n<TYPE>6-K\n<TEXT>bad\n</DOCUMENT>\n",
        b"<DOCUMENT>\n" + _document("8-K", "a.htm", b"content"),
        b"</DOCUMENT>\n",
        _document("", "a.htm", b"content"),
    ],
)
def test_malformed_input_publishes_nothing(tmp_path: Path, bad: bytes) -> None:
    source = tmp_path / "filing.txt"
    source.write_bytes(bad)
    with pytest.raises(ValueError):
        exhibits.index_local(source, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_limits_and_hidden_facts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "filing.txt"
    body = b"<html><ix:hidden><ix:nonFraction>8</ix:nonFraction></ix:hidden><p>Public</p></html>"
    source.write_bytes(_document("424B4", "deck.htm", body) + _document("GRAPHIC", "x.jpg", b"x"))
    doc, image = exhibits.index_local(source, tmp_path / "all")["documents"]
    assert [item["text"] for item in doc["items"]] == ["Public"]
    assert image["issues"] == ["unsupported format"]
    monkeypatch.setattr(exhibits, "MAX_NODES", 2)
    doc = exhibits.index_local(source, tmp_path / "limited")["documents"][0]
    assert doc["issues"] == ["HTML node limit"]
    monkeypatch.setattr(exhibits, "MAX_DOCUMENTS", 1)
    with pytest.raises(ValueError, match="document limit"):
        exhibits.index_local(source, tmp_path / "too-many")


def test_cli_nonzero_on_invalid_submission(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "malformed.txt"
    source.write_bytes(b"malformed")
    monkeypatch.setattr(
        "sys.argv", ["adapter", "index", "--source", str(source), "--out", str(tmp_path / "bad")]
    )
    with pytest.raises(SystemExit, match="Cannot index filing"):
        main()


@pytest.mark.parametrize("data", [b"<PDF>\ncorrupt", b"<PDF>\nbegin 644 file.pdf\n"])
def test_broken_pdf_wrapper_still_preserves_receipt(tmp_path: Path, data: bytes) -> None:
    source = tmp_path / "submission.txt"
    source.write_bytes(_document("EX-99.2", "deck.pdf", data))
    doc = exhibits.index_local(source, tmp_path / "output")["documents"][0]
    assert doc["issues"] == ["index failed: ValueError"]
    assert doc["sha256"] == hashlib.sha256(data).hexdigest()
