"""Historical replay and verified prediction updates in an isolated Git repository."""

import json
import sqlite3
from contextlib import closing

import pytest

from scripts.analysis import parameter_archive as archive
from scripts.analysis import parameter_history as history
from tests.python.test_parameter_history import git, snapshot, write


def test_prior_formats_removals_and_stale_migration(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q")
    folder = tmp_path / "data/analysis"
    src = tmp_path / "valuation/assumptions/X.json"
    doc = tmp_path / "docs/thesis/X.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("Old thesis")
    src.parent.mkdir(parents=True)
    cfg = dict(
        symbol="X",
        manual=dict(benchmark=0.05, horizon=5),
        scenarios=[dict(name="Base", prob=1, epsCagr=0.1, exitPe=24)],
    )
    legacy = write(folder / "X.json", cfg)
    write(folder / "X.history.json", {})
    write(folder / "events/X.json", {})
    write(folder / "X.evidence.jsonl", dict(date="2001-01-01", claim="earlier source"))
    git(tmp_path, "add", ".")
    first = snapshot(tmp_path, "First assumptions")
    old = archive.config(legacy.read_text(), "X")
    old.pop("manual")
    updated = json.loads(json.dumps(old))
    updated["scenarios"][0]["growth"]["epsCagr"] = 0.2
    write(legacy, updated)
    git(tmp_path, "add", ".")
    second = snapshot(tmp_path, "New assumption")
    write(src, old)
    imported = snapshot(tmp_path, "Stale migration")
    assert history.rebuild(tmp_path)["decisions"] == 3
    monkeypatch.setattr(archive, "STALE_IMPORT", (imported, "X"))
    write(src, updated)
    snapshot(tmp_path, "Restore")
    write(legacy, cfg)
    doc.write_text("Later thesis")
    git(tmp_path, "add", ".")
    snapshot(tmp_path, "Generated change")
    counts = history.rebuild(tmp_path)
    assert counts["decisions"] == 2
    rows = history.query(tmp_path, "X", "base", "growth.epsCagr")
    assert [r["revision"] for r in rows] == [first, second]
    assert all(r["thesis_revision"] == first for r in rows)
    with closing(sqlite3.connect(history.database(tmp_path))) as db:
        assert db.execute("SELECT available FROM evidence").fetchone()[0] == rows[0]["recorded"]
        assert db.execute("SELECT count(*) FROM theses").fetchone()[0] == 2
    src.unlink()
    snapshot(tmp_path, "Removed")
    assert history.rebuild(tmp_path)["decisions"] == 3
    assert history.query(tmp_path, "X", "base", "growth.epsCagr")[-1]["status"] == "removed"
    with pytest.raises(ValueError, match="issuer"):
        archive.config(legacy.read_text(), "Y")
    (tmp_path / ".git/shallow").write_text(first + "\n")
    with pytest.raises(ValueError, match="full Git history"):
        history.rebuild(tmp_path)


@pytest.mark.parametrize(
    "issue",
    ["none", "changed", "late", "missing", "removed", "checkpoint", "invalid", "text", "retired"],
)
def test_binary_score_only_on_comparable_pre_release_revisions(issue):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(history.SCHEMA)
        key = "checkpoint:test" if issue == "checkpoint" else "event"
        first = dict(
            id=key,
            claim="Revenue above 100 million",
            probability={"invalid": 4, "text": "0.4"}.get(issue, 0.4),
            registered_date="2024-01-01",
            target_date="2024-12-31",
            outcome=None,
            resolved=False,
        )
        final = dict(first, probability=0.7)
        if issue == "changed":
            final["claim"] = "Revenue above 200 million"
        result = dict(
            final,
            resolved=True,
            outcome=True,
            outcome_available_date="2025-01-15",
            resolved_date="2025-01-16",
            outcome_observation="Revenue was 210 million",
            outcome_source="https://www.sec.gov/Archives/edgar/data/1596532/000159653225000001/report.htm",
            outcome_source_sha256="b" * 64,
        )
        if issue == "missing":
            result.pop("outcome_source")
        seen = {}
        for i, (stamp, item) in enumerate(
            [
                ("2024-01-01", first),
                ("2024-01-02", None if issue == "removed" else first),
                ("2025-01-15" if issue == "late" else "2024-06-01", final),
                ("2025-01-17", result),
                ("2025-02-01", None if issue == "retired" else result),
            ]
        ):
            archive.calls(
                db,
                dict(symbol="ANET", revision=str(i), recorded=stamp),
                dict(predictions=[item] if item else []),
                seen,
            )
        scores = db.execute("select improvement from event_revisions").fetchall()
        if issue in ("none", "retired"):
            assert scores[0][0] == pytest.approx(0.27)
        else:
            assert scores == []
        with pytest.raises(ValueError, match="duplicate"):
            archive.calls(db, dict(symbol="ANET"), dict(predictions=[first, first]), seen)
