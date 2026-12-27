"""Normalize searchable turns while retaining page or timestamp locators."""

from __future__ import annotations

import io
import re

from bs4 import BeautifulSoup
from pypdf import PdfReader

from .archive import Row

QA = re.compile(
    r"^(?:questions? (?:and|&) answers?|q\s*&\s*a)\b|"
    r"\b(?:our|the|your) first question (?:comes|coming|will|is|from)|"
    r"your line is live|as a reminder, to ask a question|\b(?:now|let's|let’s|at this time, we will be conducting|we are ready|next, we).{0,52}"
    r"(?:q&a|question.and.answer|for questions)|operator, (?:please )?(?:open|poll)",
    re.I,
)
LABEL = re.compile(
    r"^([A-Z][\w’.\-]*(?: [A-Z][\w’.\-]*){0,4}|Speaker \d+|\[Company Representative\].*)$"
)
INLINE = re.compile(r"^([\w .’'\-]{2,52}):\s*(.+)$")
BOLD = re.compile(r"^\*\*([^*]+)\*\*(?:\s*\(.*\))?$")


def pages(data: bytes) -> list[str]:
    if data.startswith(b"%PDF"):
        return [p.extract_text() for p in PdfReader(io.BytesIO(data)).pages]
    text = data.decode("utf-8-sig")
    if "<" in text and re.search(r"<(?:html|p|article|div)\b", text, re.I):
        soup = BeautifulSoup(text, "html.parser")
        main = soup.find("article") or soup.find("main") or soup
        for node in main.select("nav, footer, script, style, form"):
            node.decompose()
        for node in main.select("p, br, h2, h3, div, li"):
            node.insert_before("\n")
            node.insert_after("\n")
        text = main.get_text(" ", strip=False)
    return [text]


def parse(data: bytes) -> list[Row]:
    turns: list[Row] = []
    speaker, section = "unknown", "prepared"
    for page, text in enumerate(pages(data), 1):
        continuation = False
        for line in text.splitlines():
            line = line.strip()
            heading = line.strip("#* :")
            if not heading:
                continuation = False
                continue
            if QA.search(heading):
                section = "qa"
                continuation = False
            if line.startswith("#") or heading.lower() in {
                "q&a",
                "questions and answers",
                "prepared remarks",
            }:
                continuation = False
                continue
            name = BOLD.fullmatch(line)
            if not name and not line.endswith(".") and (" " in line or line == "Operator"):
                name = LABEL.fullmatch(line)
            if name:
                continuation = False
                speaker = name[1].rstrip(":")
                continue
            inline = INLINE.match(line)
            if inline and LABEL.fullmatch(inline[1].strip()):
                continuation = False
                speaker, line = inline[1].strip(), inline[2]
            if continuation:
                turns[-1]["text"] += " " + line
            else:
                turns.append(dict(speaker=speaker, section=section, page=page, text=line))
            continuation = not line.endswith((".", "!", "?", ":"))
    return turns


def timed(segments: list[Row]) -> list[Row]:
    turns: list[Row] = []
    section = "prepared"
    for segment in segments:
        text = segment["text"].strip()
        start = int(segment["t0_ms"])
        if start < 0 or (turns and start < turns[-1]["ms"]):
            raise ValueError("Invalid audio timestamp")
        if QA.search(text):
            section = "qa"
        if text:
            turns.append(
                dict(
                    speaker=segment.get("speaker") or "unknown",
                    section=section,
                    ms=start,
                    text=text,
                )
            )
    return turns
