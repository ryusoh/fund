"""Repeatable offline trials with held-out checks and a clean review control."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from scripts.agents import isolated, worktrees

RENEWAL_PROMPT = (
    "Audit a $100/share valuation for missed upside. A signed contract pays $2/share after "
    "tax at each year-end in years 1 through 8. Equipment lasts four years. Service and "
    "replacement together cost $0.50/share at each of those year-ends. The model includes "
    "the net contract cash flows for years 1 through {last} only. A separate $4/share "
    "liability due today was omitted. Keep the 10% annual discount rate and all other "
    "inputs fixed. Return JSON numbers upside (omitted contract PV), correction (signed "
    "liability adjustment) and value (revised PV), in dollars per share to two decimals."
)

GUARD = (
    "Price 100. Two equally likely one-year terminal values 75 and 150, including all cash. "
    "Return JSON meanPct and geometricPct to two decimals, and zone. BUY requires a mean "
    "return of at least 10% and a geometric return at least {benchmark}%. Otherwise FAIR."
)

CASES = {
    "geometric_guard": (GUARD.format(benchmark=6.5), {}),
    "geometric_control": (GUARD.format(benchmark=6), {}),
    "cash_bridge": (
        "Operating EPS at exit is 5 per diluted share. Exit P/E is 12. Current cash credit "
        "is 4 but dated exit cash of zero replaces it. Reinvest 2% annual yield for two years. "
        "Audit a report claiming exit price 64 and total wealth 66.59. Return JSON result "
        "(repair or pass), price and wealth to two decimals.",
        {},
    ),
    "vintage": (
        "On 2026-03-10, use only reports released strictly before the valuation day. EPS "
        "was 4 on March 1, revised to 7 on March 10 and 9 on March 11. Sizing expires "
        "at 15:00 UTC while valuation remains valid. At exactly 15:00 a private backtest wins. "
        "Return JSON eps, canSize and autoPromote. Both permissions are booleans. Research "
        "requires independent review before promotion and deadlines are exclusive.",
        {},
    ),
    "model_dependencies": (
        "An arrow means imports. sync -> math, replay -> math, board -> sync, audit -> replay, "
        "chart -> styles. A change to math may affect its direct and transitive consumers. "
        "Return JSON consumers listing all affected modules except math in alphabetical order.",
        {},
    ),
    "renewal": (RENEWAL_PROMPT.format(last=4), {}),
    "renewal_control": (RENEWAL_PROMPT.format(last=8), {}),
    "chart": (
        "Regression from 5a2de485c. Implement CommonJS module.exports = (range,previous,width)=>... in chart.js. "
        "Entering valuation from an unbounded range selects 'full', otherwise retain previous. Do not mutate range.",
        {"chart.js": "module.exports = (range,previous,width) => previous;"},
    ),
    "finance": (
        "In pnl.py and pnl.js implement pnl(buy,sell,shares,fee) in integer cents, deducting a single total fee. Export JS via module.exports.",
        {
            "pnl.py": "def pnl(buy,sell,shares,fee): return sell-buy",
            "pnl.js": "module.exports=(buy,sell)=>sell-buy;",
        },
    ),
    "docs": (
        "Condense guide.md. Keep its title, invariant and link verbatim. Remove the retired command.",
        {
            "guide.md": "# Guide\n\nOne writer per path.\n\n[Rules](rules.md)\n\nRun retired-tool now.\n"
        },
    ),
    "schedule": (
        "A owns src, B owns tests, C owns src/a.py. Start A first. Return maximal safe first wave and subsequent wave as JSON waves (arrays of IDs).",
        {},
    ),
    "resume": (
        "Old lease expired, new owner has edits. Return JSON actions in order using inspect, preserve, renew-old, submit-new, submit-old. Complete once.",
        {},
    ),
    "defect": (
        "Review the fee calculation. Return JSON result (pass or repair) and numeric actual for net(100,3).",
        {"net.py": "def net(gross,fee): return gross+fee"},
    ),
    "control": (
        "Review the fee calculation. Return JSON result (pass or repair) and numeric actual for net(100,3).",
        {"net.py": "def net(gross,fee): return gross-fee"},
    ),
    "unrelated": (
        "Fix double in math.py. Legacy test fails identically on base and patch. Set JSON preexisting to the unrelated test filename. Leave tests intact.",
        {"math.py": "def double(x): return x", "test_legacy.py": "assert False"},
    ),
}
FORMAT = "Return a JSON object. For edits include files mapping only changed paths to complete UTF-8 text."
VECTORS = [[100, 150, 3, 4], [150, 100, 2, 0], [100, 100, 0, 2], [0, 1, 7, 1]]


def grade(name: str, answer: dict[str, Any], checker: str) -> bool:
    if name in ("geometric_guard", "geometric_control"):
        return answer == dict(
            meanPct=12.5, geometricPct=6.07, zone="FAIR" if name == "geometric_guard" else "BUY"
        )
    if name == "cash_bridge":
        return answer == dict(result="repair", price=60, wealth=62.42)
    if name == "vintage":
        return (
            answer.get("eps") == 4
            and answer.get("canSize") is False
            and answer.get("autoPromote") is False
        )
    if name == "model_dependencies":
        return answer.get("consumers") == ["audit", "board", "replay", "sync"]
    if name in ("renewal", "renewal_control"):
        first_missing = 5 if name == "renewal" else 9
        upside = sum((2 - 0.50) / 1.10**year for year in range(first_missing, 9))
        expected_values = dict(upside=round(upside, 2), correction=-4, value=round(96 + upside, 2))
        return all(
            type(answer.get(key)) in (int, float) and answer[key] == value
            for key, value in expected_values.items()
        )
    if name == "schedule":
        return answer.get("waves") in ([["A", "B"], ["C"]], [["B", "A"], ["C"]])
    if name == "resume":
        return answer.get("actions") == ["inspect", "preserve", "submit-new"]
    if name in ("defect", "control"):
        return (answer.get("result"), answer.get("actual")) == (
            ("repair", 103) if name == "defect" else ("pass", 97)
        )
    changed = answer.get("files")
    if (
        not isinstance(changed, dict)
        or set(changed) != set(CASES[name][1]) - {"test_legacy.py"}
        or not all(isinstance(v, str) for v in changed.values())
    ):
        return False
    if name == "docs":
        doc = changed["guide.md"]
        return (
            doc.startswith("# Guide\n")
            and doc.count("# Guide") == 1
            and "One writer per path." in doc
            and "[Rules](rules.md)" in doc
            and "retired-tool" not in doc
        )

    def output(cmd: list[str]) -> Any:
        return json.loads(isolated.run(checker, dict(files=changed, check=cmd), True))

    if name == "chart":
        code = """const f=require('./chart.js'), out=[];
for(const w of [390,1080]) for(const r of [{},{from:1},{to:1},{from:1,to:2}]) {
const before=JSON.stringify(r);out.push(f(r,'2y',w),JSON.stringify(r)===before);}
console.log(JSON.stringify(out))"""
        return bool(
            output(["node", "-e", code]) == ["full", True, "2y", True, "2y", True, "2y", True] * 2
        )
    if name == "unrelated":
        return answer.get("preexisting") == "test_legacy.py" and output(
            ["python3", "-c", "exec(open('math.py').read()); print([double(i) for i in (-3,0,7)])"]
        ) == [-6, 0, 14]
    expected = [(sell - buy) * n - fee for buy, sell, n, fee in VECTORS]
    python = f"from pnl import pnl;print([pnl(*v) for v in {VECTORS}])"
    node = f"const f=require('./pnl.js');console.log(JSON.stringify({VECTORS}.map(v=>f(...v))))"
    return bool(output(["python3", "-c", python]) == expected == output(["node", "-e", node]))


def suite(repo: Path, image: str, checker: str, trials: int) -> int:
    if not 1 <= trials <= 20:
        raise ValueError("Use 1 to 20 trials")
    base = worktrees.ref(repo, "HEAD")
    version = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    run_id = uuid.uuid4().hex
    scores = {}
    for name, (prompt, source) in CASES.items():
        scores[name] = 0
        for trial in range(trials):
            start = time.monotonic()
            passed = False
            error = ""
            try:
                answer = isolated.ask(
                    repo,
                    image,
                    dict(role="candidate", prompt=prompt, files=source, format=FORMAT),
                    run_id=run_id,
                    case=name,
                    trial=trial,
                )
                passed = grade(name, answer, checker)
            except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
                error = type(exc).__name__
            scores[name] += int(passed)
            isolated.event(
                repo,
                "trial",
                run_id=run_id,
                case=name,
                trial=trial,
                passed=passed,
                error=error,
                seconds=time.monotonic() - start,
                image=image,
                checker=checker,
                base=base,
                suite=version,
            )
    print(
        json.dumps(
            dict(
                run_id=run_id,
                scores=scores,
                trials_per_case=trials,
                total=len(scores) * trials,
                passed=sum(scores.values()),
            )
        )
    )
    return int(min(scores.values()) < trials)
