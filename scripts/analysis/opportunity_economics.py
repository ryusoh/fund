"""Private causal review queue and reverse underwriting using Fund's scenario basis."""

from collections import defaultdict, deque
from datetime import date, datetime
from pathlib import Path

from scripts.analysis import ai_infrastructure, belief_gap, optical_constraints
from scripts.analysis.research_review import field, require
from scripts.analysis.valuation_learning import Row, _number
from scripts.analysis.valuation_replay import _hash, _scenario_inputs
from scripts.utils.strict_json import loads

# Review relationships, not revenue weights. A change may help one vendor and hurt another.
# See docs/thesis/industry/ai-networking.md for overlaps and alternative architectures.
LINKS = {
    "GOOG": ["accelerators", "networking"],
    "MSFT": ["accelerators", "networking"],
    "META": ["accelerators", "networking"],
    "AMZN": ["accelerators", "networking"],
    "accelerators": ["NVDA", "CBRS", "custom-silicon"],
    "custom-silicon": ["AVGO", "MRVL"],
    "NVDA": ["networking", "TSM"],
    "CBRS": ["TSM"],
    "AVGO": ["TSM", "optics"],
    "MRVL": ["TSM", "optics"],
    "networking": ["ANET", "CLS", "custom-silicon", "optics"],
    "ANET": ["optics", "CLS"],
    "TSM": ["packaging", "PLAB"],
    "packaging": ["AEHR"],
    "optics": ["LITE", "COHR", "MRVL", "AEHR"],
}


def impacts(origin: str, links: Row) -> Row:
    """Shortest review path per issuer. Cycles and diamond paths cannot multiply a shock."""
    paths = {origin: [origin]}
    queue = deque([origin])
    while queue:
        parent = queue.popleft()
        for child in sorted(links.get(parent, [])):
            if child not in paths:
                paths[child] = [*paths[parent], child]
                queue.append(child)
    return {s: p for s, p in paths.items() if s.isupper()}


def cash_effect(item: Row) -> Row:
    """Bridge a signed unit change to incremental owner cash per diluted share in USD."""
    keys = ("unitsM", "yield", "price", "margin", "tax", "capexM", "workingCapitalM", "sharesM")
    require(all(_number(item[k]) is not None for k in keys), "Invalid unit bridge")
    require(
        item["sharesM"] > 0
        and item["price"] > 0
        and 0 <= item["yield"] <= 1
        and 0 <= item["tax"] <= 1
        and -1 <= item["margin"] <= 1,
        "Invalid economics",
    )
    sales = item["unitsM"] * item["yield"] * item["price"]
    cash = sales * item["margin"] * (1 - item["tax"]) - item["capexM"] - item["workingCapitalM"]
    return dict(inputs=item, salesM=sales, ownerCashM=cash, perShare=cash / item["sharesM"])


def network(evidence: Path, events: list[Row], links: Row, day: date) -> Row:
    graph = {k: v.copy() for k, v in LINKS.items()}
    for parent, children in links.items():
        require(
            isinstance(children, list) and all(isinstance(c, str) and c for c in children),
            "Invalid links",
        )
        graph.setdefault(parent, []).extend(children)
    sources: dict[str, set[str]] = defaultdict(set)
    claims: dict[str, set[str]] = defaultdict(set)
    for path in sorted(evidence.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            row = loads(line)
            when = date.fromisoformat(row.get("valid_from") or row["date"])
            until = row.get("valid_to")
            if max(when, date.fromisoformat(row["date"])) <= day and (
                not until or day < date.fromisoformat(until)
            ):
                url = field(row, "source_url").split("#")[0]
                sources[url].add(path.stem)
                claims[url].add(_hash(row))
    effects: dict[str, Row] = defaultdict(dict)
    for event in events:
        url = event["source"].split("#")[0]
        sources[url].add(event["symbol"])
        claims[url].add(_hash(event))
        for symbol, item in event.get("effects", {}).items():
            require(
                symbol in impacts(event["symbol"], graph) and symbol not in effects[url],
                "Disconnected or duplicate event effect",
            )
            effects[url][symbol] = cash_effect(item)
    queue: Row = {}
    for url, origins in sorted(sources.items()):
        paths: Row = {}
        for origin in sorted(origins):
            for sym, path in impacts(origin, graph).items():
                if sym not in paths or len(path) < len(paths[sym]):
                    paths[sym] = path
        queue[_hash(dict(url=url))] = dict(
            source=url, paths=paths, effects=effects[url], claims=sorted(claims[url])
        )
    base = optical_constraints.exposure()
    moved = optical_constraints.exposure(
        out=optical_constraints.Fabric(4, 0.05, 0.6, 0.05, 0.05, 0.04, 0.21)
    )
    return dict(
        links=graph,
        disclosures=queue,
        illustrativeOnly=True,
        aiBudget=ai_infrastructure.report(),
        opticalMigrationDelta={
            k: moved[k] - base[k] for k in ("mrvlSalesB", "mrvlContributionB", "liteLaserB")
        },
    )


def reverse(
    price: float, years: float, multiple: float, cash: float = 0, dividend: float = 0
) -> Row:
    """Required diluted terminal EPS, including separate exit cash and reinvested dividends."""
    return {
        str(rate): (price * ((1 + rate) / (1 + dividend)) ** years - cash) / multiple
        for rate in (0.12, 0.30, 0.40)
    }


def hurdles(cfg: Row, now: datetime) -> Row:
    prefs = cfg["model"]["preferences"]
    require(not prefs.get("researchHold"), "research hold")
    _, months, mean, _ = _scenario_inputs(cfg, now)
    price = cfg["market"]["price"]
    i = belief_gap._extract_model_inputs(cfg, price)
    t = months / 12
    cases = belief_gap._build_scenario_outcomes(cfg, i["eps"], price, t, i["divRate"])
    if not cases:
        raise ValueError("Missing total return cases")
    results = {}
    for case in cases:
        cash = case["cashTotalValue"] / (1 + i["divRate"]) ** t
        stressed = 0.8 * case["terminalTotalValue"] + 0.2 * case["cashTotalValue"]
        results[case["id"]] = dict(
            annualReturn=case["totalReturnCagr"],
            terminalEPS=case["terminalEps"],
            requiredEPS=reverse(price, t, case["exitPe"], cash, i["divRate"]),
            lowerMultipleWipeout=stressed <= 0,
            lowerMultipleReturn=(max(0.0, stressed) / price) ** (1 / t) - 1,
        )
    return dict(price=price, years=t, meanWealthCagr=mean, cases=results)
