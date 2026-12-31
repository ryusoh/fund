"""Count new timing decisions and isolate each override in two private paper books."""

from __future__ import annotations

import statistics
from datetime import date

from scripts.analysis import timing_books as books
from scripts.analysis.valuation_learning import Row

RULES = {"E": ("C", "adaptive", "posterior"), "F": ("E", "predictive", "statePosterior")}


def positions(prior: Row | None) -> Row:
    return {
        key: book
        for case in (prior or {}).get("comparisons", {}).values()
        for key, book in case["books"].items()
    }


def _age(entry: date, model: Row) -> str:
    if not model["trials"]:
        return "untrained"
    if "trainedThrough" not in model:
        return "unknown"
    days = (entry - date.fromisoformat(model["trainedThrough"])).days
    if days <= 0:
        raise ValueError("Timing outcome must precede registration session")
    return "1-7" if days <= 7 else "8-30" if days <= 30 else "31+"


def register(entry: date, prior: Row | None, current: Row, plan: Row) -> Row:
    rows, signals = plan["decisions"], plan["signals"]
    cases = dict((prior or {}).get("comparisons", {}))
    decisions: Row = {}
    for lane in books.RATES:
        for arm, (control, name, model) in RULES.items():
            key = lane + arm
            book = current[key]
            for s, order in plan["schedules"][key]["orders"].items():
                parent = order["parent"]
                if order["amount"] <= 0 or parent != f"{entry}/{s}/{key}":
                    continue
                signal = signals[s]
                reference = books._stage(lane + control, rows[s][key], signal)
                split = s in plan["schedules"][key]["pending"]
                forecast = signal.get(name, {}).get(lane)
                decisions[parent] = {
                    "book": key,
                    "entry": str(entry),
                    "ageDays": _age(entry, plan[model]),
                    "forecast": forecast is not None,
                    "call": forecast and forecast["action"],
                    "split": split,
                    "override": reference != split,
                }
                if reference != split:
                    clone = {**book, "pending": {}}
                    cases[parent] = {
                        "symbol": s,
                        "lane": lane,
                        "split": split,
                        "approved": order["target"] * book["nav"] - book["assets"].get(s, 0),
                        "books": {parent + leg: clone for leg in ("A", "B")},
                    }

    comparisons = {}
    for parent, case in cases.items():
        opening = parent in decisions
        symbol = case["symbol"]
        schedules = books.matched_schedules(
            case["books"],
            rows,
            signals,
            entry,
            symbol,
            opening,
            decisions[parent]["book"] if opening else None,
        )
        due = schedules[parent + "B"]["pending"][symbol]["due"] if opening else case["due"]
        comparisons[parent] = {**case, "due": due, "schedules": schedules}
    return {"decisions": decisions, "comparisons": comparisons}


def settle(day: date, prior: Row | None, plan: Row, ratios: Row) -> Row:
    audit = plan.get("evaluation", {})
    pending: Row = {}
    completed: Row = {}
    cases = audit.get("comparisons", {})
    if not set((prior or {}).get("comparisons", {})).issubset(cases) and plan:
        raise ValueError("Missing pending timing comparison")
    if not plan:
        for parent in (prior or {}).get("comparisons", {}):
            completed[parent] = {"excluded": "unplanned session"}
    for parent, case in cases.items():
        updated = {
            key: books.execute(
                book,
                case["schedules"][key],
                ratios,
                books.RATES[case["lane"]] / 10000,
                plan["clusters"],
            )
            for key, book in case["books"].items()
        }
        full, split = updated[parent + "A"], updated[parent + "B"]
        s = case["symbol"]
        if parent in audit["decisions"] and full["fills"][s] <= split["fills"][s] + 1e-12:
            completed[parent] = {"excluded": "indistinguishable fills"}
        elif str(day) < case["due"]:
            pending[parent] = {**case, "books": updated}
            del pending[parent]["schedules"]
        else:
            delta = (split["nav"] - full["nav"]) * 10000 / case["approved"]
            completed[parent] = {
                "netBenefitBps": delta if case["split"] else -delta,
                "books": updated,
                "approved": case["approved"],
            }
    return {
        "timingDecisions": audit.get("decisions", {}),
        "comparisons": pending,
        "completedComparisons": completed,
    }


def _metrics(rows: list[Row]) -> Row:
    benefits = [row["netBenefitBps"] for row in rows if "netBenefitBps" in row]
    without = benefits.copy()
    if max(benefits, default=0) > 0:
        without.remove(max(benefits))
    overrides = sum(row["override"] for row in rows)
    excluded = sum("excluded" in row for row in rows)
    return {
        "eligible": len(rows),
        "forecasts": sum(row["forecast"] for row in rows),
        "explicitCalls": sum(row["call"] is not None for row in rows),
        "overrides": overrides,
        "overrideRate": overrides / len(rows) if rows else None,
        "scored": len(benefits),
        "excluded": excluded,
        "pending": overrides - len(benefits) - excluded,
        "meanBenefitBps": statistics.fmean(benefits) if benefits else None,
        "meanWithoutBestWinBps": statistics.fmean(without) if without else None,
    }


def summarize(scores: list[Row]) -> Row:
    report = books.summary(scores)
    active = [s for s in scores if "timingDecisions" in s]
    if not active:
        return report
    outcomes = {p: v for s in active for p, v in s["completedComparisons"].items()}
    decisions = {
        p: d | outcomes.get(p, {}) for s in active for p, d in s["timingDecisions"].items()
    }
    for lane in books.RATES:
        for arm, (control, name, _) in RULES.items():
            rows = [row for row in decisions.values() if row["book"] == lane + arm]
            report[lane][name]["decisions"] = {
                "since": active[0]["session"],
                "control": control,
                **_metrics(rows),
                "byYear": {
                    year: _metrics([r for r in rows if r["entry"][:4] == year])
                    for year in sorted({r["entry"][:4] for r in rows})
                },
                "byTrainingAgeDays": {
                    age: _metrics([r for r in rows if r["ageDays"] == age])
                    for age in sorted({r["ageDays"] for r in rows})
                },
            }
    return report
