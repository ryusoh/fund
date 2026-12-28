"""A blind role handoff binds the operating model to a pre-price decision."""

import json
import runpy
import sys
from copy import deepcopy

import pytest

from scripts.analysis import blind_exit as b
from scripts.analysis import exit_review as e
from tests.python.test_underwriting import competing_plan, panel_plan, plan


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["blind_exit", *map(str, args)])
    runpy.run_path(b.__file__, run_name="__main__")


@pytest.mark.parametrize(
    "rate_order,terminal_order", [("AB", "BA"), ("BA", "AB"), ("BA", "BA"), ("AB", "AB")]
)
def test_roundtrip(tmp_path, monkeypatch, rate_order, terminal_order):
    root = tmp_path / "private"
    src = tmp_path / "facts"
    src.mkdir()
    (src / "annual.txt").write_text("source")
    p = panel_plan(plan(), prefer_rate_b=True)
    record = p["exitReview"]["blind"]["record"]
    invoke(
        monkeypatch,
        "prepare",
        root,
        src,
        p["symbol"],
        p["asOf"],
        p["baseYear"],
        "worker_1",
        "worker_2",
        "worker_3",
    )
    judge = root / "judge"
    assert (root / "one/task.txt").read_text() == (root / "two/task.txt").read_text()
    assert {f.name for f in judge.iterdir()} == {"sources", "task.txt"}
    with pytest.raises(FileNotFoundError):
        b.reveal(root)
    b.freeze(judge / "tests.json", record["lock"]["tests"])
    invoke(monkeypatch, "lock", root)
    for k, item in zip(("one", "two"), record["estimates"], strict=True):
        b.freeze(root / k / "estimate.json", item)
    order = iter([rate_order, terminal_order])
    monkeypatch.setattr(b.secrets, "choice", lambda _: next(order))
    invoke(monkeypatch, "reveal", root)
    public = b.read(judge / "packet.json")
    assert set(public) == {"tests", "rates", "terminal", "packet", "commitment"}
    assert all(
        word not in json.dumps(public)
        for word in ["worker_", "author", "direct", "marketCap", "equityPe", "price"]
    )
    assert public["rates"]["XY"[rate_order.index("B")]]["matureRate"] == pytest.approx(0.085)
    vote = deepcopy(p["exitReview"]["blind"]["vote"])
    vote.update(packet=public["packet"])
    vote["rates"]["pick"] = "XY"[rate_order.index("B")]
    vote["terminal"]["pick"] = "XY"[terminal_order.index("A")]
    b.freeze(judge / "decision.json", vote)
    invoke(monkeypatch, "seal", root)
    with pytest.raises(FileExistsError):
        b.seal(root)
    b.freeze(tmp_path / "ops", dict(underwriting=plan()))
    invoke(monkeypatch, "attach", tmp_path / "ops", root / "blind-exit.json", tmp_path / "out")
    first = b.read(tmp_path / "out")["underwriting"]
    assert first["cases"] == plan()["cases"]
    report = b.audit(first, e.alternative(first, "BA"))
    assert report["selection"] == report["choice"] == "BA"
    assert not report["holds"]
    assert "blind selection" in str(b.audit(first, first)["holds"])


@pytest.mark.parametrize(
    "fault",
    [
        "vote",
        "test",
        "models",
        "source",
        "order",
        "date",
        "role",
        "duplicate",
        "missing",
        "pick",
        "calibration",
        "approval",
        "rates",
        "note",
    ],
)
def test_approval_replays_binding(fault):
    p = panel_plan(plan())
    t = p["exitReview"]
    panel = t["blind"]
    record = panel["record"]
    locked = record["lock"]
    vote = panel["vote"]
    if fault == "vote":
        vote["packet"] = "stale"
    if fault == "test":
        t["tests"] = t["tests"][:1]
    if fault == "models":
        record["estimates"][0]["fair"] = 100
    if fault == "source":
        locked["sources"] = {}
    if fault == "order":
        record["order"]["rates"] = "BB"
    if fault == "date":
        locked["baseYear"] -= 1
    if fault == "role":
        locked["agents"][0] = " AUTHOR "
    if fault == "duplicate":
        locked["agents"][2] = " First "
    if fault == "missing":
        del t["blind"]
    if fault == "pick":
        panel["selection"] = "AB"
    if fault == "calibration":
        vote["rates"]["independent"] = False
    if fault == "approval":
        vote["terminal"]["pick"] = "Y"
        panel["selection"] = "AB"
    if fault == "rates":
        t["rates"] = 0.095
    if fault == "note":
        record["estimates"][0]["rateNote"]["source"] = "unverified"
    assert b.audit(p, p)["holds"]


def test_no_auto_selection():
    p = competing_plan(plan())
    assert not e.replay(p, p)["holds"]
    assert "blind exit" in str(b.audit(p, p)["holds"])
    p = panel_plan(plan())
    record = p["exitReview"]["blind"]["record"]
    record["lock"]["tests"][0].update(low=0, high=1)
    vote = p["exitReview"]["blind"]["vote"]
    vote.update(packet=b.packet(record)["packet"])
    b.attach(p, b.build(record, vote))
    report = b.audit(p, p)
    assert report["choice"] == "?A" and report["selection"] == "AA"
    assert "unresolved rates" in str(report["holds"])


def test_offline():
    p = panel_plan(plan())
    record = p["exitReview"]["blind"]["record"]
    for item, rate in zip(record["estimates"], [0.10, 0.085], strict=True):
        item["rates"] = rate
    vote = p["exitReview"]["blind"]["vote"]
    vote.update(packet=b.packet(record)["packet"])
    b.attach(p, b.build(record, vote))
    assert b.audit(p, p)["holds"] == ["illustrative flat rates require full calibration"]


def test_detect_changed_source_and_early_estimate(tmp_path):
    src, root = tmp_path / "primary", tmp_path / "private"
    src.mkdir()
    (src / "a").write_text("vintage")
    record = panel_plan(plan())["exitReview"]["blind"]["record"]
    b.prepare(root, src, record["lock"])
    b.freeze(root / "judge/tests.json", record["lock"]["tests"])
    b.freeze(root / "one/estimate.json", record["estimates"][0])
    with pytest.raises(ValueError, match="precede"):
        b.lock(root)
    (root / "one/estimate.json").unlink()
    b.lock(root)
    (root / "two/sources/a").write_text("new")
    with pytest.raises(ValueError, match="source drift"):
        b.reveal(root)


def test_attach_rejects_mixed_vintages_and_edits():
    p = panel_plan(plan())
    panel = p["exitReview"]["blind"]
    bundle = b.build(panel["record"], panel["vote"])
    with pytest.raises(ValueError, match="vintage"):
        b.attach(dict(plan(), symbol="WRONG"), bundle)
    bundle["cases"] = deepcopy(bundle["exitReview"]["cases"])
    with pytest.raises(ValueError, match="changed bundle"):
        b.attach(plan(), bundle)
