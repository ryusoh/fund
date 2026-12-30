"""Rebuild a private SQLite index from first-parent Git changes and frozen research."""

from __future__ import annotations

import argparse
import fcntl
import json
import sqlite3
import subprocess
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from scripts.analysis import parameter_archive, parameter_scores
from scripts.analysis.parameter_schema import VERSION, compare, digest, evidence_id, snapshot, units
from scripts.analysis.valuation_consensus import Row
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = """
CREATE TABLE decisions(
  id TEXT PRIMARY KEY, parent TEXT, symbol TEXT, origin TEXT, recorded TEXT, author TEXT,
  reason TEXT, previous_basis TEXT, basis TEXT, revision TEXT, state_id TEXT, model_version TEXT, previous_state TEXT);
CREATE TABLE parameters(
  decision TEXT REFERENCES decisions, scenario TEXT, field TEXT, unit TEXT,
  previous, value, present INTEGER, changed INTEGER, method TEXT, calculated REAL,
  fiscal_end TEXT, status TEXT, PRIMARY KEY(decision,scenario,field));
CREATE TABLE settlements(
  decision TEXT REFERENCES decisions, fiscal_end TEXT, horizon INTEGER, first_review INTEGER,
  scored TEXT, gaps TEXT, PRIMARY KEY(decision,fiscal_end));
CREATE TABLE checkpoints(
  decision TEXT REFERENCES decisions, scenario TEXT, field TEXT, fiscal_end TEXT, horizon INTEGER,
  unit TEXT, independent REAL, reviewed REAL, mechanical REAL, consensus REAL,
  PRIMARY KEY(decision,scenario,field,fiscal_end));
CREATE TABLE evidence(
  id TEXT, symbol TEXT, version TEXT, available TEXT, source TEXT, detail TEXT, scenario TEXT,
  field TEXT, note TEXT, PRIMARY KEY(id,symbol,version));
CREATE TABLE links(
  decision TEXT REFERENCES decisions, scenario TEXT, field TEXT, evidence_id TEXT,
  PRIMARY KEY(decision,scenario,field,evidence_id));
CREATE TABLE scores(
  decision TEXT REFERENCES decisions, fiscal_end TEXT, horizon INTEGER, filed TEXT,
  scored TEXT, accession TEXT, field TEXT, unit TEXT, actual, method TEXT, estimate REAL,
  error REAL, loss REAL, PRIMARY KEY(decision,fiscal_end,field,method));
CREATE TABLE theses(symbol TEXT,revision TEXT,recorded TEXT,body TEXT,PRIMARY KEY(symbol,revision));
CREATE TABLE context(decision TEXT PRIMARY KEY REFERENCES decisions,thesis_revision TEXT,journal TEXT);
CREATE TABLE predictions(symbol TEXT,entity TEXT,revision TEXT,recorded TEXT,item TEXT,verified INTEGER,
 PRIMARY KEY(symbol,entity,revision));
CREATE VIEW event_revisions AS
 WITH versions AS (
   SELECT rowid AS seq,*,json_extract(item,'$.probability') AS p,json_extract(item,'$.claim') AS claim,
     json_extract(item,'$.target_date') AS target,json_extract(item,'$.outcome') AS outcome,
     json_extract(item,'$.outcome_available_date') AS available,
     row_number() OVER(PARTITION BY symbol,entity ORDER BY rowid) AS n,
     min(CASE WHEN verified THEN rowid END) OVER(PARTITION BY symbol,entity) AS first_settlement
   FROM predictions WHERE entity NOT LIKE 'checkpoint:%')
 SELECT f.symbol,f.entity,f.claim,f.recorded AS first_recorded,f.p AS original,u.recorded AS revised_at,u.p AS revised,
   r.recorded AS settled,r.outcome,r.available,r.revision,
   (f.p-r.outcome)*(f.p-r.outcome)-(u.p-r.outcome)*(u.p-r.outcome) AS improvement
 FROM versions f JOIN versions r USING(symbol,entity) JOIN versions u USING(symbol,entity)
 WHERE f.n=1 AND r.seq=r.first_settlement AND u.n=r.n-1 AND f.p<>u.p
 AND NOT EXISTS(SELECT 1 FROM versions v WHERE v.symbol=f.symbol AND v.entity=f.entity AND v.seq<r.seq
   AND (v.claim IS NOT f.claim OR v.target IS NOT f.target OR v.outcome IS NOT NULL
   OR json_type(v.item,'$.resolved') IS NOT 'false'
   OR json_type(v.item,'$.probability') NOT IN ('integer','real') OR v.p IS NULL OR v.p NOT BETWEEN 0 AND 1
   OR substr(v.recorded,1,10)>=r.available OR substr(v.recorded,1,10)>=f.target));
CREATE VIEW revision_scores AS
 SELECT d.symbol,d.recorded,d.author,d.basis,r.decision,r.fiscal_end,r.horizon,r.field,r.unit,
    r.actual,r.filed,r.accession,r.scored,t.first_review,b.estimate AS original,r.estimate AS revised,
    m.estimate AS mechanical,c.estimate AS consensus,b.loss AS original_loss,r.loss AS revised_loss,
    m.loss AS mechanical_loss,c.loss AS consensus_loss,b.loss-r.loss AS revision_gain,
    m.loss-r.loss AS over_mechanical,c.loss-r.loss AS over_consensus
 FROM scores r JOIN decisions d ON d.id=r.decision
 JOIN settlements t ON t.decision=r.decision AND t.fiscal_end=r.fiscal_end
 JOIN scores b ON b.decision=r.decision AND b.fiscal_end=r.fiscal_end AND b.field=r.field AND b.method='blind'
 LEFT JOIN scores m ON m.decision=r.decision AND m.fiscal_end=r.fiscal_end AND m.field=r.field AND m.method='mechanical'
 LEFT JOIN scores c ON c.decision=r.decision AND c.fiscal_end=r.fiscal_end AND c.field=r.field AND c.method='consensus'
 WHERE r.method='reviewed';
CREATE VIEW matched_eps AS
 SELECT * FROM revision_scores WHERE field IN ('eps','liveEps') AND horizon IN (1,2)
 AND first_review AND consensus IS NOT NULL AND mechanical IS NOT NULL;
CREATE VIEW reforecasts AS
 WITH vintages AS (
 SELECT *,lag(revised) OVER w AS prior_estimate,lag(recorded) OVER w AS prior_date,
 lag(accession) OVER w AS prior_accession,lag(actual) OVER w AS prior_actual,lag(basis) OVER w AS prior_basis
 FROM revision_scores WHERE field NOT LIKE 'epsImpact.%' AND field NOT LIKE 'growth.%'
 WINDOW w AS (PARTITION BY symbol,fiscal_end,horizon,field ORDER BY recorded))
 SELECT *,abs(prior_estimate-actual)-revised_loss AS update_gain FROM vintages
 WHERE prior_estimate<>revised AND prior_date<recorded AND recorded<fiscal_end
 AND prior_accession=accession AND prior_actual=actual AND prior_basis=basis;

CREATE INDEX parameter_lookup ON parameters(field,scenario);
CREATE INDEX ticker_lookup ON decisions(symbol,recorded);
CREATE VIEW history AS
 SELECT d.*,p.scenario,p.field,p.unit,p.previous,p.value,p.present,p.changed,
        p.method,p.calculated,p.fiscal_end,p.status,
        (SELECT group_concat(l.evidence_id) FROM links l WHERE l.decision=d.id
         AND l.scenario=p.scenario AND l.field=p.field) AS evidence_ids
 FROM decisions d JOIN parameters p ON d.id=p.decision;
CREATE VIEW support AS
 SELECT l.decision,l.scenario,l.field,l.evidence_id,e.available,e.source,e.detail,e.note
 FROM links l JOIN evidence e ON e.id=l.evidence_id AND e.version=l.decision;
CREATE VIEW current_fields AS
 SELECT * FROM history WHERE origin='git' AND id IN
 (SELECT id FROM decisions WHERE rowid IN
  (SELECT max(rowid) FROM decisions WHERE origin='git' GROUP BY symbol));
CREATE VIEW due AS
 SELECT d.symbol,d.recorded,t.* FROM decisions d JOIN settlements t ON t.decision=d.id
 WHERE t.scored IS NULL;
CREATE VIEW unsupported_changes AS
 SELECT * FROM history WHERE changed AND evidence_ids IS NULL AND present;
CREATE VIEW paired AS
 SELECT d.symbol,d.recorded,d.author,s.*,t.first_review,r.estimate AS reviewed,
        r.error AS reviewed_error,r.loss AS reviewed_loss,
        s.loss-r.loss AS improvement
 FROM scores s JOIN decisions d ON s.decision=d.id JOIN scores r ON
 r.decision=s.decision AND r.fiscal_end=s.fiscal_end AND r.field=s.field
 JOIN settlements t ON t.decision=s.decision AND t.fiscal_end=s.fiscal_end
 WHERE r.method='reviewed' AND s.method<>'reviewed';
"""


def _git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True, timeout=60)


def _field(name: str) -> str:
    if name in ("epsCagr", "nearTermCagr", "nearTermYears", "firstYearEps"):
        return "growth." + name
    if name in ("exitPe", "exitCashPerShare"):
        return "valuation." + name
    return name


def _note(db: sqlite3.Connection, symbol: str, note: Row, version: str) -> str:
    key = evidence_id(note)
    db.execute(
        "INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?,?,?,?)",
        (
            key,
            symbol,
            version,
            max(note.get("date") or "", note.get("valid_from") or ""),
            note.get("source_url", note.get("source")),
            note.get("claim", note.get("reason")),
            note.get("scenarioId"),
            _field(note.get("parameter") or ""),
            json.dumps(note, sort_keys=True),
        ),
    )
    return key


def _decision(
    db: sqlite3.Connection,
    *,
    key: str,
    parent: str | None,
    before: Row,
    after: Row,
    origin: str,
    recorded: str,
    author: str,
    reason: str,
    revision: str | None = None,
) -> None:
    symbol = after["symbol"]
    db.execute(
        "INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            key,
            parent,
            symbol,
            origin,
            recorded,
            author,
            reason,
            before.get("basis"),
            after.get("basis"),
            revision,
            digest(after),
            after.get("modelVersion"),
            digest(before) if before else None,
        ),
    )
    for r in compare(before, after):
        db.execute(
            "INSERT INTO parameters VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                key,
                r["scenario"],
                r["field"],
                r["unit"],
                r["previous"],
                r["value"],
                r["present"],
                r["changed"],
                origin,
                None,
                None,
                r["status"],
            ),
        )


def _tracked(db: sqlite3.Connection, root: Path, revision: str) -> None:
    if _git(root, "rev-parse", "--is-shallow-repository").strip() == "true":
        raise ValueError("full Git history required for parameter replay")
    log = _git(
        root,
        "log",
        "--reverse",
        "--first-parent",
        "--no-renames",
        "--raw",
        "--no-abbrev",
        "--format=%H%x09%cI%x09%an%x09%s",
        revision,
        "--",
        *parameter_archive.PATHS,
    )
    previous: dict[str, tuple[str, Row]] = {}
    documents: dict[str, str | None] = {}
    calls: dict[tuple[str, str], Row] = {}
    for entry in parameter_archive.inputs(root, log):
        sha, symbol, body = entry["revision"], entry["symbol"], entry["body"]
        recorded = entry["recorded"]
        if entry["kind"] == "thesis":
            db.execute("INSERT INTO theses VALUES(?,?,?,?)", (symbol, sha, recorded, body))
            documents[symbol] = sha if body is not None else None
            continue
        if entry["kind"] == "notes":
            for line in body.splitlines():
                if line.strip():
                    _note(db, symbol, strict_json.loads(line), sha)
            db.execute(
                "UPDATE evidence SET available=max(available,?) WHERE symbol=? AND version=?",
                (recorded, symbol, sha),
            )
            continue
        parent, before = previous.get(symbol, (None, {}))
        cfg = parameter_archive.config(body, symbol) if body is not None else {}
        after = snapshot(cfg) if cfg else dict(symbol=symbol, fields={})
        parameter_archive.calls(db, entry, cfg, calls)
        if before == after:
            continue
        key = sha + ":" + symbol
        _decision(
            db,
            key=key,
            parent=parent,
            before=before,
            after=after,
            origin="git",
            recorded=recorded,
            author=entry["author"],
            reason=entry["reason"],
            revision=sha,
        )
        db.execute(
            "INSERT INTO context VALUES(?,?,?)",
            (key, documents.get(symbol), json.dumps(cfg.get("decision_journal", []))),
        )
        previous[symbol] = (key, after)


def _link(db: sqlite3.Connection, key: str, scenario: str, field: str, note_id: str) -> None:
    db.execute("INSERT OR IGNORE INTO links VALUES(?,?,?,?)", (key, scenario, field, note_id))


def _writes(db: sqlite3.Connection, folder: Path) -> None:
    for path in sorted(folder.glob("*/*.decision.json")):
        r = strict_json.loads(path.read_text())
        key = digest(r)
        symbol = r["after"]["symbol"]
        if path.name != key + ".decision.json" or symbol != path.parent.name:
            raise ValueError("modified parameter receipt")
        _decision(
            db,
            key=key,
            parent=digest(r["before"]),
            before=r["before"],
            after=r["after"],
            origin=r["method"],
            recorded=r["at"],
            author=r["actor"],
            reason=json.dumps(r["reasons"], sort_keys=True),
        )
        for note in r["evidence"]:
            note_id = _note(db, symbol, note, key)
            used = (
                r["method"] == "parameter_posteriors"
                or note_id in r["reasons"]["posteriorEvidence"]
            )
            if used and note.get("parameter") and note.get("scenarioId"):
                field = _field(note["parameter"])
                _link(db, key, note["scenarioId"], field, note_id)
                if r["method"] == "parameter_posteriors":
                    _link(db, key, note["scenarioId"], field + "Sigma", note_id)
            signals = r["reasons"].get("probabilities", {}).get("signals", {})
            if (
                note_id in signals.get("evidenceIds", [])
                and r["reasons"]["probabilities"]["changed"]
            ):
                for name in ("bear", "base", "bull"):
                    _link(db, key, name, "prob", note_id)


def _reviewed(db: sqlite3.Connection, key: str, blind: Row, current: Row, notes: Row) -> None:
    symbol = current["symbol"]
    base_rates = _note(db, symbol, current["settings"]["baseRates"], key)
    plan = current["underwriting"]["plan"]
    for tag, note in plan["evidence"].items():
        _link(db, key, "shared", "plan." + tag, _note(db, symbol, note, key))
    for label, note in notes.items():
        if isinstance(note, dict):
            _link(db, key, "shared", label, _note(db, symbol, note, key))
    for name, case in current["scenarioResearch"]["cases"].items():
        _checkpoints(db, key, name, blind, current)
        for family in ("growth", "exit", "probability"):
            label = f"case.{name}.{family}"
            choice = current["requiresEvidence"][label]
            note_id = _note(db, symbol, notes[label], key)
            for param, value in choice["proposed"].items():
                field = _field(param)
                end = case["exitEnd"]
                if param.startswith("eps."):
                    end = param[4:]
                elif param == "nearTermCagr":
                    end = case["checkpoints"][int(choice["stageYears"]) - 1]["fiscalEnd"]
                elif param == "firstYearEps":
                    end = case["checkpoints"][0]["fiscalEnd"]
                method = "judgment" if param in choice["adjustments"] else "calculated"
                prev = blind["requiresEvidence"][label]["proposed"].get(param)
                db.execute(
                    """INSERT INTO parameters VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                  ON CONFLICT(decision,scenario,field) DO UPDATE SET method=excluded.method,
                  calculated=excluded.calculated,fiscal_end=excluded.fiscal_end""",
                    (
                        key,
                        name,
                        field,
                        "USD/share" if param.startswith("eps.") else units(field),
                        prev,
                        value,
                        1,
                        prev != value,
                        method,
                        choice["calculated"][param],
                        end,
                        "present",
                    ),
                )
                _link(db, key, name, field, note_id)
                if param == "prob":
                    _link(db, key, name, field, base_rates)


def _checkpoints(db: sqlite3.Connection, key: str, name: str, blind: Row, current: Row) -> None:
    prior = blind["scenarioResearch"]["cases"][name]["checkpoints"]
    points = current["scenarioResearch"]["cases"][name]["checkpoints"]
    fields = {
        "netMargin": "fraction",
        "operatingMargin": "fraction",
        "eps": "USD/share",
        "revenue": "USD",
        "shares": "shares",
    }
    for t, (old, point) in enumerate(zip(prior, points, strict=True), 1):
        if old["fiscalEnd"] != point["fiscalEnd"]:
            raise ValueError("unmatched fiscal year")
        control = parameter_scores._mechanical(blind, t)
        quote = blind["epsBenchmarks"][t - 1] if t <= 2 else {}
        for field, unit in fields.items():
            source = {"eps": "reportedEps", "shares": "dilutedShares"}.get(field, field)
            consensus = quote.get("benchmark") if field == "eps" and "gap" not in quote else None
            db.execute(
                "INSERT INTO checkpoints VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    key,
                    name,
                    field,
                    point["fiscalEnd"],
                    t,
                    unit,
                    old[source],
                    point[source],
                    control[field],
                    consensus,
                ),
            )


def _archived(db: sqlite3.Connection, archive: Path) -> None:
    seen = set()
    for run, blind, review in parameter_scores.reviews(archive):
        current = review["reviewed"]
        key = review["parameterRun"]["id"]
        before = snapshot(blind["underwriting"]["frozenConfig"])
        after = snapshot(current["underwriting"]["frozenConfig"])
        after["basis"] = before["basis"] = current["scenarioControls"]["epsBasis"]
        _decision(
            db,
            key=key,
            parent=digest(before),
            before=before,
            after=after,
            origin="review",
            recorded=current["observed"],
            author=current["underwriting"]["plan"]["author"],
            reason=review["evidence"].get("revision", {}).get("reason", "Independent review"),
        )
        _reviewed(db, key, blind, current, review["evidence"])
        for t, end in enumerate(parameter_scores.ends(current), 1):
            path = run / f"parameters-{end}.json"
            identity = dict(
                decision=key,
                symbol=current["symbol"],
                observed=current["observed"],
                end=end,
                horizon=t,
            )
            result = parameter_scores.read_score(path, identity) if path.exists() else {}
            first = (current["symbol"], t, end)
            db.execute(
                "INSERT INTO settlements VALUES(?,?,?,?,?,?)",
                (
                    key,
                    end,
                    t,
                    first not in seen,
                    result.get("scored"),
                    json.dumps(result.get("gaps", [])),
                ),
            )
            seen.add(first)
            for row in result.get("rows", []):
                for name, error in row["errors"].items():
                    db.execute(
                        "INSERT INTO scores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            key,
                            result["end"],
                            result["horizon"],
                            result["filed"],
                            result["scored"],
                            result["accession"],
                            row["field"],
                            row["unit"],
                            row["actual"],
                            name,
                            row["estimates"].get(name),
                            None if row["field"] == "probability" else error,
                            abs(error),
                        ),
                    )


def database(root: Path) -> Path:
    return root / ".agents/state/parameter_history/history.sqlite"


def scorecard(db: sqlite3.Connection) -> Row:
    """Compare only the same observations, with changed estimates shown separately."""
    rows = db.execute("""
        WITH cohorts AS (
            SELECT *, 'all' AS cohort FROM matched_eps
            UNION ALL SELECT *, 'changed' FROM matched_eps WHERE original<>revised
        )
        SELECT field,horizon,cohort,count(*) AS pairs,count(DISTINCT symbol) AS issuers,
          avg(original_loss) AS blind_mae,avg(revised_loss) AS reviewed_mae,
          avg(consensus_loss) AS consensus_mae,avg(mechanical_loss) AS mechanical_mae,
          avg(revision_gain) AS revision_gain,avg(over_consensus) AS over_consensus,
          avg(over_mechanical) AS over_mechanical,avg(revised-actual) AS bias,
          sum(over_consensus>0 AND over_mechanical>0) AS beat_both
        FROM cohorts GROUP BY field,horizon,cohort ORDER BY field,horizon,cohort""")
    return dict(
        matchedEps=[dict(r) for r in rows],
        missingControls=db.execute(
            "SELECT count(*) FROM revision_scores WHERE first_review AND field='eps' AND horizon<=2 AND (consensus IS NULL OR mechanical IS NULL)"
        ).fetchone()[0],
        updates=db.execute("SELECT count(*) FROM reforecasts").fetchone()[0],
        events=db.execute("SELECT count(*) FROM event_revisions").fetchone()[0],
    )


def rebuild(root: Path, revision: str = "HEAD") -> Row:
    """Replace the disposable index only after a complete, validated read of the sources."""
    dest = database(root)
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (dest.parent / "index.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sha = _git(root, "rev-parse", "--verify", revision + "^{commit}").strip()
        with NamedTemporaryFile(dir=dest.parent, delete=False) as temp:
            tmp = Path(temp.name)
        try:
            with closing(sqlite3.connect(tmp)) as db, db:
                db.executescript(SCHEMA)
                db.execute("PRAGMA foreign_keys=ON")
                _tracked(db, root, sha)
                _writes(db, dest.parent)
                _archived(db, root / ".agents/state/valuation_anchors")
                db.row_factory = sqlite3.Row
                counts = dict(db.execute("""SELECT
                    (SELECT count(*) FROM decisions) decisions,
                    (SELECT count(*) FROM parameters) parameters,
                    (SELECT count(*) FROM evidence) evidence,
                    (SELECT count(DISTINCT id) FROM evidence) unique_notes,
                    (SELECT count(*) FROM links) links,
                    (SELECT count(*) FROM scores) scores,
                    (SELECT count(*) FROM checkpoints) checkpoints,
                    (SELECT count(*) FROM due) due""").fetchone())
                counts["judgment"] = scorecard(db)
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return dict(version=VERSION, revision=sha, **counts)


def query(
    root: Path,
    symbol: str,
    scenario: str | None = None,
    field: str | None = None,
    *,
    revisions: bool = False,
    scores: bool = False,
    through: date | None = None,
    annual: bool = False,
    due: bool = False,
) -> list[Row]:
    """Read a symbol timeline or its paired losses on or before a UTC date."""
    end = str(through or date.max)
    args: tuple[str | None, ...]
    if annual:
        sql = """SELECT d.symbol,d.recorded,d.author,d.reason,c.*,
               (SELECT detail FROM support WHERE decision=d.id AND scenario='shared'
               AND field='case.'||c.scenario||'.growth') AS growth_reason,
               (SELECT detail FROM support WHERE decision=d.id AND scenario='shared'
               AND field='plan.accounting') AS accounting_reason,
               s.actual,s.filed,m.loss-s.loss AS improvement_vs_mechanical
               FROM decisions d JOIN checkpoints c ON d.id=c.decision
               LEFT JOIN scores s ON s.decision=d.id AND c.scenario='base' AND s.field=c.field
               AND s.fiscal_end=c.fiscal_end AND s.method='reviewed' AND s.scored<=?
               LEFT JOIN scores m ON m.decision=s.decision AND m.field=s.field
               AND m.fiscal_end=s.fiscal_end AND m.method='mechanical'
               WHERE d.symbol=? AND d.recorded<=? AND (? IS NULL OR c.field=?) AND (? IS NULL OR c.scenario=?)
               ORDER BY d.recorded,c.scenario,c.fiscal_end,c.field"""
        args = (end, symbol.upper(), end, field, field, scenario, scenario)
    elif due:
        sql = """SELECT d.symbol,d.recorded,t.decision,t.fiscal_end,t.horizon,t.first_review
               FROM settlements t JOIN decisions d ON d.id=t.decision
               WHERE symbol=? AND recorded<=? AND (t.scored IS NULL OR t.scored>?) ORDER BY recorded,horizon"""
        args = (symbol.upper(), end, end)
    elif revisions:
        if scenario and scenario != "base":
            raise ValueError("only base revisions have matching annual outcomes")
        sql = """SELECT * FROM revision_scores WHERE symbol=? AND scored<=? AND (? IS NULL OR field=?)
               ORDER BY fiscal_end,horizon,recorded,field"""
        args = (symbol.upper(), end, field, field)
    elif scores:
        if scenario and scenario != "base":
            raise ValueError("only base forecasts and overall probabilities are scored")
        sql = """SELECT * FROM paired WHERE symbol=? AND scored<=? AND (? IS NULL OR field=?)
               ORDER BY fiscal_end,horizon,field,method"""
        args = (symbol.upper(), end, field, field)
    else:
        sql = """SELECT h.*,cx.thesis_revision,
               (SELECT group_concat(DISTINCT s.detail) FROM support s
                WHERE s.decision=h.id AND s.scenario=h.scenario AND s.field=h.field) AS rationale
               FROM history h LEFT JOIN context cx ON cx.decision=h.id WHERE symbol=? AND substr(recorded,1,10)<=?
               AND (changed OR method IN ('judgment','calculated'))
               AND (? IS NULL OR field=?) AND (? IS NULL OR scenario=?)
               ORDER BY recorded,(SELECT rowid FROM decisions WHERE id=h.id),scenario,field"""
        args = (symbol.upper(), end, field, field, scenario, scenario)
    with closing(sqlite3.connect(database(root).as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, args)]


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--symbol")
    cli.add_argument("--case", choices=("base", "bull", "bear", "shared"))
    cli.add_argument("--field")
    cli.add_argument("--through", type=date.fromisoformat)
    mode = cli.add_mutually_exclusive_group()
    for name in ("--scores", "--annual", "--due", "--revisions"):
        mode.add_argument(name, action="store_true")
    args = cli.parse_args()
    result = rebuild(ROOT)
    if args.through:
        # The aggregate describes the full daily run, not a historical cutoff.
        result.pop("judgment", None)
    if args.symbol:
        result["rows"] = query(
            ROOT,
            args.symbol,
            args.case,
            args.field,
            revisions=args.revisions,
            scores=args.scores,
            through=args.through,
            annual=args.annual,
            due=args.due,
        )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
