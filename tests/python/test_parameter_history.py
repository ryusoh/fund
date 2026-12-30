"""Synthetic versioned assumptions, traceable decisions and recovery checks."""

import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import date

import pytest

from scripts.analysis import parameter_history as history
from scripts.analysis import parameter_posteriors as posterior
from scripts.analysis import parameter_proposals as proposals
from scripts.analysis import parameter_schema as schema
from scripts.analysis import parameter_store as store
from scripts.analysis import valuation_snapshot
from tests.python.test_parameter_posteriors import _config, _evidence
from tests.python.test_parameter_proposals import _make_ticker_config

NOW = "2026-12-22"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n")
    return path


def prepare(tmp_path, rows=None):
    cfg = write(tmp_path / "valuation/assumptions/X.json", _config())
    ev = tmp_path / "valuation/evidence/X.jsonl"
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text(
        "\n".join(
            map(
                json.dumps,
                rows or [_evidence(), _evidence(claim="unrelated", incorporated_at="2026-12-20")],
            )
        )
        + "\n"
    )
    return cfg, ev, report(cfg, ev)


def report(cfg, ev):
    return posterior.build_report(
        json.loads(cfg.read_text()),
        posterior.parse_evidence(ev.read_text())[0],
        sigma_floors={"epsCagr": 0.01},
        config_sha256=store.fingerprint(cfg),
        evidence_sha256=store.fingerprint(ev),
    )


def apply(cfg, ev, r):
    return posterior.apply_report_to_files(r, cfg, ev, incorporated_at=NOW)


def git(root, *args):
    return subprocess.check_output(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
        cwd=root,
        text=True,
    ).strip()


def snapshot(root, reason):
    git(root, "add", "valuation")
    tree = git(root, "write-tree")
    parents = ["-p", "HEAD"] if git(root, "rev-list", "--all") else []
    sha = git(root, "commit-tree", tree, *parents, "-m", reason)
    git(root, "update-ref", "HEAD", sha)
    return sha


def test_git_and_receipt_rebuild_matches_authored_diff(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init", "-q")
    cfg, ev, r = prepare(tmp_path)
    first = snapshot(tmp_path, "Initial")
    assert apply(cfg, ev, r)["incorporatedLines"] == [1]
    second = snapshot(tmp_path, "Revised growth")
    (tmp_path / "valuation/evidence/Y.jsonl").write_text("\n")
    snapshot(tmp_path, "Only unrelated evidence")
    assert history.rebuild(tmp_path, first)["decisions"] == 2
    counts = history.rebuild(tmp_path)
    assert counts == history.rebuild(tmp_path)
    assert counts["decisions"] == 3 and counts["links"] == 2 and counts["unique_notes"] == 2
    rows = history.query(tmp_path, "x", "base", "growth.epsCagr")
    assert len(rows) == 3 and not history.query(tmp_path, "x", through=date(2000, 1, 1))
    record = next(row for row in rows if row["revision"] == second)
    assert record["parent"] == first + ":X" and record["reason"] == "Revised growth"
    assert record["previous"] == 0.15 and record["value"] == pytest.approx(0.2476)
    accepted = next(r for r in rows if r["origin"] == "parameter_posteriors")
    assert accepted["evidence_ids"] == schema.evidence_id(_evidence())
    assert (
        accepted["state_id"] == record["state_id"]
        and accepted["previous_state"] == record["previous_state"]
    )
    stamped, untouched = map(json.loads, ev.read_text().splitlines())
    assert schema.evidence_id(stamped) == schema.evidence_id(_evidence())
    assert stamped["incorporated_at"] == NOW and untouched["incorporated_at"] == "2026-12-20"
    dbpath = history.database(tmp_path)
    assert dbpath.stat().st_mode & 0o077 == 0
    with closing(sqlite3.connect(dbpath)) as db:
        assert db.execute("SELECT DISTINCT revision FROM current_fields").fetchall() == [(second,)]
        assert db.execute("SELECT count(*) FROM unsupported_changes").fetchone()[0] > 0
    monkeypatch.setattr(history, "ROOT", tmp_path)
    monkeypatch.setattr(
        sys, "argv", ["history", "--symbol", "x", "--field", "growth.epsCagr", "--case", "base"]
    )
    history.main()
    assert json.loads(capsys.readouterr().out)["rows"] == rows
    with pytest.raises(ValueError, match="stale"):
        apply(cfg, ev, r)
    (receipt,) = dbpath.parent.glob("X/*.decision.json")
    write(receipt, dict(json.loads(receipt.read_text()), actor="changed"))
    with pytest.raises(ValueError, match="modified"):
        history.rebuild(tmp_path)
    assert history.query(tmp_path, "X", "base", "growth.epsCagr") == rows


def test_source_reorder_prior_change_and_replayed_results(tmp_path):
    cfg, ev, r = prepare(tmp_path)
    first = cfg.read_bytes()
    ev.write_text("\n".join(ev.read_text().splitlines()[::-1]) + "\n")
    with pytest.raises(ValueError, match="stale"):
        apply(cfg, ev, r)
    assert cfg.read_bytes() == first
    revised = report(cfg, ev)
    write(cfg, _config(0.09))
    with pytest.raises(ValueError, match="stale"):
        apply(cfg, ev, revised)
    cfg.write_bytes(first)
    with pytest.raises(ValueError, match="differs"):
        apply(cfg, ev, dict(revised, results=[]))
    assert apply(cfg, ev, revised)["incorporatedLines"] == [2]
    assert json.loads(ev.read_text().splitlines()[0])["incorporated_at"] == "2026-12-20"


@pytest.mark.parametrize(
    "notes,reason",
    [
        ([_evidence(), _evidence()], "duplicate"),
        ([_evidence(), _evidence(incorporated_at="2026-11-06")], "duplicate"),
        ([_evidence(date="2027-01-01")], "unavailable"),
        ([_evidence(valid_from="2027-01-01")], "unavailable"),
    ],
)
def test_ambiguous_or_future_evidence_cannot_be_applied(tmp_path, notes, reason):
    cfg, ev, r = prepare(tmp_path, notes)
    original = store.pins(cfg, ev)
    with pytest.raises(ValueError, match=reason):
        apply(cfg, ev, r)
    assert original == store.pins(cfg, ev)


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_interrupted_pair_is_restored_without_receipt(tmp_path, monkeypatch, failure):
    cfg, ev, r = prepare(tmp_path)
    original = store.pins(cfg, ev)
    real = store._write

    def fail(path, raw, **kwargs):
        if path == ev:
            raise failure()
        real(path, raw, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(store, "_write", fail)
        with pytest.raises(failure):
            apply(cfg, ev, r)
    if failure is OSError:
        assert original == store.pins(cfg, ev)
    else:
        with pytest.raises(ValueError, match="unfinished"):
            valuation_snapshot.inputs(tmp_path / "data/analysis")
        with (
            pytest.raises(ValueError, match="original evidence"),
            store.locked(cfg, ev.with_name("Y.jsonl")),
        ):
            pass
        half = cfg.read_bytes()
        cfg.write_text("local changes")
        with pytest.raises(ValueError, match="preserving"), store.locked(cfg, ev):
            pass
        assert cfg.read_text() == "local changes"
        cfg.write_bytes(half)
    with store.locked(cfg, ev) as folder:
        assert not (folder / "pending.json").exists()
        assert not list(folder.glob("*.decision.json"))
        assert store.pins(cfg, ev) == original
    assert apply(cfg, ev, r)["applied"]


def test_receipt_before_cleanup_preserves_commit(tmp_path, monkeypatch):
    cfg, ev, r = prepare(tmp_path)
    real = store._write

    def fail(path, raw, **kwargs):
        real(path, raw, **kwargs)
        if path.name.endswith(".decision.json"):
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(store, "_write", fail)
        with pytest.raises(KeyboardInterrupt):
            apply(cfg, ev, r)
    saved = store.pins(cfg, ev)
    with store.locked(cfg, ev) as folder:
        assert len(list(folder.glob("*.decision.json"))) == 1
        assert store.pins(cfg, ev) == saved


def test_projected_parameters_and_ticker_check(tmp_path):
    cfg, ev, r = prepare(tmp_path)
    with pytest.raises(ValueError, match="wrong ticker"):
        store.commit(cfg, ev, r, dict(_config(), symbol="Y"), method="a", reasons={}, notes=[])
    data = dict(_config(), model=dict(preferences=dict(annualPlan={})))
    write(cfg, data)
    with pytest.raises(ValueError, match="operating inputs"):
        store.commit(cfg, ev, store.pins(cfg, ev), data, method="a", reasons={}, notes=[])


def test_proposal_binds_policy_assumptions_and_sources(tmp_path):
    cfg = _make_ticker_config("X", eps_sigma=0.05)
    config = write(tmp_path / "X.json", cfg)
    write(tmp_path / "evidence/X.jsonl", _evidence())
    proposal = proposals.propose_ticker_parameters(
        "X", {"X": cfg}, {"X": 200}, analysis_dir=tmp_path, as_of=date.fromisoformat(NOW)
    )
    policy = write(tmp_path / "risk_policy.json", {})
    with pytest.raises(ValueError, match="stale"):
        proposals.apply_proposal_to_config(proposal, tmp_path)
    policy.unlink()
    with pytest.raises(ValueError, match="assumptions"):
        proposals.apply_proposal_to_config(dict(proposal, inputCases="x"), tmp_path)
    with pytest.raises(ValueError, match="changed proposal"):
        proposals.apply_proposal_to_config(dict(proposal, horizon=dict(proposed=10)), tmp_path)
    assert json.loads(config.read_text()) == cfg
    assert proposals.apply_proposal_to_config(proposal, tmp_path)
    assert json.loads((tmp_path / "evidence/X.jsonl").read_text())["incorporated_at"] == NOW
    fresh = proposals.propose_ticker_parameters(
        "X",
        {"X": json.loads(config.read_text())},
        {"X": 200},
        analysis_dir=tmp_path,
        as_of=date.fromisoformat(NOW),
    )
    assert fresh["bayesianUpdatedCount"] == 0
    past = proposals.propose_ticker_parameters(
        "X",
        {"X": json.loads(config.read_text())},
        {"X": 200},
        analysis_dir=tmp_path,
        as_of=date(2026, 12, 21),
    )
    assert past["posteriorEvidence"] == [schema.evidence_id(_evidence())]
    evidence = tmp_path / "evidence/X.jsonl"
    before = store.pins(config, evidence)
    with pytest.raises(ValueError, match="cannot reapply"):
        proposals.apply_proposal_to_config(past, tmp_path)
    assert store.pins(config, evidence) == before
    (path,) = store._folder(config).glob("*.decision.json")
    record = json.loads(path.read_text())
    assert record["method"] == "parameter_proposals" and record["evidence"] == [_evidence()]
    with pytest.raises(ValueError, match="stale"):
        proposals.apply_proposal_to_config(proposal, tmp_path)


def test_persisting_peer_prior_requires_the_original_case_weights(tmp_path):
    cfg = _make_ticker_config("X")
    peer = _make_ticker_config("Y", probs=(0.3, 0.5, 0.2))
    path = write(tmp_path / "X.json", cfg)
    write(tmp_path / "Y.json", peer)
    proposal = proposals.propose_ticker_parameters(
        "X", {"X": cfg, "Y": peer}, {"X": 200}, analysis_dir=tmp_path, policy={}
    )
    assert proposal["probabilities"]["macroSource"].startswith("peer_median")
    write(tmp_path / "Y.json", _make_ticker_config("Y", probs=(0.2, 0.5, 0.3)))
    with pytest.raises(ValueError, match="stale"):
        proposals.apply_proposal_to_config(proposal, tmp_path)
    assert json.loads(path.read_text()) == cfg


def test_common_fields_explain_missing_zero_and_custom_drivers():
    cfg = _config(None)
    cfg["position"] = dict(shares=999)
    case = cfg["scenarios"][0]
    case["drivers"] = dict(
        netMargin=0, revenueBuild=[dict(id="fleet", valueB=3), dict(id="chip", valueB=2)]
    )
    active = schema.snapshot(cfg)
    case["drivers"]["revenueBuild"].reverse()
    assert schema.snapshot(cfg) == active and "position" not in str(active)
    fields = {row["field"]: row for row in schema.compare({}, active)}
    assert (
        fields["drivers.netMargin"]["value"] == 0
        and fields["drivers.netMargin"]["status"] == "present"
    )
    assert fields["drivers.revenueBuild[fleet].valueB"]["unit"] == "USD billions"
    assert fields["growth.epsCagrSigma"]["status"] == "unknown"
    assert fields["valuation.exitCashPerShare"]["status"] == "optional"
    assert fields["drivers.sharesM"]["status"] == "absent"
    assert schema.units("growth.interimEps[1]") == "USD/share"
    retired = dict(active, retired=["base"])
    assert any(r["status"] == "notApplicable" for r in schema.compare(active, retired))
    assert any(r["status"] == "removed" for r in schema.compare(active, dict(active, fields={})))
    assert any(r["status"] == "projected" for r in schema.compare({}, dict(active, projected=True)))
    with pytest.raises(ValueError, match="duplicate scenario"):
        schema.snapshot(dict(cfg, scenarios=[case, case]))
    case["drivers"]["revenueBuild"][0]["id"] = "fleet"
    with pytest.raises(ValueError, match="duplicate driver"):
        schema.snapshot(cfg)
    case["growth"]["epsCagr"] = "x"
    with pytest.raises(ValueError, match="numeric"):
        schema.snapshot(cfg)


def peer_cards(tmp_path):
    configs = {
        "X": _make_ticker_config("X"),
        "Y": _make_ticker_config("Y", probs=(0.3, 0.5, 0.2)),
        "Z": _make_ticker_config("Z", macro_prefix="health"),
        "Q": _make_ticker_config("Q"),
    }
    configs["Q"]["scenarios"][0]["prob"] = None
    for symbol, cfg in configs.items():
        write(tmp_path / f"{symbol}.json", cfg)
    return {
        sym: proposals.propose_ticker_parameters(
            sym, configs, {sym: 200}, analysis_dir=tmp_path, policy={}
        )
        for sym in ("X", "Y", "Z")
    }


def test_unrelated_probability_edits_do_not_expire_peer_median(tmp_path):
    cards = peer_cards(tmp_path)
    write(
        tmp_path / "Z.json", _make_ticker_config("Z", macro_prefix="health", probs=(0.3, 0.5, 0.2))
    )
    assert proposals.apply_proposal_to_config(cards["X"], tmp_path)
    assert set(cards["X"]["probabilities"]["peerInputs"]) == {"Y"}


def test_newly_eligible_peer_requires_refresh(tmp_path):
    cards = peer_cards(tmp_path)
    write(tmp_path / "Q.json", _make_ticker_config("Q", probs=(0.3, 0.5, 0.2)))
    with pytest.raises(ValueError, match="stale"):
        proposals.apply_proposal_to_config(cards["X"], tmp_path)


def test_stale_card_does_not_abort_independent_reviews(tmp_path):
    cards = peer_cards(tmp_path)
    logs = []
    result = proposals.run_interactive_review(
        [cards["X"], cards["Y"], cards["Z"]],
        analysis_dir=tmp_path,
        input_fn=lambda _prompt: "y",
        output_fn=logs.append,
    )
    assert result == dict(accepted=["X", "Z"], refused=[], remaining=["Y"])
    assert any("Y" in line and "stale" in line for line in logs)
    assert not list(store._folder(tmp_path / "Y.json").glob("*.decision.json"))
