"""Prepare an owner attestation from private, independently reviewed evidence. No GitHub writes."""

import argparse
import hashlib
import re
from copy import deepcopy
from pathlib import Path

from scripts.agents.financial_review import (
    PREFIX,
    TESTS,
    Row,
    git,
    guidance_links,
    preview,
    prose,
    require,
)
from scripts.agents.research_handoff import replay
from scripts.diagnostics.model_report import capture, differences, evaluate
from scripts.utils import strict_json


def unchanged(base: str, tree: str, symbols: set[str]) -> str:
    root = Path.cwd()
    request, meta = capture(root, None)
    proposed = deepcopy(request)
    require(symbols <= {cfg["symbol"] for cfg in request["configs"]})
    for cfg in proposed["configs"]:
        symbol = cfg["symbol"]
        if symbol in symbols:
            path = f"data/analysis/{symbol}.json"
            actual = strict_json.loads(git("show", f"{base}:{path}"))
            replacement = strict_json.loads(git("show", f"{tree}:{path}"))
            if "eventForecast" in cfg:
                actual["eventForecast"] = replacement["eventForecast"] = cfg["eventForecast"]
            require(cfg == actual)
            cfg.clear()
            cfg.update(replacement)
    require(not differences(evaluate(root, request), evaluate(root, proposed)))
    return str(meta["frozenInputs"])


def sources(base: str, tree: str, symbol: str, changed: set[str]) -> list[str]:
    # Decode typed fields even when the URL uses JSON escape sequences.
    def read(folder: str) -> Row:
        data: Row = strict_json.loads(git("show", f"{tree}:valuation/{folder}/{symbol}.json"))
        return data

    if TESTS["guidance"] in changed:
        original = strict_json.loads(git("show", f"{base}:valuation/assumptions/{symbol}.json"))
        links = guidance_links(symbol, original, read("assumptions"))
        urls = {url for _, _, url in links}
    elif TESTS["history"] in changed:
        archive = read("pe-history")
        urls = {archive["ipoSource"], archive["prices"], *(r["filing"] for r in archive["annual"])}
    elif TESTS["ownership"] in changed:
        last = git("show", f"{tree}:valuation/evidence/{symbol}.jsonl").splitlines()[-1]
        urls = {strict_json.loads(last)["source_url"]}
    else:
        cfg = read("assumptions")
        if TESTS["bridge"] in changed:
            urls = {r["source"] for r in cfg["model"]["preferences"]["overrides"]["epsBridge"]}
        else:
            urls = {cfg["reviewed_filings"][-1]["url"]}
            doc = f"docs/thesis/{symbol}.md"
            delta = git("diff", "--no-ext-diff", "--no-textconv", "-U0", base, tree, "--", doc)
            for line in delta.splitlines():
                if line.startswith("+"):
                    urls.update(re.findall(r"\]\(([^)]+)\)", line))
    return sorted(urls)


def clearance(base: str, head: str, receipt: bytes) -> str:
    record: Row = strict_json.loads(receipt.decode())
    require(
        record["base"] == base and record["head"] == head and record["decision"] == "evidence-only"
    )
    author, reviewer = (record[k].strip().casefold() for k in ("author", "reviewer"))
    require(author and reviewer and author != reviewer)
    require(not git("status", "--porcelain"))
    result = replay(base, head)
    changed = set(git("diff", "--no-renames", "--name-only", head + "^", head).splitlines())
    tree = preview(base, head, changed)
    symbols = {r["ticker"] for r in result["tickers"]}
    require(set(record["reviews"]) == symbols)
    for row in result["tickers"]:
        symbol = row["ticker"]
        review = record["reviews"][symbol]
        require(not row["failures"] and review["requests"] == row["requests"])
        require(all(prose(review[key]) for key in ("finding", "contrary", "reopen")))
        require(
            review["sources"] and sorted(review["sources"]) == sources(base, tree, symbol, changed)
        )
    require(unchanged(base, tree, symbols) == record["frozenInputs"])
    require(not git("status", "--porcelain") and git("rev-parse", "HEAD").strip() == base)
    digest = hashlib.sha256(receipt).hexdigest()
    return f"{PREFIX}verified {base} {head} {tree} {digest} -->"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    print(clearance(args.base, args.head, args.receipt.read_bytes()))


if __name__ == "__main__":
    main()
