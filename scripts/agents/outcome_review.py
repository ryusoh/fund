"""Rebuild one factual prediction settlement from trusted main, without running PR code."""

import argparse
import base64
import hashlib
import json
import re
import subprocess
import textwrap
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

Row = dict[str, Any]
TEST = "tests/python/test_prediction_settlements.py"
ANSWER = (
    "outcome",
    "outcome_available_date",
    "resolved_date",
    "outcome_source",
    "outcome_observation",
    "outcome_source_sha256",
)
# Reviewed issuer identities and document roots. Never learn new roots from PR input.
CIKS = {
    "AEHR": 1040470,
    "ANET": 1596532,
    "AVGO": 1730168,
    "CBRS": 2021728,
    "CLS": 1030894,
    "GOOG": 1652044,
    "MRVL": 1835632,
    "NVDA": 1045810,
    "PDD": 1737806,
    "PLAB": 810136,
    "TSM": 1046179,
}
IR_NEWS = r"news-releases/news-release-details/[^/]+/?"
IR_FILES = r"static-files/[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
ISSUERS = {
    "AEHR": {"www.aehr.com": r"[0-9]{4}/[0-9]{2}/aehr-[^/]+/?"},
    "ANET": {
        "investors.arista.com": r"Communications/Press-Releases-and-Events/Press-Release-Detail/[0-9]{4}/[^/]+(?:/default\.aspx|/)?",
        "s21.q4cdn.com": r"861911615/files/(?:doc_financials|doc_news)/.+\.pdf",
    },
    "AVGO": {"investors.broadcom.com": f"(?:{IR_NEWS}|{IR_FILES})"},
    "CBRS": {"investors.cerebras.ai": f"(?:{IR_NEWS}|{IR_FILES})"},
    "CLS": {"celestica.gcs-web.com": f"(?:{IR_NEWS}|{IR_FILES})"},
    "GOOG": {
        "abc.xyz": r"files/doc_financials/[0-9]{4}/.+\.pdf",
        "s206.q4cdn.com": r"479360582/files/doc_financials/[0-9]{4}/.+\.pdf",
    },
    "MRVL": {
        "investor.marvell.com": r"(?:news-events/press-releases/detail/[0-9]+/[^/]+|_assets/[a-f0-9]+/marvell/.+\.pdf|sec-filings/all-sec-filings/content/.+\.html?)",
        "www.marvell.com": r"company/newsroom/[^/]+\.html",
    },
    "NVDA": {
        "nvidianews.nvidia.com": r"news/[^/]+",
        "s201.q4cdn.com": r"141608511/files/(?:doc_financials|content_files|doc_news)/.+\.pdf",
    },
    "PDD": {"investor.pddholdings.com": f"(?:{IR_NEWS}|{IR_FILES})"},
    "PLAB": {"photronicsinc.gcs-web.com": f"(?:{IR_NEWS}|{IR_FILES})"},
    "TSM": {
        "investor.tsmc.com": r"(?:english|chinese|schinese)/(?:quarterly-results/[0-9]{4}/q[1-4]|encrypt/files/encrypt_file/(?:reports|qr)/.+\.pdf)",
        "pr.tsmc.com": r"english/news/[0-9]+",
    },
    "VT": {
        "workplace.vanguard.com": r"assets/corp/fund_communications/pdf_publish/us-products/fact-sheet/F3141\.pdf"
    },
}
# Require a direct release from the authority responsible for the specific fact.
AUTHORITIES = {
    "www.ftc.gov": r"news-events/news/press-releases/[0-9]{4}/[0-9]{2}/[^/]+",
    "www.justice.gov": r"opa/pr/[^/]+",
    "digital-strategy.ec.europa.eu": r"en/news/[^/]+",
    "www.bls.gov": r"news\.release/archives/[a-z0-9_]+_[0-9]{8}\.htm",
    "www.bea.gov": r"news/[0-9]{4}/[^/]+",
    "www.federalreserve.gov": r"newsevents/pressreleases/[a-z]+[0-9]{8}[a-z]\.htm",
}


def primary_source(symbol: str, url: str) -> bool:
    """Offline publisher check. The independent evidence review verifies the actual claim."""
    match = re.fullmatch(r"https://([a-z0-9.-]+)/((?:[A-Za-z0-9_.,()/-]|%20)+)", url)
    if not match or symbol not in ISSUERS:
        return False
    host, path = match.groups()
    if any(s in ("", ".", "..") for s in path.removesuffix("/").split("/")):
        return False
    if host == "www.sec.gov":
        filing = re.fullmatch(r"Archives/edgar/data/([0-9]+)/[0-9]{18}/[A-Za-z0-9_-]+\.html?", path)
        return bool(filing and filing[1] == str(CIKS.get(symbol)))
    pattern = ISSUERS[symbol].get(host) or AUTHORITIES.get(host)
    return bool(pattern and re.fullmatch(pattern, path))


TICKER = r"[A-Z][A-Z0-9.-]{0,14}"


def pin(symbol: str, prediction: Row) -> str:
    raw = json.dumps([symbol, prediction], sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def project(src: Row, published: Row, key: str, answer: Row) -> Row:
    """Preserve every field outside the answer. Require an unambiguous open prediction."""
    result = deepcopy(src)
    (claim,) = [p for p in result["predictions"] if p["id"] == key]
    (prior,) = [p for p in published["predictions"] if p["id"] == key]
    registered = date.fromisoformat(prior["registered_date"])
    target = date.fromisoformat(prior["target_date"])
    available = date.fromisoformat(answer["outcome_available_date"])
    resolved = date.fromisoformat(answer["resolved_date"])
    today = datetime.now(timezone.utc).date()
    observation = answer["outcome_observation"]
    if not (
        isinstance(key, str)
        and key.strip()
        and claim.get("resolved") is False
        and isinstance(claim.get("claim"), str)
        and claim["claim"].strip()
        and type(claim["probability"]) in (int, float)
        and 0 <= claim["probability"] <= 1
        and str(available) == answer["outcome_available_date"]
        and str(resolved) == answer["resolved_date"]
        and all(claim.get(k) is None for k in ANSWER)
        and pin(src["symbol"], {"registered_date": prior["registered_date"], **claim})
        == pin(published["symbol"], prior)
        and registered < target <= resolved <= today
        and registered < available <= resolved
        and set(answer) == set(ANSWER)
        and type(answer["outcome"]) is bool
        and primary_source(src["symbol"], answer["outcome_source"])
        and re.fullmatch("[a-f0-9]{64}", answer["outcome_source_sha256"])
        and isinstance(observation, str)
        and observation.isprintable()
        and 10 <= len(observation.strip()) <= 500
    ):
        raise ValueError("Ineligible prediction or evidence")
    claim.update({name: answer[name] for name in ANSWER}, resolved=True)
    return result


def paths(symbol: str) -> tuple[str, str]:
    if not re.fullmatch(TICKER, symbol):
        raise ValueError("Invalid symbol")
    return f"valuation/assumptions/{symbol}.json", f"data/analysis/{symbol}.json"


def render(data: Row) -> bytes:
    return (json.dumps(data, indent=4, ensure_ascii=False, allow_nan=False) + "\n").encode()


def build(symbol: str, key: str, answer: Row, read: Callable[[str], bytes]) -> dict[str, bytes]:
    source, output = paths(symbol)
    src, published = json.loads(read(source)), json.loads(read(output))
    if render(published) != read(output):
        raise ValueError("Unrecognized projection format")
    if src["symbol"] != symbol:
        raise ValueError("Symbol mismatch")
    updated = project(src, published, key, answer)
    generated = project(published, published, key, answer)
    prediction = next(p for p in generated["predictions"] if p["id"] == key)
    line = f'PINS.append("{pin(symbol,prediction)}")\n'.encode()
    test = read(TEST)
    anchor = b"PINS: list[str] = []\n"
    if test.count(anchor) != 1 or line in test:
        raise ValueError("Invalid regression ledger")

    def part(data: Row) -> bytes:
        row = next(p for p in data["predictions"] if p["id"] == key)
        return textwrap.indent(render(row).decode().rstrip(), " " * 8).encode()

    # Assumptions use Prettier for some arrays outside the predictions list.
    original = read(source)
    if original.count(part(src)) != 1:
        raise ValueError("Ambiguous prediction formatting")
    return {
        source: original.replace(part(src), part(updated)),
        output: render(generated),
        TEST: test.replace(anchor, anchor + line),
    }


def valid_delta(symbol: str, before: Callable[[str], bytes], after: dict[str, bytes]) -> bool:
    source, _ = paths(symbol)
    old = json.loads(before(source))["predictions"]
    new = json.loads(after[source])["predictions"]
    (p,) = [
        y
        for x, y in zip(old, new, strict=True)
        if x.get("resolved") is False and y.get("resolved") is True
    ]
    return after == build(symbol, p["id"], {k: p[k] for k in ANSWER}, before)


def eligible(changes: set[str], base: str, head: str) -> bool:
    """Compare complete trees, modes and blobs, never truncated patches or branch names."""
    if TEST not in changes or len(changes) != 3:
        return False
    try:
        return _check(changes, base, head)
    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        OSError,
        RecursionError,
        subprocess.CalledProcessError,
    ):
        return False


def _check(changes: set[str], base: str, head: str) -> bool:
    (symbol,) = [Path(p).stem for p in changes if p.startswith("valuation/assumptions/")]
    if changes != {TEST, *paths(symbol)} or not all(
        re.fullmatch("[0-9a-f]{40}", s) for s in (base, head)
    ):
        return False

    before, after = changed_blobs(changes, base, head)
    return valid_delta(symbol, before.__getitem__, after)


def changed_blobs(
    changes: set[str], base: str, head: str
) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Read a single direct child of trusted main, rejecting extra paths and modes."""
    if not all(re.fullmatch("[0-9a-f]{40}", s) for s in (base, head)):
        raise ValueError("Invalid revision")

    def api(path: str) -> Row:
        result: Row = json.loads(
            subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/git/" + path])
        )
        return result

    def files(sha: str) -> dict[str, tuple[str, str]]:
        tree = api(f"trees/{sha}?recursive=1")
        if tree["truncated"] is not False:
            raise ValueError("Incomplete tree")
        return {r["path"]: (r["mode"], r["sha"]) for r in tree["tree"] if r["type"] != "tree"}

    def blob(entry: tuple[str, str]) -> bytes:
        mode, sha = entry
        if mode != "100644":
            raise ValueError("Regular files only")
        return base64.b64decode(api("blobs/" + sha)["content"])

    if [p["sha"] for p in api("commits/" + head)["parents"]] != [base]:
        raise ValueError("Stale base")
    prev, current = files(base), files(head)
    if {p for p in prev.keys() | current.keys() if prev.get(p) != current.get(p)} != changes:
        raise ValueError("Unexpected paths")
    before = {p: blob(prev[p]) for p in changes}
    return before, {p: blob(current[p]) for p in changes}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol")
    parser.add_argument("prediction")
    parser.add_argument(
        "answer", type=Path, help="Private JSON with the five approved public fields only"
    )
    parser.add_argument(
        "document", type=Path, help="Private copy of the exact reviewed primary document"
    )
    args = parser.parse_args()
    answer = json.loads(args.answer.read_bytes())
    raw = args.document.read_bytes()
    if not raw.strip() or set(answer) != set(ANSWER) - {"outcome_source_sha256"}:
        raise ValueError("Require a primary document and exactly five public answer fields")
    answer["outcome_source_sha256"] = hashlib.sha256(raw).hexdigest()
    files = build(
        args.symbol,
        args.prediction,
        answer,
        lambda path: Path(path).read_bytes(),
    )
    for path, raw in files.items():
        Path(path).write_bytes(raw)


if __name__ == "__main__":
    main()
