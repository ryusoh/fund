"""Narrow evidence deltas on both the submitted and integrated trees. No PR imports."""

import ast
import difflib
import json
import math
import os
import re
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.agents.outcome_review import ISSUERS, TICKER, paths, primary_source
from scripts.utils import strict_json

Row = dict[str, Any]
TESTS = {
    "guidance": "tests/python/test_guidance_calibration.py",
    "filing": "tests/python/test_event_scanner.py",
    "bridge": "tests/python/test_valuation_inference.py",
    "ownership": "tests/python/test_research_monitor.py",
    "history": "tests/python/test_exit_pe_history.py",
}
PREFIX = "<!-- financial-evidence: "


def require(ok: object) -> None:
    if not ok:
        raise ValueError("Unsupported evidence change")


def prose(value: str) -> bool:
    return 10 <= len(value.strip()) <= 1000 and value.isprintable() and not re.search("[<>]", value)


def filing(symbol: str, url: str) -> bool:
    return url.startswith("https://www.sec.gov/") and primary_source(symbol, url)


def guidance_links(symbol: str, before: Row, after: Row) -> list[tuple[int, str, str]]:
    """Verify exact citation substitutions. Retain the prior URL and row for mirror checks."""
    changed = []
    original, proposed = before["guidance_history"], after["guidance_history"]
    require(isinstance(original, list) and isinstance(proposed, list))
    for index, (old, new) in enumerate(zip(original, proposed, strict=True)):
        prior, replacement = old.get("sourceUrl"), new.get("sourceUrl")
        if prior == replacement:
            continue
        require(isinstance(prior, str) and prior and isinstance(replacement, str))
        url, fragment, page = replacement.partition("#")
        require(not fragment or re.fullmatch(r"page=[1-9][0-9]{0,3}", page))
        require(
            primary_source(symbol, url)
            and (url.split("/")[2] in ISSUERS[symbol] or filing(symbol, url))
        )
        changed.append((index, prior, replacement))
        new["sourceUrl"] = prior
    require(changed and json.dumps(before, sort_keys=True) == json.dumps(after, sort_keys=True))
    return changed


def projection(symbol: str, kind: str, old: str, new: str, today: date) -> str:
    before, after = strict_json.loads(old), strict_json.loads(new)
    require(after["symbol"] == symbol)
    if kind == "guidance":
        links = guidance_links(symbol, before, after)
        return json.dumps([links, before["guidance_history"]], sort_keys=True)
    if kind == "filing":
        item = after["reviewed_filings"].pop()
        require(set(item) == {"url", "reviewed_date", "note"} and prose(item["note"]))
        require(filing(symbol, item["url"]) and date.fromisoformat(item["reviewed_date"]) <= today)
        require(all(x["url"] != item["url"] for x in before["reviewed_filings"]))
    else:
        overrides = after["model"]["preferences"]["overrides"]
        item = overrides.pop("epsBridge")
        require(isinstance(item, list) and 1 <= len(item) <= 12)
        pinned = rf"https://github\.com/ryusoh/fund/blob/[a-f0-9]{{40}}/docs/thesis/{re.escape(symbol)}\.md"
        for row in item:
            require(set(row) == {"delta", "source", "basis", "available"})
            require(type(row["delta"]) in (int, float) and prose(row["basis"]))
            require(date.fromisoformat(row["available"]) <= today)
            require(filing(symbol, row["source"]) or re.fullmatch(pinned, row["source"]))
        require(any(filing(symbol, r["source"]) for r in item))
        if "market" in before:
            rebuilt = before["market"]["eps"] + math.fsum(r["delta"] for r in item)
            require(abs(rebuilt - overrides["eps"]) <= 0.005)
    require(json.dumps(before, sort_keys=True) == json.dumps(after, sort_keys=True))
    return json.dumps(item, sort_keys=True)


def thesis(symbol: str, old: str, new: str, url: str) -> None:
    diff = list(difflib.ndiff(old.splitlines(), new.splitlines()))
    additions = [line[2:] for line in diff if line.startswith("+ ")]
    removed = [line[2:] for line in diff if line.startswith("- ")]
    require(0 <= len(removed) < len(additions) + 1 <= 5 and any(url in line for line in additions))
    for line in additions + removed:
        require(line.lstrip().startswith("- ") and prose(line))
        require(
            not re.search(r"(?i)hold|sizing|forecast|policy|risk limit|position|!\[|[{}]", line)
        )
    for line in additions:
        for link in re.findall(r"\]\(([^)]+)\)", line):
            require(filing(symbol, link))


def ownership(symbol: str, old: str, new: str, today: date) -> None:
    require(old.endswith("\n") and new.startswith(old))
    (line,) = new[len(old) :].splitlines()
    data = strict_json.loads(line)
    start = date.fromisoformat(data["date"])
    end = date.fromisoformat(data["reviewBy"])
    require(start <= today < end and (end - start).days <= 30)
    require(filing(symbol, data["source_url"]) and prose(data["claim"]))
    require(
        type(data["confirm_confidence"]) in (int, float) and 0 < data["confirm_confidence"] <= 1
    )
    require(type(data["strength"]) in (int, float))
    for key in ("claim", "source_url", "date", "reviewBy", "confirm_confidence"):
        del data[key]
    require(
        data
        == dict(
            direction="neutral",
            strength=0,
            artifact_path=f"docs/thesis/{symbol}.md",
            valid_from=start.isoformat(),
            valid_to=None,
            researchCheck="ownership and dilution",
            result="PASS",
        )
    )


def archive(symbol: str, new: str, today: date) -> None:
    data = strict_json.loads(new)
    require(
        set(data)
        == {
            "symbol",
            "ipoYear",
            "ipoDate",
            "ipoSource",
            "fiscalEndMonth",
            "source",
            "prices",
            "notes",
            "annual",
        }
    )
    require(data["symbol"] == symbol and filing(symbol, data["ipoSource"]))
    start = date.fromisoformat(data["ipoDate"])
    require(data["ipoYear"] == start.year and 1 <= data["fiscalEndMonth"] <= 12)
    require(prose(data["source"]) and all(prose(note) for note in data["notes"]))
    require(
        re.fullmatch(
            r"https://query1\.finance\.yahoo\.com/v8/finance/chart/"
            + re.escape(symbol)
            + r"\?interval=1d&period1=\d+&period2=\d+&events=splits",
            data["prices"],
        )
    )
    month = data["fiscalEndMonth"]
    require(type(month) is int and type(data["ipoYear"]) is int)
    rows = data["annual"]
    require(
        rows
        and rows[0]["year"] == start.year + int(start.month > month)
        and rows[-1]["year"] == today.year - int(today.month <= month)
    )
    for year, row in enumerate(rows, rows[0]["year"]):
        require(set(row) == {"year", "fiscalEnd", "closeDate", "close", "dilutedEps", "filing"})
        end = date.fromisoformat(row["fiscalEnd"])
        close = date.fromisoformat(row["closeDate"])
        require(
            type(row["year"]) is int
            and year == row["year"] == end.year
            and (end.month == month or (end.month == month + 1 and end.day <= 7))
            and start <= close <= end <= today
            and (end - close).days <= 5
        )
        require(
            type(row["close"]) in (float, int)
            and row["close"] > 0
            and type(row["dilutedEps"]) in (float, int)
        )
        url = row["filing"]
        # Marvell Technology Group was the listed predecessor through FY2021.
        if symbol == "MRVL" and year <= 2021:
            require("/data/1058057/" in url)
            url = url.replace("/data/1058057/", "/data/1835632/")
        require(filing(symbol, url))


def regression(kind: str, old: str, new: str) -> None:
    if kind == "history" and "from pathlib import Path\n" not in old:
        old = old.replace(
            "from copy import deepcopy\n",
            "from copy import deepcopy\nfrom pathlib import Path\n",
            1,
        )
    require(old and new.startswith(old))
    (test,) = ast.parse(new[len(old) :]).body
    if not isinstance(test, ast.FunctionDef) or not test.name.startswith("test_"):
        raise ValueError("Missing test function")
    require(all(getattr(node, "name", None) != test.name for node in ast.parse(old).body))
    require(any(isinstance(node, ast.Assert) for node in ast.walk(test)))


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], timeout=100).decode()


def validate(before: str, after: str, expected: set[str], today: date) -> set[str]:
    raw = (
        git("diff-tree", "-r", "--no-renames", "--raw", "-z", before, after)
        .removesuffix("\0")
        .split("\0")
    )
    added = set()
    changed = set()
    for meta, name in zip(raw[::2], raw[1::2], strict=True):
        old, new, _, _, status = meta.split()
        require((old, new, status) in {(":100644", "100644", "M"), (":000000", "100644", "A")})
        changed.add(name)
        if status == "A":
            added.add(name)
    require(changed == expected)
    (kind,) = [k for k, p in TESTS.items() if p in changed]
    symbols = {Path(p).stem for p in changed if p.startswith("valuation/")}
    require(symbols and all(re.fullmatch(TICKER, t) for t in symbols))
    test = TESTS[kind]
    allowed = {test}
    regression(kind, git("show", f"{before}:{test}"), git("show", f"{after}:{test}"))
    for symbol in symbols:
        if kind in ("filing", "bridge", "guidance"):
            pair = paths(symbol)
            allowed.update(pair)
            orig, copy = [
                projection(
                    symbol, kind, git("show", f"{before}:{p}"), git("show", f"{after}:{p}"), today
                )
                for p in pair
            ]
            require(orig == copy)
            doc = f"docs/thesis/{symbol}.md"
            if doc in changed and kind == "filing":
                allowed.add(doc)
                thesis(
                    symbol,
                    git("show", f"{before}:{doc}"),
                    git("show", f"{after}:{doc}"),
                    json.loads(orig)["url"],
                )
        elif kind == "ownership":
            path = f"valuation/evidence/{symbol}.jsonl"
            allowed.add(path)
            ownership(
                symbol, git("show", f"{before}:{path}"), git("show", f"{after}:{path}"), today
            )
        else:
            path = f"valuation/pe-history/{symbol}.json"
            require(path in added)
            allowed.add(path)
            archive(symbol, git("show", f"{after}:{path}"), today)
    require(allowed == changed)
    return symbols


def preview(base: str, head: str, changed: set[str]) -> str:
    require(all(re.fullmatch("[a-f0-9]{40}", pin) for pin in (base, head)))
    require(git("rev-parse", "HEAD").strip() == base)
    if os.getenv("GITHUB_ACTIONS") == "true":
        # Each candidate can have a different head even after the first fetch fills history.
        shallow = git("rev-parse", "--is-shallow-repository").strip() == "true"
        options = ["--unshallow"] if shallow else []
        git("fetch", "--no-tags", *options, "--filter=blob:none", "origin", base, head)
    tip, parent = git("rev-list", "--parents", "-1", head).split()
    require(tip == head and git("merge-base", base, head).strip() == parent)
    today = datetime.now(timezone.utc).date()
    validate(parent, head, changed, today)
    tree = git("merge-tree", "--write-tree", base, head).strip()
    validate(base, tree, changed, today)
    return tree


def eligible(body: str, changed: set[str], base: str, head: str) -> bool:
    try:
        (line,) = [s for s in body.splitlines() if s.startswith(PREFIX)]
        match = re.fullmatch(
            PREFIX + rf"verified {base} {head} ([0-9a-f]{{40}}) [0-9a-f]{{64}} -->", line
        )
        return bool(match and preview(base, head, changed) == match[1])
    except (
        ValueError,
        KeyError,
        SyntaxError,
        TypeError,
        IndexError,
        OverflowError,
        OSError,
        AttributeError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        return False
