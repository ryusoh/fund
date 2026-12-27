"""Opt-in, revision-pinned secondary copies for private research. Never issuer evidence."""

from __future__ import annotations

import json
import re

from .archive import Row
from .transcript import parse, timed

BASE = "https://raw.githubusercontent.com/"
BUNDLE = (
    BASE
    + "andychu221/Earnings-Call-Transcripts/a9ecc6ef67cdbb2edd71204116d66a39ff74d7c0/earnings_transcripts.json"
)
HISTORY = (
    BASE + "rektosaure/financial-dataset/101f027305c33f205bf1d376761b3b528aa7c50b/transcripts/"
)
ALIASES = {"TSM": "2330.TW", "GOOG": "GOOGL"}
EXTRA = {
    (
        "PDD",
        "2026Q1",
    ): "iwannabewater/manuscripts/dfa2214754fd17eb5e21ecd7809a0f8faed7c7a1/pdd-2026-q1-earnings-analysis/sources/pdd-q1-2026-call-fool.md",
    (
        "ANET",
        "2026Q3",
    ): "nathan8823/earnings-transcripts/0a640e77164d725a350d10a2c97c77b50e1e1e35/transcripts/ANET_2026_Q3_702552.json",
    (
        "CLS",
        "2026Q3",
    ): "sfjchen/callmoves/3ff668011fef2c6e323cd46a6a01a21ee5ad9702/web/data/CLS_Q3-2026.json",
}
for q in (1, 2):
    EXTRA["ANET", f"2026Q{q}"] = (
        f"tanushappapogu-max/Georgetown-ai-washing-research/9c57297e8f914d4cc8a50c1e1f284056c54dd94e/sp493/earnings_calls_fool_llm/anet/anet_2026_Q{q}.md"
    )
    EXTRA["CLS", f"2026Q{q}"] = (
        f"chiefofbrief/green_lumber/e67af03aa9b059fe4b7e6b4da78a6651b458854a/data/companies/CLS/CLS_earnings_2026Q{q}.md"
    )


def candidates(symbol: str, period: str) -> list[str]:
    extra = EXTRA.get((symbol, period))
    if extra:
        return [BASE + extra]
    if symbol == "CBRS" or symbol not in {
        "ANET",
        "AEHR",
        "AVGO",
        "CLS",
        "GOOG",
        "MRVL",
        "NVDA",
        "PDD",
        "PLAB",
        "TSM",
    }:
        return []
    history = HISTORY + ("GOOGL" if symbol == "GOOG" else symbol) + ".json"
    return ([BUNDLE] if symbol in {"GOOG", "TSM", "AVGO", "MRVL", "NVDA"} else []) + [history]


def extract(url: str, data: bytes, symbol: str, period: str) -> list[Row]:
    if url == BUNDLE:
        ticker = ALIASES.get(symbol, symbol)
        for item in json.loads(data)[ticker]["transcripts"]:
            if item["ticker"] == ticker and str(item["fiscal_year"]) + item["quarter"] == period:
                return parse(item["content"].encode())
        return []
    if url.startswith(HISTORY):
        for row in json.loads(data):
            if str(row["fiscal_year"]) + row["fiscal_period"] == period:
                chunks = row["transcript"]
                if [c["chunk_index"] for c in chunks] != list(range(1, len(chunks) + 1)):
                    raise ValueError("Incomplete transcript chunks")
                return parse("".join(c["text"] for c in chunks).encode())
        return []
    if url.endswith("CLS_Q3-2026.json"):
        return timed(json.loads(data)["segments"])
    if symbol == "CLS":
        return parse(data)
    text = json.loads(data)["transcript"] if url.endswith(".json") else data.decode()
    body = text.split("Full Conference Call Transcript", 1)[1]
    call = re.split(r"(?im)^(?:Operator:.*(?:disconnect|conclude).*)$", body, maxsplit=1)
    return parse(call[0].encode())
