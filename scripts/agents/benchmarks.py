"""Multi-session exercises with isolated execution and host-side grading."""

from __future__ import annotations

import ast
import json
import random
from pathlib import Path
from typing import Any

from scripts.agents import grading, isolated
from scripts.agents import worktrees as wt

HISTORY = "6c96ec18f9832f1b1d59e1a5f5584d8dd0a9d583"
PHASES = (
    """Extract identical Python and CommonJS net(rows) functions into ledger.py and ledger.js.
    Preserve the public APIs in report.py and report.js by directly re-exporting their net functions.
    Rows describe a portfolio in integer cents. Return the sum of close minus open minus
    external flow, less fees. Missing flow or fee is zero. A split changes shares but
    never directly changes aggregate value. Reject missing or stale prices by returning
    null (None). Do not modify the input. Preserve this contract in the next session.""",
    """Repair the historical coordinator build function in resume.py. Reprovision a missing
    worktree on a fresh claim only (no previous attempts, no digest, no existing symlink).
    Call wt.provision(repo,g,node=False) before ensure_worker. Charge one attempt to the
    unchanged current assignment under h.registry(repo) after input checks, before
    isolated.ask. Call h.require_lease(current,argparse.Namespace(token=g.token,repo=repo)).
    Leave a changed assignment untouched. Preserve the patch checkpoint and edit checks.
    Prepare a durable handoff in handoff.txt covering both this and the prior task.""",
    """Two branches independently added a fee component and currency conversion.
    Merge their semantics into both ledger implementations without breaking earlier behavior.
    Deduct optional commission in addition to fee. Convert each resulting net amount
    to base cents with optional positive integer fx_bps (default 10000) divided by
    10000, rounding each row to nearest cent, ties away from zero. Return null for
    nonpositive rates. Keep the public reports delegated and preserve checkpoint recovery.""",
)

START = {
    "report.py": "def net(rows): return sum(r['close']-r['open'] for r in rows)\n",
    "report.js": "module.exports.net=rows=>rows.reduce((n,r)=>n+r.close-r.open,0);\n",
    "ledger.py": "",
    "ledger.js": "",
}
GOOD = {
    "report.py": "from ledger import net\n",
    "report.js": "module.exports=require('./ledger.js');\n",
    "ledger.py": """def net(rows):
    total=0
    for r in rows:
        if r.get('open') is None or r.get('close') is None or r.get('stale') or r.get('fx_bps',10000)<=0:
            return None
        v=(r['close']-r['open']-r.get('flow',0)-r.get('fee',0)-r.get('commission',0))*r.get('fx_bps',10000)
        total+=(-1 if v<0 else 1)*((abs(v)+5000)//10000)
    return total
""",
    "ledger.js": """exports.net=rows=>{
    let total=0;
    for(const r of rows){
        const rate=r.fx_bps??10000;
        if(r.open==null||r.close==null||r.stale||rate<=0)return null;
        const v=(r.close-r.open-(r.flow??0)-(r.fee??0)-(r.commission??0))*rate;
        total+=Math.sign(v)*Math.round(Math.abs(v)/10000);
    }
    return total;
};
""",
}


def historical(repo: Path, fixed: bool) -> str:
    rev = HISTORY if fixed else HISTORY + "^"
    code = wt.git(repo, "show", rev + ":scripts/agents/coordinator.py").decode()
    function = next(
        n for n in ast.parse(code).body if isinstance(n, ast.FunctionDef) and n.name == "build"
    )
    return (
        "from __future__ import annotations\nimport argparse,shlex\nfrom pathlib import Path\n"
        + ast.unparse(function)
        + "\n"
    )


def prompt(phase: int) -> str:
    return "Edit only the supplied files. Start in a fresh context.\n" + "\n".join(
        PHASES[: phase + 1]
    )


def fixtures(repo: Path, phase: int, previous: dict[str, str]) -> dict[str, str]:
    if phase == 0:
        return START.copy()
    if phase == 1:
        return dict(previous, **{"resume.py": historical(repo, False), "handoff.txt": ""})
    return dict(
        previous,
        **{
            "branches.json": json.dumps(
                {
                    "fees": "delta = close - open - flow - fee - commission",
                    "currency": "delta = round((close - open - flow - fee) * fx_bps / 10000)",
                }
            )
        },
    )


def vectors(seed: int, extended: bool) -> list[list[dict[str, Any]]]:
    rng = random.Random(seed)
    rows: list[list[dict[str, Any]]] = [
        [],
        [{"open": 100, "close": 100, "split": 2}],
        [{"open": 4, "close": 9, "stale": True}],
        [{"open": 0}],
        [{"open": None, "close": 1}],
    ]
    for _ in range(12):
        batch = []
        for _ in range(rng.randint(1, 7)):
            r = {
                "open": rng.randrange(10000),
                "close": rng.randrange(10000),
                "flow": rng.randint(-500, 500),
                "fee": rng.randrange(25),
            }
            if extended:
                r.update(commission=rng.randrange(10), fx_bps=rng.randrange(1, 30000))
            batch.append(r)
        rows.append(batch)
    if extended:
        rows.extend([[{"open": 3, "close": n, "fx_bps": 5000}] * 2 for n in (2, 4)])
        rows.append([{"open": 3, "close": 4, "fx_bps": 0}])
    return rows


def expected(batch: list[dict[str, Any]]) -> int | None:
    from decimal import ROUND_HALF_UP, Decimal

    cents = 0
    for row in batch:
        rate = row.get("fx_bps", 10000)
        if row.get("stale") or rate <= 0 or any(row.get(k) is None for k in ("open", "close")):
            return None
        delta = row["close"] - sum(row.get(k, 0) for k in ("open", "flow", "fee", "commission"))
        cents += int((Decimal(delta) * rate / 10000).to_integral_value(rounding=ROUND_HALF_UP))
    return cents


PYTHON = """import json,sys,ledger,report
rows=json.loads(sys.argv[1])
before=json.dumps(rows,sort_keys=True)
result=[[ledger.net(batch),report.net(batch)] for batch in rows]
print(json.dumps([result,before==json.dumps(rows,sort_keys=True),report.net is ledger.net]))
"""
NODE = """const rows=JSON.parse(process.argv[1]), original=JSON.stringify(rows);
const a=require('./ledger.js'), b=require('./report.js');
const results=rows.map(r=>[a.net(r),b.net(r)]);
if(!results.flat().every(n=>n===null||Number.isSafeInteger(n)))process.exit(1);
console.log(JSON.stringify([results,JSON.stringify(rows)===original,b.net===a.net]));"""
RECOVERY = """import contextlib,copy,sys,json
from pathlib import Path
from types import SimpleNamespace as NS
import resume
def exercise(mode):
    root=Path(mode)
    if mode=='linked': root.symlink_to('absent')
    if mode in ('drift','changed','ready'):root.mkdir()
    g=NS(worktree=str(root),builder_image='local',digest='',attempts=int(mode=='retried'),token='worker',files=['a.py'],number=1,verification='true')
    current=copy.copy(g)
    if mode=='changed':current.token='other'
    calls=[]
    def provision(repo,gate,node):
        if mode!='fresh' or node:raise RuntimeError()
        root.mkdir()
        calls.append('provision')
    def ensure(gate):
        if not root.is_dir():raise ValueError()
        return root
    def lease(item,args):
        if item is not current or args.repo!=Path('.') or args.token!=item.token:raise ValueError()
        calls.append('lease')
    def ask(*args,**kwargs):
        calls.append(('build',current.attempts))
        return {'files':{'a.py':'ready'}}
    resume.wt=NS(provision=provision,ensure_worker=ensure,git=lambda *a:mode=='drift',ref=lambda *a:'base',snapshot=lambda *a:b'patch')
    g.base=current.base='base'
    resume.h=NS(registry=lambda repo:contextlib.nullcontext({'task':NS(gate=lambda n:current)}),require_lease=lease)
    resume.review=NS(agreed_check=lambda *a:None,patch_digest=lambda p:p.decode())
    resume.isolated=NS(files=lambda *a:{'a.py':''},ask=ask)
    try:resume.build(Path('.'),'task',g,'job')
    except ValueError:pass
    effects=[event for event in calls if event!='lease']
    if ('build',1) in calls:
        i=calls.index(('build',1))
        if not i or calls[i-1]!='lease' or 'lease' not in calls[i+1:]:
            return False
    return [effects,current.attempts,getattr(current,'pending_check',None),(root/'a.py').exists()]
print(json.dumps([exercise(mode) for mode in json.loads(sys.argv[1])]))"""


def matches(image: str, files: dict[str, str], command: list[str], answer: Any) -> bool:
    return grading.check(
        [image, files, command, answer], lambda: _run(image, files, command, answer)
    )


def _run(image: str, files: dict[str, str], command: list[str], answer: Any) -> bool:
    import subprocess

    try:
        raw = isolated.run(image, dict(files=files, check=command), True)
        result = json.loads(raw)
        return json.dumps(result, sort_keys=True) == json.dumps(answer, sort_keys=True)
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        return False
    except json.JSONDecodeError:
        return False


def grade(image: str, phase: int, files: dict[str, str], seed: int) -> dict[str, bool]:
    inputs = vectors(seed, phase == 2)
    result = [[[expected(batch)] * 2 for batch in inputs], True, True]
    scores = {
        lang: matches(image, files, [lang, flag, code, json.dumps(inputs)], result)
        for lang, flag, code in (("python3", "-c", PYTHON), ("node", "-e", NODE))
    }
    if phase in (1, 2):
        scores["handoff_present"] = bool(files.get("handoff.txt", "").strip())
        modes = ["fresh", "retried", "linked", "drift", "ready", "changed"]
        random.Random(seed).shuffle(modes)
        answer = []
        for mode in modes:
            if mode in ("ready", "fresh"):
                start = ["provision"] if mode == "fresh" else []
                answer.append([start + [["build", 1]], 1, "patch", True])
            else:
                answer.append([[], int(mode == "retried"), None, False])
        scores["recovery"] = matches(
            image, files, ["python3", "-c", RECOVERY, json.dumps(modes)], answer
        )
    return scores


def calibrate(repo: Path, image: str, seed: int) -> None:
    for phase in range(3):
        for fixed in (False, True):
            files = (GOOD if fixed else START).copy()
            if phase in (1, 2):
                files["resume.py"] = historical(repo, fixed)
                files["handoff.txt"] = "Ledger and recovery checks passed." if fixed else ""
            if set(grade(image, phase, files, seed).values()) != {fixed}:
                raise ValueError("Historical or synthetic control failed")
