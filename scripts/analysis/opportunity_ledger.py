"""Blind, versioned agent responses and one prospective decision per private case."""

from datetime import date, datetime, timedelta
from pathlib import Path

from scripts.analysis import decision_attribution as trades
from scripts.analysis import valuation_fees as fees
from scripts.analysis import valuation_outcomes as market
from scripts.analysis.opportunity_discovery import WEEK, ticker
from scripts.analysis.opportunity_economics import reverse
from scripts.analysis.research_review import field, require
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row, _number
from scripts.analysis.valuation_replay import _hash

ROLES = {
    "discovery": "Which change is overlooked? Identify its economic mechanism and base rate.",
    "fundamental": "Estimate revenue, net margin, diluted shares and owner cash per share without market anchors.",
    "expectations": "Invert the quote. Document the consensus basis, exit multiple and assumptions priced in.",
    "adversarial": "What falsifies the thesis? Test financing, dilution, supplier overlap and permanent loss.",
    "catalyst": "When could the gap close? Specify the observable milestone and delay risk.",
    "portfolio": "What capital would fund this idea? Compare shared downside, liquidity and opportunity cost.",
}
QUESTION = "Probability that the stock beats VT in USD total return over 12 months from the next session after the decision"
POLICY = "opportunity-v1"
CASH = "USD:CASH"


def _freeze(path: Path, row: Row) -> Row:
    saved = _save(path, row)
    require(saved["digest"] == _hash(row), "Immutable record already exists")
    return saved


def case_path(state: Path, case: str) -> Path:
    return state / "cases" / _hash(dict(case=case))


def open_case(state: Path, spec: Row, now: datetime) -> Row:
    report = _read(state / "latest.json")
    latest = report["snapshot"]
    symbol = ticker(field(spec, "symbol"))
    case = field(spec, "id")
    require(case == case.strip() and symbol != "VT", "Invalid case or benchmark")
    row = latest["coverage"][symbol]
    mark = datetime.fromisoformat(row["marketTime"])
    seen = datetime.fromisoformat(latest["asOf"])
    require(now - WEEK <= mark <= seen <= now, "Need recent observation")
    assignment = dict(
        id=case,
        symbol=symbol,
        opened=now.isoformat(),
        policy=POLICY,
        expires=min(mark + WEEK, now + timedelta(days=2)).isoformat(),
        report=report["digest"],
        observation=row,
        question=QUESTION,
        group=field(spec, "independenceGroup"),
    )
    return _freeze(case_path(state, case) / "case.json", assignment)


def packet(origin: Row, role: str) -> Row:
    task = origin["snapshot"]
    row = task["observation"]
    brief = dict(
        symbol=task["symbol"],
        cutoff=task["opened"],
        role=role,
        assignment=ROLES[role],
        question=task["question"],
        expires=task["expires"],
    )
    if role == "expectations":
        brief["priceUSD"] = row["price"]
    return {**brief, "key": _hash(dict(origin=origin["digest"], brief=brief))}


def numeric(data: Row, key: str, low: float, high: float) -> float:
    v = _number(data.get(key))
    if v is None or not low <= v <= high:
        raise ValueError("Invalid " + key)
    return v


def _answer(role: str, spec: Row, task: Row) -> None:
    for k in ("worker", "version", "rationale", "locator", "source"):
        field(spec, k)
    published = datetime.fromisoformat(spec["published"])
    require(
        spec["source"].startswith("https://")
        and published.tzinfo
        and published <= datetime.fromisoformat(task["opened"]),
        "Evidence after cutoff or missing URL",
    )
    numeric(spec, "probability", 0, 1)
    if role == "fundamental":
        numeric(spec, "salesM", 0.001, 1e9)
        numeric(spec, "margin", -1, 1)
        numeric(spec, "sharesM", 0.001, 1e9)
        numeric(spec, "ownerCashPerShare", -1e9, 1e9)
    elif role == "expectations":
        numeric(spec, "exitPE", 1, 500)
        field(spec, "basis")
    elif role == "adversarial":
        field(spec, "falsifier")
        numeric(spec, "loss", 0, 1)
    elif role == "catalyst":
        require(type(spec["days"]) is int, "Whole calendar days required")
        numeric(spec, "days", 1, 360)
        numeric(spec, "upside", 0.001, 100)
        field(spec, "milestone")
    elif role == "portfolio":
        if spec["alternative"] == CASH:
            require(spec["alternativeReturn"] == 0, "Idle cash earns zero")
        else:
            require(ticker(spec["alternative"]) != task["symbol"], "Need a different funding asset")
        numeric(spec, "weight", 0, 1)
        numeric(spec, "alternativeReturn", -1, 100)
    else:
        field(spec, "mechanism")


def submit(folder: Path, role: str, spec: Row, now: datetime) -> Row:
    origin = _read(folder / "case.json")
    task = origin["snapshot"]
    require(task["opened"] <= now.isoformat() < task["expires"], "Outside forecast window")
    require(packet(origin, role)["key"] == spec["key"], "Wrong role or assignment")
    _answer(role, spec, task)
    for r in ROLES:
        path = folder / (r + ".json")
        if path.exists():
            worker = _read(path)["snapshot"]["answer"]["worker"]
            require(
                worker.strip().casefold() != spec["worker"].strip().casefold(),
                "Independent workers required",
            )
    return _freeze(folder / (role + ".json"), dict(registeredAt=now.isoformat(), answer=spec))


def reveal(folder: Path, now: datetime) -> Row:
    origin = _read(folder / "case.json")
    task = origin["snapshot"]
    responses: Row = {}
    for role in ROLES:
        row = _read(folder / (role + ".json"))["snapshot"]
        require(
            task["opened"] <= row["registeredAt"] <= now.isoformat()
            and row["registeredAt"] < task["expires"]
            and packet(origin, role)["key"] == row["answer"]["key"],
            "Unlinked forecast",
        )
        responses[role] = row["answer"]
    require(
        len({a["worker"].strip().casefold() for a in responses.values()}) == len(ROLES),
        "Repeated worker",
    )
    f, e, c = (responses[r] for r in ("fundamental", "expectations", "catalyst"))
    price = task["observation"]["price"]
    years = 5
    eps = f["salesM"] * f["margin"] / f["sharesM"]
    required = reverse(price, years, e["exitPE"])
    return dict(
        task=task,
        responses=responses,
        implied=dict(
            years=years,
            operatingEPS=eps,
            terminalReturn=(eps * e["exitPE"] / price) ** (1 / years) - 1 if eps > 0 else None,
            requiredEPS=required,
            requiredSalesM=(
                {k: v * f["sharesM"] / f["margin"] for k, v in required.items()}
                if f["margin"] > 0
                else None
            ),
            requiredMargin={k: v * f["sharesM"] / f["salesM"] for k, v in required.items()},
            payoffDays=c["days"],
            delayedPayoffDays=c["days"] + 365,
        ),
    )


def _switch(answers: Row, spec: Row) -> Row:
    """Compare one funded slice against staying put through each assumed realization date."""
    funding, event = answers["portfolio"], answers["catalyst"]
    rate = numeric(spec, "roundTripBps", 1, 1000) / 20000
    tax = numeric(spec, "switchTaxBps", 0, 10000) / 10000 if "switchTaxBps" in spec else None
    upside = event["upside"]
    loss = answers["adversarial"]["loss"]
    forecast = funding["alternativeReturn"]
    stress = {}
    for days in (event["days"], event["days"] + 365):
        hurdle = (1 + forecast) ** (days / 365)
        gross = (1 + upside) * (1 - rate) / (1 + rate)
        stress[str(days)] = dict(
            upsideSpread=gross - hurdle,
            downsideSpread=(1 - loss) * (1 - rate) / (1 + rate) - hurdle,
            afterSwitchTaxSpread=None if tax is None else gross * (1 - tax) - hurdle,
        )
    return dict(
        alternative=funding["alternative"],
        forecast=forecast,
        switchTaxFraction=tax,
        spreadsByDay=stress,
    )


def decide(folder: Path, spec: Row, fit: Row, now: datetime, current: Row) -> Row:
    case = reveal(folder, now)
    task = case["task"]
    require(now.isoformat() < task["expires"], "Expired case")
    action = spec["action"]
    require(action in {"BUY", "ADD", "SELL", "TRIM", "EXIT", "PASS", "HOLD"}, "Unknown action")
    if task["observation"]["blocked"] or current["blocked"]:
        require(action in {"PASS", "HOLD"}, "Missing quote or new hold")
    answers = case["responses"]
    estimates = {r: a["probability"] for r, a in answers.items()}
    weights = {
        r: fit["weights"].get(_hash(dict(role=r, version=a["version"])), 1.0)
        for r, a in answers.items()
    }
    p = sum(estimates[r] * w for r, w in weights.items()) / sum(weights.values())
    plain = sum(estimates.values()) / len(estimates)
    pfolio = answers["portfolio"]
    if action in ("ADD", "BUY", "HOLD"):
        require(
            0 < pfolio["weight"] <= min(task["observation"]["cap"], current["cap"]),
            "Outside paper cap",
        )
    catalyst = answers["catalyst"]
    start = market._session(now.date() + timedelta(days=1))
    decision = dict(
        **case,
        registeredAt=now.isoformat(),
        current=current,
        entry=start.isoformat(),
        review=(start + timedelta(days=catalyst["days"])).isoformat(),
        action=action,
        reason=field(spec, "reason"),
        scores=dict(**estimates, equal=plain, learned=p),
        training=fit["training"],
        weights=weights,
        roundTripBps=numeric(spec, "roundTripBps", 1, 1000),
        opportunityCost=_switch(answers, spec),
    )
    return _freeze(folder / "decision.json", decision)


def observe(folder: Path, spec: Row, now: datetime) -> Row:
    record = _read(folder / "decision.json")
    decision = datetime.fromisoformat(record["snapshot"]["registeredAt"])
    start = market._session(decision.date() + timedelta(days=1))
    public = datetime.fromisoformat(field(spec, "published"))
    require(
        public.tzinfo
        and decision < public <= now
        and now.date() < market._session(market.anniversary(start, 12)),
        "Outside observation window",
    )
    require(
        isinstance(spec["confirmed"], bool) and field(spec, "source").startswith("https://"),
        "Verified binary milestone required",
    )
    return _freeze(
        folder / "milestone.json",
        dict(
            decision=record["digest"],
            observed=now.isoformat(),
            confirmed=spec["confirmed"],
            source=spec["source"],
            published=spec["published"],
            locator=field(spec, "locator"),
            evidence=field(spec, "evidence"),
        ),
    )


def observation(folder: Path, record: Row, today: date) -> Row | None:
    path = folder / "milestone.json"
    if not path.exists():
        return None
    saved = _read(path)["snapshot"]
    require(
        saved["decision"] == record["digest"] and saved["observed"][:10] <= str(today),
        "Wrong milestone or observation date",
    )
    return dict(saved)


def fills(path: Path, decisions: list[Row], now: datetime) -> Row:
    """Only explicit prior IDs. Missing fees stay unknown and split rows count once per parent."""
    parents = {d["task"]["id"]: d for d in decisions}
    linked: Row = {}
    missing = invalid = 0
    for side, day, row in fees._fills(path, now.date() + timedelta(days=1)):
        key = row.get("Decision ID", "").strip()
        if key not in parents:
            missing += 1
            continue
        d = parents[key]
        if (
            str(day) <= d["registeredAt"][:10]
            or row["Security"].strip().upper() != d["task"]["symbol"]
            or side != trades._journal_direction(d["action"])
        ):
            invalid += 1
            continue
        entry = linked.setdefault(
            key, dict(first=str(day), count=0, notional=0.0, fees=0.0, missingFees=0)
        )
        entry["count"] += 1
        entry["first"] = min(str(day), entry["first"])
        payment = fees._payment(row) if row.get("Fee", "").strip() else None
        if payment is None:
            entry["missingFees"] += 1
        else:
            entry["notional"] += payment[0]
            entry["fees"] += payment[1]
    for entry in linked.values():
        gross, paid = entry.pop("notional"), entry.pop("fees")
        entry["feeBps"] = None if entry["missingFees"] else 10000 * paid / gross
    return dict(parents=linked, invalid=invalid, unlinked=missing)
