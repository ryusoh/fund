"""Offline, bounded EDGAR full-submission unpacking and structural indexes."""

from __future__ import annotations

import binascii
import hashlib
import json
import re
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

from lxml import etree  # type: ignore[import-untyped,import-not-found]
from pypdf import PdfReader  # type: ignore[import-not-found]
from pypdf.errors import DependencyError, PyPdfError  # type: ignore[import-not-found]

MAX_BYTES = 64 * 1024 * 1024
MAX_DOCUMENTS = 256
MAX_ITEMS = 12_000
MAX_NODES = 500_000
MAX_PAGES = 128
_HTML_SUFFIXES = {".htm", ".html", ".xhtml", ".ixbrl"}
_MARKER = re.compile(rb"^[ \t]*<(/?)DOCUMENT>[ \t]*\r?$", re.M | re.I)
_TEXT = re.compile(rb"<TEXT>", re.I)
_END_TEXT = re.compile(rb"</TEXT>\s*\Z", re.I)
_HEADER = re.compile(rb"^<(TYPE|FILENAME)>([^\r\n]*)", re.I | re.M)
_TAGS = {
    "title",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "tr",
    "p",
    "div",
    "li",
    "ix:nonfraction",
    "ix:nonnumeric",
    "ix:fraction",
}
_ATTRS = ("id", "name", "contextref", "unitref", "scale", "sign", "format", "decimals")


def _parts(data: bytes, filename: str) -> Iterator[tuple[str, str, int, int]]:
    """Yield type, untrusted display name, and half-open byte range of each payload."""
    suffix = Path(filename).suffix.lower()
    if suffix in _HTML_SUFFIXES or suffix == ".pdf":
        yield "standalone", filename, 0, len(data)
        return

    start = None
    count = 0
    for marker in _MARKER.finditer(data):
        if not marker.group(1):
            if start is not None:
                raise ValueError("nested DOCUMENT")
            start = marker.end()
            continue
        if start is None:
            raise ValueError("unmatched DOCUMENT end")
        count += 1
        if count > MAX_DOCUMENTS:
            raise ValueError("submission exceeds document limit")
        stop = marker.start()
        text = _TEXT.search(data, start, min(stop, start + 8192))
        end = _END_TEXT.search(data[start:stop])
        if not text or not end or start + end.start() < text.end():
            raise ValueError(f"missing or malformed TEXT in document {count}")
        fields = {
            key.upper(): value.strip() for key, value in _HEADER.findall(data, start, text.start())
        }
        if not fields.get(b"TYPE"):
            raise ValueError(f"missing TYPE in document {count}")
        yield (
            fields[b"TYPE"].decode("ascii"),
            fields.get(b"FILENAME", b"").decode("utf-8", "replace"),
            text.end(),
            start + end.start(),
        )
        start = None
    if start is not None or not count:
        raise ValueError("incomplete or missing SEC submission")


def _html_items(body: bytes, issues: list[str]) -> Iterator[dict[str, Any]]:
    # End events preserve inline values until their enclosing row or paragraph is indexed.
    elements = etree.iterparse(BytesIO(body), html=True, no_network=True, encoding="utf-8")
    for ordinal, (_, el) in enumerate(elements, 1):
        if ordinal > MAX_NODES:
            issues.append("HTML node limit")
            return
        tag = el.tag
        if tag in {"script", "style", "ix:hidden"}:
            el.clear(keep_tail=True)
            continue
        if tag not in _TAGS and not (tag == "a" and (el.get("name") or el.get("id"))):
            continue
        text = ""
        for fragment in el.itertext():
            text += " " + fragment[:1025]
            if len(text) > 1025:
                break
        preview = " ".join(text.split())
        attrs = {key: el.get(key)[:256] for key in _ATTRS if el.get(key)}
        if any(p.tag == "ix:hidden" for p in el.iterancestors()):
            continue
        if attrs or preview:
            yield {
                "tag": tag,
                "line": el.sourceline,
                "element": ordinal,
                **attrs,
                "text": preview[:1024],
                "clipped": len(text) > 1025,
            }
        if tag in {"tr", "div", "p", "li"} and not any(p.tag == "tr" for p in el.iterancestors()):
            el.clear(keep_tail=True)
            while el.getprevious() is not None:
                del el.getparent()[0]
    if elements.error_log.last_error is not None:
        issues.append("HTML parser reported errors")


def _pdf_body(body: bytes) -> bytes:
    """Decode EDGAR uuencoding only for the page index, never for the receipt."""
    if not body.lstrip().startswith(b"<PDF>"):
        return body
    lines = BytesIO(body.strip()[5:].lstrip())
    if not lines.readline().startswith(b"begin "):
        raise ValueError("missing uuencode header")
    decoded = bytearray()
    for line in lines:
        if line.strip() == b"end":
            return bytes(decoded)
        decoded.extend(binascii.a2b_uu(line.rstrip(b"\r\n")))
    raise ValueError("missing uuencode trailer")


def _pdf_items(body: bytes, issues: list[str]) -> Iterator[dict[str, Any]]:
    reader = PdfReader(BytesIO(_pdf_body(body)), strict=True)
    for i, page in enumerate(reader.pages, 1):
        if i > MAX_PAGES:
            issues.append("page limit")
            break
        text = page.extract_text().strip()
        if not text:
            issues.append(f"no extractable text on page {i}")
        yield {"page": i, "text": text[:4096], "clipped": len(text) > 4096}


def _index(body: bytes, filename: str, budget: int) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    issues: list[str] = []
    if budget == 0:
        return [], ["item limit"]
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" or body[:512].lstrip().startswith((b"%PDF-", b"<PDF>")):
        extract = _pdf_items
    elif suffix in _HTML_SUFFIXES or b"<html" in body[:4096].lower():
        extract = _html_items
    else:
        return [], ["unsupported format"]
    try:
        for entry in extract(body, issues):
            if len(items) >= budget:
                issues.append("item limit")
                break
            items.append(entry)
    except (
        PyPdfError,
        DependencyError,
        etree.LxmlError,
        ValueError,
        TypeError,
        LookupError,
        OverflowError,
        RecursionError,
    ) as exc:
        issues.append(f"index failed: {type(exc).__name__}")
    if not items and not issues:
        issues.append("no indexable content")
    return items, issues


def index_local(source: Path, out: Path) -> dict[str, Any]:
    """Create a fresh directory of inert payloads and write the receipt last."""
    with source.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("input exceeds byte limit")
    parts = list(_parts(data, source.name))
    out.mkdir(mode=0o700)
    documents = []
    remaining = MAX_ITEMS
    for number, (form, filename, start, end) in enumerate(parts, 1):
        body = data[start:end]
        target = out / f"{number:03d}.bin"
        with target.open("xb") as payload:
            payload.write(body)
        items, issues = _index(body, filename, remaining)
        remaining -= len(items)
        documents.append(
            {
                "type": form,
                "filename": filename,
                "file": target.name,
                "start": start,
                "end": end,
                "sha256": hashlib.sha256(body).hexdigest(),
                "items": items,
                "issues": issues,
            }
        )
    receipt = {
        "source": source.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "documents": documents,
    }
    with (out / "index.json").open("x", encoding="utf-8") as manifest:
        json.dump(receipt, manifest, indent=2)
    return receipt
