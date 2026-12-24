"""Host-reported experiment costs and hands-on intervention time."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from scripts.agents import grading

Row = dict[str, Any]
TOKENS = ("input_tokens", "cached_input_tokens", "output_tokens")
METRICS = (*TOKENS, "estimated_usd", "billed_usd", "intervention_seconds")


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate usage receipt field")
    return result


def _measurement(name: str, value: Any) -> None:
    if value is None:
        return
    if name in TOKENS and type(value) is not int:
        raise ValueError("Expected whole token counts")
    if type(value) not in (int, float) or value < 0 or value > 1e100 or not math.isfinite(value):
        raise ValueError("Invalid usage measurement")


def read_receipt(path: Path, experiment: str, job: str) -> Row:
    data = json.loads(path.read_text(), object_pairs_hook=_unique)
    if not isinstance(data, dict) or data.keys() - {"experiment", "job", *METRICS}:
        raise ValueError("Unexpected usage receipt fields")
    if data.get("experiment") != experiment or data.get("job") != job:
        raise ValueError("Usage receipt belongs to another experiment or job")
    for key in METRICS:
        _measurement(key, data.get(key))
    cached = data.get("cached_input_tokens")
    if cached is not None and (data.get("input_tokens") is None or cached > data["input_tokens"]):
        raise ValueError("Cached tokens must be a subset of input tokens")
    return data


def attach(args: argparse.Namespace) -> argparse.Namespace:
    if args.operation not in ("submit", "cycle") or not args.job:
        raise ValueError("Usage requires a submission with a job ID")
    if args.cost is not None or args.minutes is not None:
        raise ValueError("Supply either a usage receipt or manual measurements")
    if len(args.usage_receipt) != 1:
        raise ValueError("Supply exactly one usage receipt")
    receipt = read_receipt(args.usage_receipt[0], args.name, args.job)
    seconds = receipt.get("intervention_seconds")
    # A cycle submits the job and then requests a new ticket in the same invocation.
    step = argparse.Namespace(**vars(args))
    step.usage_receipt = None
    step.receipt = receipt
    step.cost = receipt.get("billed_usd")
    step.minutes = seconds / 60 if seconds is not None else None
    return step


def fingerprint(row: Row) -> str:
    return grading.digest([row["job"], row.get("usage"), row["cost"], row["minutes"]])


def _observations(row: Row) -> Row:
    data = dict(row.get("usage", {}))
    data["billed_usd"] = row["cost"]
    if "intervention_seconds" not in data and row["minutes"] is not None:
        data["intervention_seconds"] = row["minutes"] * 60
    return data


def summary(rows: list[Row]) -> Row:
    samples = [_observations(row) for row in rows]
    result = {}
    for key in METRICS:
        known = [sample[key] for sample in samples if sample.get(key) is not None]
        total = sum(known) if known and len(known) == len(samples) else None
        result[key] = dict(samples=len(known), total=total)
    return result
