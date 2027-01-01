"""Broker corrections must remain separate from trade booking and historical returns."""

import hashlib
import json
from argparse import ArgumentParser
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from scripts.commands import correct_cost as command
from scripts.portfolio import financial_quality, pending_trades
from scripts.portfolio import reconcile_holdings as lots


@pytest.fixture
def repo(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "output").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "trades").mkdir()
    (tmp_path / "trades/pending.csv").write_text("Batch SHA256\n")
    (data / "transactions.csv").write_text("ledger\n")
    (data / "split_history.csv").write_text("splits\n")
    book = {
        "ABC": {"shares": "3.125", "average_price": "12.400000000000"},
        "EF": {"shares": "5", "average_price": "5.100000000000"},
    }
    (data / command.BOOK).write_text(json.dumps(book))
    anchor = lots.create_baseline(
        lots.load_holdings(data / command.BOOK),
        data / "transactions.csv",
        data / "split_history.csv",
        date(2026, 12, 31),
    )
    lots.save_baseline(anchor, data / command.BASELINE)
    for name in command.REPORTS:
        (data / name).write_text("original")
    manifest = {
        "inputs": {
            command.BOOK: hashlib.sha256((data / command.BOOK).read_bytes()).hexdigest(),
            command.BASELINE: "anchor",
        },
        "outputs": dict.fromkeys(command.REPORTS, "report"),
        "through": "2026-12-31",
        "exceptions": {"costDifferenceUSD": {"ABC": "2"}},
    }
    (data / command.RELEASE).write_text(json.dumps(manifest))
    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(financial_quality, "cost_differences", lambda _: {})
    return tmp_path


def invoke(*args):
    parser = ArgumentParser()
    command.add_parser(parser.add_subparsers())
    parsed = parser.parse_args(["correct-cost", *args])
    parsed.func(parsed)


def snapshot(root):
    return {p: p.read_bytes() for p in (root / "data").rglob("*") if p.is_file()}


def test_delayed_update(repo, monkeypatch, capsys):
    calls = []

    def simulate(cmd, *, cwd, capture_output, text):
        assert capture_output and text and cwd != repo
        calls.append(cmd[2:])
        if cmd[-1] == "scripts.ratios.calculate_ratios":
            for name in command.REPORTS:
                (cwd / "data" / name).write_text("updated")
        if cmd[-1] == "--write":
            path = cwd / "data" / command.RELEASE
            manifest = json.loads(path.read_bytes())
            manifest["exceptions"]["costDifferenceUSD"]["ABC"] = "2.5"
            manifest["inputs"][command.BOOK] = hashlib.sha256(
                (cwd / "data" / command.BOOK).read_bytes()
            ).hexdigest()
            path.write_text(json.dumps(manifest))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(command.subprocess, "run", simulate)
    before = snapshot(repo)
    invoke("abc", "12.24")
    assert calls == [
        ["scripts.twrr.financial_release"],
        ["scripts.ratios.calculate_ratios"],
        ["scripts.twrr.financial_release", "--write"],
    ]
    after = snapshot(repo)
    data = repo / "data"
    assert {k for k, v in before.items() if after[k] != v} == {
        data / name for name in command.FILES
    }
    book = lots.load_holdings(data / command.BOOK)
    assert book["ABC"] == {"shares": Decimal("3.125"), "average_price": Decimal("12.24")}
    assert book["EF"]["average_price"] == Decimal("5.1")
    baseline = lots.load_baseline(data / command.BASELINE)
    assert baseline.lots["ABC"].total_cost == Decimal("38.25")
    assert baseline.as_of.isoformat() == "2026-12-31"
    assert not (repo / pending_trades.JOURNAL).exists()
    invoke("ABC", "12.24")
    assert "No changes" in capsys.readouterr().out
    assert len(calls) == 3
    assert snapshot(repo) == after


@pytest.mark.parametrize("price", ["-1", "0", "bad", "NaN", "Infinity", "12.0000000000001"])
def test_invalid_price(repo, price):
    before = snapshot(repo)
    with pytest.raises(SystemExit):
        invoke("ABC", price)
    assert snapshot(repo) == before


def test_reject_missing_or_pending(repo):
    before = snapshot(repo)
    with pytest.raises(SystemExit, match="No current position"):
        invoke("ZZ", "9")
    (repo / "trades/pending.csv").write_text("Batch SHA256\npending\n")
    with pytest.raises(SystemExit, match="Pending trades"):
        invoke("ABC", "9")
    assert snapshot(repo) == before


def test_limit_is_not_widened_by_a_correction(repo, monkeypatch):
    before = snapshot(repo)
    monkeypatch.setattr(command.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))

    def reject(data):
        raise ValueError("ABC: unreviewed cost discrepancy")

    monkeypatch.setattr(financial_quality, "cost_differences", reject)
    with pytest.raises(SystemExit, match="unreviewed cost discrepancy"):
        invoke("ABC", "12.23")
    assert snapshot(repo) == before


@pytest.mark.parametrize("edit", ["ledger", "history"])
def test_reject_mixed_release(repo, monkeypatch, edit):
    before = snapshot(repo)

    def interfere(work, *args):
        if edit == "ledger":
            path = repo / "data/transactions.csv"
            path.write_text("updated ledger")
            before[path] = path.read_bytes()
        else:
            path = work / "data" / command.RELEASE
            path.write_text(json.dumps({**json.loads(path.read_bytes()), "through": "2027-01-01"}))

    monkeypatch.setattr(command, "_build", interfere)
    with pytest.raises(SystemExit, match="ledger changed|unrelated release"):
        invoke("ABC", "12.23")
    assert snapshot(repo) == before


def test_refuse_unreleased_edit_even_if_price_matches(repo):
    path = repo / "data" / command.BOOK
    path.write_text(path.read_text().replace("12.400", "12.500"))
    with pytest.raises(SystemExit, match="direct edits"):
        invoke("ABC", "12.50")


def test_failed_release_does_not_publish(repo, monkeypatch):
    before = snapshot(repo)
    failure = SimpleNamespace(returncode=1, stderr="release mismatch")
    monkeypatch.setattr(command.subprocess, "run", lambda *a, **kw: failure)
    with pytest.raises(SystemExit, match="release mismatch"):
        invoke("ABC", "12.23")
    assert snapshot(repo) == before


def test_refuse_linked_baseline(repo):
    anchor = repo / "data" / command.BASELINE
    original = anchor.rename(repo / "outside")
    anchor.symlink_to(original)
    with pytest.raises(SystemExit, match="regular"):
        invoke("ABC", "12.23")


def test_publish_failure_restores_original_files(repo, monkeypatch):
    from scripts.portfolio import import_recovery

    before = snapshot(repo)
    replace = import_recovery.os.replace

    def interrupt(path, dest):
        if dest == repo / "data" / command.BASELINE:
            raise OSError("interrupted correction")
        replace(path, dest)

    monkeypatch.setattr(import_recovery.os, "replace", interrupt)
    monkeypatch.setattr(command.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
    with pytest.raises(SystemExit, match="interrupted correction"):
        invoke("ABC", "12.23")
    assert snapshot(repo) == before
    assert not (repo / pending_trades.JOURNAL).exists()


def test_other_holding_cannot_lose_precision(repo):
    path = repo / "data" / command.BOOK
    path.write_text(path.read_text().replace("5.100000000000", "5.1000000000001"))
    with pytest.raises(ValueError, match="lose precision"):
        command._prepare(repo / "data", "ABC", Decimal("12.23"))


@pytest.mark.parametrize("quantity", ["0", "-5", "NaN", "Infinity", "abc", "sNaN", "3.12"])
def test_confirmed_shares_must_match_exactly(repo, quantity):
    before = snapshot(repo)
    with pytest.raises(SystemExit):
        invoke("ABC", "12.22", "--confirm-shares", quantity)
    assert snapshot(repo) == before
