"""Fixed public filing panel for isolated historical operating forecasts."""

from __future__ import annotations

import csv
import hashlib
import json
import random
import re
from datetime import date
from pathlib import Path

from scripts.analysis.annual_plan import require
from scripts.analysis.valuation_consensus import Row

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "valuation/forecast-eval"
SKILL = ROOT / ".agents/skills/thesis-update/SKILL.md"
METRICS = (
    "revenue",
    "operating_income",
    "research",
    "cash_from_operations",
    "gross_profit",
    "receivables",
    "inventory",
    "capex",
)
SERIES = ("revenue", "operating_income", "gross_profit")


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def method() -> str:
    """The treatment is a single verbatim section of the operating skill."""
    start = "### Build the operating path from quarterly evidence"
    text = SKILL.read_text()
    require(text.count(start) == 1, "Missing operating method")
    section, sep, _ = text.split(start)[1].partition("\nApply this procedure")
    require(sep and section.strip(), "Incomplete operating method")
    return start + section.rstrip() + "\n"


def _read(name: str) -> list[dict[str, str]]:
    with (PANEL / name).open() as f:
        return list(csv.DictReader(f))


def _growth(now: float, old: float) -> int:
    require(old != 0, "Missing growth denominator")
    # Retain the original rounding for positive bases. A loss narrows as profit rises.
    growth = now / old - 1 if old > 0 else (now - old) / abs(old)
    return round(20 * growth) * 5


def _check_release(info: dict[str, str]) -> None:
    released = date.fromisoformat(info["released"])
    require(released <= date.fromisoformat(info["cutoff"]), "Invalid release date")
    # The masked series must use the same guidance as the primary packet.
    match = re.match(
        r"Next Q1 (?:sales guidance |guidance: sales )([0-9.]+)(?: to ([0-9.]+))?", info["guidance"]
    )
    if match:
        lo, hi = match.groups()
        midpoint = (float(lo) + float((hi or lo).rstrip("."))) / 2
        require(float(info["midpoint"]) == midpoint, "Inconsistent guidance midpoint")
    else:
        require(not info["midpoint"], "Unexpected guidance")


def mask(packet: Row, midpoint: str) -> Row:
    """Reproduce the separately indexed, coarsened recognition check."""
    years, q = packet["annual"], packet["quarters"]
    result: Row = {}
    for metric in SERIES[:2]:
        result[metric] = dict(
            annual_index=[round(50 * y[metric] / years[-1][metric]) * 2 for y in years],
            quarterly_growth_pct=[
                _growth(a[metric], b[metric]) for a, b in zip(q[4:], q[:4], strict=True)
            ],
        )
    result["next_q1_sales_guidance_growth_pct"] = (
        _growth(float(midpoint), q[4]["revenue"]) if midpoint else None
    )
    return result


def encode(packet: Row) -> str:
    return json.dumps(packet, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _index(data: Row, scale: float) -> Row:
    return {m: round(int(data[m]) / scale, 2) for m in METRICS if data.get(m)}


class Panel:
    def __init__(self, sample: str = "primary") -> None:
        require(sample in ("primary", "external", "unseen", "holdout"), "Unknown panel")
        prefix = "" if sample == "primary" else sample + "/"
        raw = _read(prefix + "statements.csv")
        self.statements = {(r["ticker"], int(r["cycle"]), r["quarter"]): r for r in raw}
        self.releases = {r["case"]: r for r in _read(prefix + "disclosures.csv")}
        require(
            len(self.statements) == len(raw) == 96 and len(self.releases) == 18,
            "Invalid fixed panel",
        )

    def statements_for_digest(self) -> Row:
        return dict(data=list(self.statements.values()), releases=self.releases)

    def statement(self, key: str, offset: int = 0, q: str = "FY") -> dict[str, str]:
        symbol, cycle = key.split("-")
        row = self.statements[symbol, int(cycle) + offset, q]
        end, filing, cutoff = (
            date.fromisoformat(s) for s in (row["end"], row["filed"], self.releases[key]["cutoff"])
        )
        require(
            end < filing and row["link"].startswith("https://www.sec.gov/Archives/"),
            "Invalid filing",
        )
        if offset > 0:
            require(cutoff < end, "Outcome is not in the future")
        else:
            require(filing <= cutoff, "Evidence after cutoff")
        return row

    def _evidence(self, key: str) -> Row:
        info = self.releases[key]
        last = self.statement(key)
        _check_release(info)
        require(info["cutoff"] == last["filed"], "Invalid disclosure dates")
        scale = int(last["revenue"]) / 100
        years = []
        quarters = []
        for i in range(-4, 1):
            raw = self.statement(key, i)
            years.append(dict(period=i, **_index(raw, scale)))
            if i >= -1:
                partial: list[Row] = [self.statement(key, i, str(q)) for q in range(1, 4)]
                # Subtract unrounded quarterly amounts before rescaling.
                fourth = {m: int(raw[m]) - sum(int(r[m]) for r in partial) for m in SERIES}
                for q, row in enumerate([*partial, fourth], 1):
                    quarters.append(dict(period=i, quarter=q, **_index(row, scale)))
        return dict(
            business=info["business"],
            latest_disclosure=info["guidance"],
            annual=years,
            quarters=quarters,
        )

    def packet(self, key: str, masked: bool) -> Row:
        packet = self._evidence(key)
        info = self.releases[key]
        require(fingerprint(encode(packet)) == info["sha256"], "Historical packet changed")
        return mask(packet, info["midpoint"]) if masked else packet

    def tasks(self, instructions: str) -> dict[str, Row]:
        tasks = {}
        for masked, reps, seed, start, name in [
            (False, 3, 624105, 101, "brief"),
            (True, 1, 42138, 201, "masked"),
        ]:
            brief = (PANEL / (name + ".txt")).read_text()
            if instructions:
                brief = brief.replace(
                    "Write only forecast.json", instructions + "\nWrite only forecast.json"
                )
            keys = [(case, i) for i in range(1, reps + 1) for case in sorted(self.releases)]
            random.Random(seed).shuffle(keys)
            for index, (key, i) in enumerate(keys, start):
                body = brief + "\n" + encode(self.packet(key, masked))
                tasks[f"v{index}"] = dict(case=key, rep=i, masked=masked, task=body)
        return tasks
