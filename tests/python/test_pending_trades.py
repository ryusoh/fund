"""Exercise the holdings CLI, staged ledger and release interlock together."""

import argparse
import hashlib
import json
import logging
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from scripts.commands import holdings, update_all
from scripts.data import update_fund_data
from scripts.portfolio import financial_quality, import_recovery, manual_fills
from scripts.portfolio import manage_holdings as manager
from scripts.portfolio import pending_trades as pending
from scripts.portfolio import reconcile_holdings as lots
from scripts.twrr import financial_release, step01_load_transactions, step05_cashflows

COLUMNS = (
    manager.BASE_LEDGER_COLUMNS
    + manager.OPTIONAL_LEDGER_COLUMNS
    + ["Decision ID"]
    + manager.REINVESTMENT_COLUMNS
)
DAY = date(2026, 1, 8)


def seal_fixture(data):
    ledger, book, splits = data / pending.LEDGER, data / pending.BOOK, data / pending.SPLITS
    lots.save_baseline(
        lots.create_baseline(lots.load_holdings(book), ledger, splits, DAY), data / pending.ANCHOR
    )
    inputs = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in data.iterdir() if p.is_file()
    }
    if (data / manual_fills.FILE).exists():
        inputs[manual_fills.FILE] = hashlib.sha256(
            (data / manual_fills.FILE).read_bytes()
        ).hexdigest()
    (data / financial_release.MANIFEST).write_text(
        json.dumps({"inputs": inputs, "session": "2026-01-07"})
    )


def cli(*argv):
    parser = argparse.ArgumentParser()
    holdings.add_parser(parser.add_subparsers())
    args = parser.parse_args(["holdings", *argv])
    args.func(args)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    data = tmp_path / "data"
    (data / "output").mkdir(parents=True)
    (data / "analysis").mkdir()
    (data / "checkpoints").mkdir()
    (data / "analysis/watchlist.json").write_text('{"tickers": ["XYZ"]}')
    ledger, book, splits = data / pending.LEDGER, data / pending.BOOK, data / pending.SPLITS
    ledger.write_text(",".join(COLUMNS) + "\n01/05/2026,Buy,ABC,10,100,0,External,lot_a,,,,,")
    splits.write_text("Symbol,Split Date,Split Ratio\n")
    book.write_text(json.dumps({"ABC": {"shares": "10", "average_price": "100"}}))
    seal_fixture(data)
    monkeypatch.setattr(manager, "BASE_DIR", tmp_path)
    monkeypatch.setattr(manager, "DEFAULT_TRANSACTIONS_FILE_PATH", ledger)
    monkeypatch.setattr(manager, "DEFAULT_HOLDINGS_FILE_PATH", book)
    monkeypatch.setattr(manager, "DEFAULT_SPLITS_FILE_PATH", splits)
    monkeypatch.setattr(manager, "market_today", lambda: DAY)
    monkeypatch.setattr(update_fund_data, "completed_session", lambda now: DAY.isoformat())
    monkeypatch.setattr(update_all, "ROOT", tmp_path)
    monkeypatch.setattr(financial_release, "DATA", data)
    monkeypatch.setattr(financial_quality, "LEGACY_ROWS", 1)
    monkeypatch.setattr(financial_quality, "TRADE_PREFIX", lots.hash_data_row_prefix(ledger, 1))
    monkeypatch.setattr(financial_quality, "COUNTS", dict.fromkeys(financial_quality.COUNTS, 0))
    monkeypatch.setattr(financial_quality, "COST_LIMITS", {"ABC": "0.000001"})
    return tmp_path


def snapshot(root):
    return {
        p: p.read_bytes()
        for folder in ("data", "trades")
        for p in (root / folder).rglob("*")
        if p.is_file()
    }


def test_new_york_default_uses_one_execution_day(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 9, 2, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(manager, "datetime", Clock)
    assert manager.market_today() == DAY


def test_trade_batch_crosses_last_close_without_changing_closed_book(
    repo, monkeypatch, capsys, caplog
):
    caplog.set_level(logging.INFO)
    original = snapshot(repo)
    cli(
        "sell",
        "ABC",
        "1.2",
        "108",
        "--trade-date",
        "2026-01-07",
        "--allocations",
        "1:1.2",
        "--fee",
        "0.25",
        "--cashflow-type",
        "Internal",
    )
    cli("buy", "XYZ", "0.7", "10")
    cli("buy", "xyz", "0.7", "10")
    cli("pending")
    cli("list")
    assert "3 pending" in capsys.readouterr().out
    assert "8.8" in caplog.text and "1.4" in caplog.text
    path = repo / pending.PENDING
    rows = pending._read(path)
    assert rows[0]["Lot Allocations"] == "lot_a:1.2"
    assert rows[0]["Trade Date"] == "01/07/2026"
    assert [r["Lot ID"] for r in rows[1:]] == [
        lots.stable_lot_id("2026-01-08", "XYZ", "0.7", "10", n) for n in range(2)
    ]
    assert rows[1]["Fee"] == rows[1]["Cashflow Type"] == ""
    before = snapshot(repo)
    with pytest.raises(SystemExit, match="Pending trades"):
        update_all._run(argparse.Namespace())
    for options in ({"live": True}, {"write": True}):
        with pytest.raises(ValueError, match="Pending trades"):
            financial_release.run(**options)
    assert snapshot(repo) == before
    monkeypatch.setattr(update_fund_data, "completed_session", lambda now: "2026-01-07")
    with pytest.raises(ValueError, match="2026-01-08 US close"):
        pending.apply_pending(repo)
    for file, contents in original.items():
        assert file.read_bytes() == contents

    monkeypatch.setattr(update_fund_data, "completed_session", lambda now: DAY.isoformat())
    pending.apply_pending(repo)
    pending.require_empty(repo)
    data = repo / "data"
    ledger = data / pending.LEDGER
    assert ledger.read_bytes().startswith(original[ledger])
    posted = pending._read(ledger)
    assert len(posted) == 4
    assert posted[1]["Fee"] == "0.25" and posted[1]["Cashflow Type"] == "Internal"
    assert posted[2]["Fee"] == posted[2]["Cashflow Type"] == ""
    assert [r["Lot ID"] for r in posted[1:]] == [r["Lot ID"] for r in rows]
    book = lots.load_holdings(data / pending.BOOK)
    assert book["ABC"]["shares"] == Decimal("8.8")
    assert book["XYZ"] == {"shares": Decimal("1.4"), "average_price": Decimal("10")}
    anchor = lots.load_baseline(data / pending.ANCHOR)
    assert (
        anchor.transactions.row_count == 4 and anchor.transactions.path == "data/transactions.csv"
    )
    assert not lots.validate_baseline(anchor, ledger, data / pending.SPLITS)
    assert financial_quality.cost_differences(data) == {}
    monkeypatch.setattr(step01_load_transactions, "RAW_TRANSACTIONS_PATH", ledger)
    clean = step01_load_transactions.clean_transactions(
        step01_load_transactions.load_transactions()
    )
    flows = step05_cashflows.compute_flow_legs(clean, diagnostics=True)
    counts = {key: int(flows[key].sum()) for key in financial_quality.COUNTS}
    assert counts == {"missing_fees": 2, "assumed_funding": 2, "off_session": 0}
    financial_quality.check_trades(ledger, counts)
    assert manual_fills.FILE in {str(path.relative_to(data)) for path in data.rglob("*.json")}
    assert flows.loc["2026-01-07", "internal_cash"] == pytest.approx(1.2 * 108 - 0.25)
    assert flows.loc["2026-01-08", "contribution"] == pytest.approx(14)
    after = snapshot(repo)
    pending.apply_pending(repo)
    cli("list")
    assert snapshot(repo) == after


def test_backdated_partial_buys_keep_precision_and_fees(repo):
    for price, size in [("11.20", "3"), ("12.47015", "0.21")]:
        cli("buy", "ABC", size, price, "--date", "2026-01-06", "--fee", "0.05")
    cli("apply")
    data = repo / "data"
    shares = Decimal("13.21")
    book = lots.load_holdings(data / pending.BOOK)
    assert abs(book["ABC"]["average_price"] * shares - Decimal("1036.3187315")) < Decimal("1e-10")
    assert financial_quality.cost_differences(data) == {}


@pytest.mark.parametrize("day", ["2026-01-09", "2026-01-03", "2026-01-01", "01/06/2026"])
def test_invalid_trade_dates_write_nothing(repo, day):
    before = snapshot(repo)
    with pytest.raises(SystemExit):
        cli("buy", "ABC", "1", "10", "--date", day)
    assert snapshot(repo) == before


def test_batch_changes_detected_before_scheduled_posting(repo):
    cli("buy", "ABC", "1", "10", "--fee", "0", "--cashflow-type", "External")
    path = repo / pending.PENDING
    path.write_text(path.read_text().replace("External", "Internal"))
    with pytest.raises(ValueError, match="changed outside"):
        pending.apply_pending(repo)


def test_only_logged_fills_can_use_defaults_and_the_receipt_binds_the_exact_row(repo):
    data = repo / "data"
    ledger = data / pending.LEDGER
    cli("buy", "ABC", "1", "10")
    cli("buy", "ABC", "2", "11", "--fee", "0", "--cashflow-type", "External")
    pending.apply_pending(repo)
    counts = {"missing_fees": 1, "assumed_funding": 1, "off_session": 0}
    financial_quality.check_trades(ledger, counts)
    with pytest.raises(ValueError, match="off_session"):
        financial_quality.check_trades(ledger, dict(counts, off_session=1))
    with pytest.raises(ValueError, match="missing_fees"):
        financial_quality.check_trades(ledger, dict(counts, missing_fees=2))
    snapshot_rows = ledger.read_text()
    ledger.write_text(snapshot_rows.replace("ABC,1,10,", "ABC,1,11,"))
    with pytest.raises(ValueError, match="Manual fill mismatch"):
        financial_quality.check_trades(ledger, counts)
    ledger.write_text(
        snapshot_rows.splitlines(keepends=True)[0] + snapshot_rows.splitlines(keepends=True)[1]
    )
    with pytest.raises(ValueError, match="Missing manual fills"):
        financial_quality.check_trades(ledger, counts)
    ledger.write_text(snapshot_rows)
    with pytest.raises(ValueError, match="already recorded"):
        manual_fills.extend(data, data, 1)
    (data / manual_fills.FILE).write_text("[]")
    with pytest.raises(ValueError, match="Invalid manual"):
        financial_quality.check_trades(ledger, counts)
    (data / manual_fills.FILE).unlink()
    with pytest.raises(ValueError, match="missing_fees"):
        financial_quality.check_trades(ledger, counts)


def test_rollback_if_last_replacement_fails(repo, monkeypatch):
    cli("buy", "ABC", "3", "10", "--fee", "0", "--cashflow-type", "External")
    before = snapshot(repo)
    replace = import_recovery.os.replace

    def fail_anchor(src, dst):
        if dst == repo / "data" / pending.ANCHOR:
            raise OSError("test failure")
        replace(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(import_recovery.os, "replace", fail_anchor)
        with pytest.raises(OSError, match="test failure"):
            pending.apply_pending(repo)
    assert snapshot(repo) == before
    assert not (repo / pending.JOURNAL).exists()
    pending.apply_pending(repo)


def test_invalid_pending_sale_and_backfill_leave_queue_alone(repo, capsys):
    cli("buy", "ABC", "1", "90")
    before = snapshot(repo)
    for command in (["sell", "ABC", "15", "20"], ["buy", "ABC", "1", "10", "--date", "2026-01-07"]):
        with pytest.raises(SystemExit):
            cli(*command)
    assert "earlier ABC fill" in capsys.readouterr().err
    assert snapshot(repo) == before


def test_changed_ledger_and_malformed_pending_fail_closed(repo, capsys):
    cli("buy", "ABC", "1", "10")
    path = repo / pending.PENDING
    original = pending._read(path)
    for key, value in [
        ("Ledger SHA256", "other"),
        ("Trade Date", "01/10/2026"),
        ("Order Type", "bad"),
        ("Reinvestment Source", "Broker"),
        ("Fee", "-1"),
    ]:
        pending._write(path, list(original[0]), [{**original[0], key: value}])
        with pytest.raises(SystemExit):
            cli("pending")
    for invalid in ("x,x\n", "a,b\n1\n"):
        path.write_text(invalid)
        with pytest.raises(ValueError):
            pending.require_empty(repo)
    pending._write(path, list(original[0]), original)
    ledger = repo / "data" / pending.LEDGER
    ledger.write_text(ledger.read_text() + "\n")
    with pytest.raises(SystemExit):
        cli("apply")
    assert "Unreleased changes" in capsys.readouterr().err


def test_init_runs_only_on_explicit_local_application(repo, monkeypatch):
    graduated = []
    monkeypatch.setattr(manager, "graduate_new_holding", graduated.append)
    cli("buy", "NEW", "1", "10", "--init", "--fee", "0", "--cashflow-type", "External")
    with pytest.raises(ValueError, match="--init"):
        pending.apply_pending(repo)
    assert not graduated
    cli("apply")
    assert graduated == ["NEW"]


def test_scheduled_job_stages_all_trade_inputs_before_prices_and_publishes_together():
    workflow = Path(".github/workflows/twrr-refresh.yaml").read_text()
    assert (
        'python3 -m scripts.portfolio.pending_trades; then'
        in workflow.split('echo \'skip=true\'')[0]
    )
    assert workflow.index("pending_trades --apply-pending") < workflow.index(
        "python scripts/data/update_fund_data.py"
    )
    add = next(line for line in workflow.splitlines() if "git add -- trades/" in line)
    assert all(f"data/{name}" in add for name in (pending.LEDGER, pending.ANCHOR, pending.BOOK))
    assert workflow.index("make twrr-validate") < workflow.index(add) < workflow.index("git push")
    pages = Path(".github/workflows/pages.yml").read_text()
    assert pages.index("scripts.portfolio.pending_trades") < pages.index(
        "scripts.analysis.valuation_snapshot"
    )


def test_live_pending_queue_replays_against_the_committed_inputs():
    cli("pending")


def test_direct_future_append_still_blocks_the_closed_replay(repo, monkeypatch):
    ledger = repo / "data" / pending.LEDGER
    manager.record_transaction("Buy", "ABC", Decimal("1"), Decimal("2"), ledger, trade_date=DAY)
    monkeypatch.setattr(step01_load_transactions, "RAW_TRANSACTIONS_PATH", ledger)
    with pytest.raises(ValueError, match="2026-01-08.*through 2026-01-07"):
        financial_release.replay(financial_release.pd.date_range("2026-01-05", periods=3))


def test_exact_sale_removes_cost_of_selected_lot_and_can_close_position(repo, capsys):
    cli("buy", "ABC", "1", "10", "--fee", "2")
    cli("sell", "ABC", "10", "20", "--allocations", "lot_a:10")
    assert "1 shares at $12.000000" in capsys.readouterr().out
    cli("sell", "ABC", "1", "20", "--allocations", "1:1")
    assert "Projected ABC: closed" in capsys.readouterr().out
    cli("apply")
    assert not lots.load_holdings(repo / "data" / pending.BOOK)


@pytest.mark.parametrize("old_sold,new_sold", [(0, 1), (0, 2), (4, 0), (8, 0), (4, 1)])
@pytest.mark.parametrize("separate_batch", [True, False])
def test_selected_sale_preserves_estimated_legacy_cost(
    repo, monkeypatch, capsys, old_sold, new_sold, separate_batch
):
    data = repo / "data"
    manager.record_transaction(
        "Sell", "ABC", Decimal(2), Decimal(105), data / pending.LEDGER, trade_date=date(2026, 1, 6)
    )
    (data / pending.BOOK).write_text(json.dumps({"ABC": {"shares": 8, "average_price": 90}}))
    seal_fixture(data)
    monkeypatch.setitem(financial_quality.COST_LIMITS, "ABC", "80")
    cli("buy", "ABC", "2", "150", "--fee", "2")
    lot_id = pending._read(repo / pending.PENDING)[0]["Lot ID"]
    if separate_batch:
        pending.apply_pending(repo)
        seal_fixture(data)
    selected = [("lot_a", old_sold), (lot_id, new_sold)]
    allocation = ";".join(f"{lot}:{qty}" for lot, qty in selected if qty)
    sold = old_sold + new_sold
    cli("sell", "ABC", str(sold), "190", "--fee", "0.25", "--allocations", allocation)
    remaining_cost = Decimal((8 - old_sold) * 90 + (2 - new_sold) * 151)
    expected = remaining_cost / (10 - sold)
    assert f"at ${expected:.6f} average" in capsys.readouterr().out
    pending.apply_pending(repo)
    item = lots.load_holdings(data / pending.BOOK)["ABC"]
    assert item["shares"] == 10 - sold
    assert abs(item["average_price"] * item["shares"] - remaining_cost) < Decimal("1e-10")
    assert Decimal(financial_quality.cost_differences(data)["ABC"]) == (8 - old_sold) * 10


def test_invalid_quantity_and_lot_selection_never_create_pending_file(repo):
    for args in (
        ["buy", "ABC", "invalid", "10"],
        ["buy", "ABC", "1", "NaN"],
        ["sell", "ABC", "1", "1", "--allocations", "1:99"],
    ):
        with pytest.raises(SystemExit):
            cli(*args)
    assert not (repo / pending.PENDING).exists()


def test_decision_link_uses_execution_day_instead_of_entry_day(repo, monkeypatch):
    configs = repo / "data/analysis"
    (configs / "ABC.json").write_text(
        json.dumps(
            {"decision_journal": [{"date": "2026-01-07", "action": "ADD", "decision_id": "entry"}]}
        )
    )
    monkeypatch.setattr(manager, "DEFAULT_ANALYSIS_DIR", configs)
    with pytest.raises(ValueError, match="earlier journal"):
        cli("buy", "ABC", "1", "10", "--date", "2026-01-06", "--decision-id", "entry")
    assert not (repo / pending.PENDING).exists()
    cli("buy", "ABC", "1", "10", "--decision-id", "entry")
    cli("pending")
    assert pending._read(repo / pending.PENDING)[0]["Decision ID"] == "entry"


def test_reserved_paths_and_extra_arguments_rejected(repo):
    for args in (
        ["pending", "EXTRA"],
        ["--file", "custom.json", "apply"],
        ["--file", "custom.json", "sell", "ABC", "1", "20"],
    ):
        with pytest.raises(SystemExit):
            cli(*args)
    (repo / "trades").mkdir()
    (repo / pending.PENDING).symlink_to(repo / "data" / pending.LEDGER)
    with pytest.raises(SystemExit):
        cli("buy", "ABC", "1", "2")


def test_concurrent_edit_survives_application(repo, monkeypatch):
    cli("buy", "ABC", "1", "10", "--fee", "0", "--cashflow-type", "External")
    path = repo / pending.PENDING
    original = pending._prepare_apply

    def edit(*args):
        original(*args)
        path.write_text("another fill")

    monkeypatch.setattr(pending, "_prepare_apply", edit)
    with pytest.raises(SystemExit):
        cli("apply")
    assert path.read_text() == "another fill"


@pytest.mark.parametrize("trade", [("buy", "NEW", "1", "10"), ("sell", "ABC", "10", "100")])
def test_nightly_batches_keep_analysis_membership(repo, trade, capsys):
    cli(*trade, "--fee", "0", "--cashflow-type", "External")
    guidance = capsys.readouterr().out
    assert "Tracked tickers would change" in guidance and "Commit trades/" not in guidance
    before = snapshot(repo)
    with pytest.raises(ValueError, match="Tracked tickers would change"):
        pending.apply_pending(repo)
    assert snapshot(repo) == before


def test_simple_buy_and_sell_do_not_prompt_and_the_only_lot_is_known(repo, monkeypatch):
    monkeypatch.setattr(manager.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("unexpected prompt"))
    cli("buy", "XYZ", "10", "150.50")
    cli("sell", "XYZ", "2.5", "152")
    buy, sell = pending._read(repo / pending.PENDING)
    assert sell["Lot Allocations"] == buy["Lot ID"] + ":2.5"
    pending.apply_pending(repo)
    assert lots.load_holdings(repo / "data" / pending.BOOK)["XYZ"]["shares"] == Decimal("7.5")


def test_multi_lot_sale_defaults_to_estimate_and_selection_remains_available(
    repo, monkeypatch, capsys
):
    monkeypatch.setattr(manager.sys.stdin, "isatty", lambda: True)
    cli("buy", "ABC", "2", "100")
    cli("sell", "ABC", "1", "100")
    assert "estimated pro-rata" in capsys.readouterr().out
    monkeypatch.setattr("builtins.input", lambda *_: "1:1")
    cli("sell", "ABC", "1", "100", "--allocations", "prompt")
    assert pending._read(repo / pending.PENDING)[-1]["Lot Allocations"] == "lot_a:1"
    monkeypatch.setattr(manager, "prompt_for_allocations", lambda *a: None)
    with pytest.raises(SystemExit):
        cli("sell", "ABC", "1", "100", "--allocations", "prompt")
    pending.apply_pending(repo)
    assert lots.load_holdings(repo / "data" / pending.BOOK)["ABC"]["shares"] == Decimal("10")


def test_partial_sale_without_reviewed_costs_explains_lot_choice_before_saving(repo, capsys):
    cli("buy", "XYZ", "2", "100")
    cli("buy", "XYZ", "1", "100")
    before = snapshot(repo)
    with pytest.raises(SystemExit):
        cli("sell", "XYZ", "1", "108")
    assert "--allocations prompt" in capsys.readouterr().err
    assert snapshot(repo) == before
    cli("sell", "XYZ", "1", "108", "--allocations", "1:1")
    cli("sell", "XYZ", "2", "108")
    pending.apply_pending(repo)
    assert "XYZ" not in lots.load_holdings(repo / "data" / pending.BOOK)


@pytest.fixture
def broker_repo(repo):
    (repo / "scripts").mkdir()
    for name in ("holdings.txt", "holdings.json"):
        (repo / "data/output" / name).write_text("original")
    return repo


def broker_correction(repo, monkeypatch, *args):
    from types import SimpleNamespace

    from scripts.commands import correct_cost

    monkeypatch.setattr(correct_cost, "ROOT", repo)
    monkeypatch.setattr(
        correct_cost.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0)
    )
    parser = argparse.ArgumentParser()
    correct_cost.add_parser(parser.add_subparsers())
    parsed = parser.parse_args(["correct-cost", "ABC", *args])
    parsed.func(parsed)


def estimated_book(repo):
    data = repo / "data"
    manager.record_transaction(
        "Sell", "ABC", Decimal(2), Decimal(105), data / pending.LEDGER, trade_date=date(2026, 1, 6)
    )
    (data / pending.BOOK).write_text(json.dumps({"ABC": {"shares": 8, "average_price": 100}}))
    seal_fixture(data)
    manifest = data / financial_release.MANIFEST
    record = json.loads(manifest.read_bytes())
    record.update(
        outputs={"output/holdings.json": "x", "output/holdings.txt": "y"},
        exceptions={"costDifferenceUSD": {}},
    )
    manifest.write_text(json.dumps(record))
    return data


def test_broker_statement_confirms_only_one_estimated_average(broker_repo, monkeypatch):
    repo = broker_repo
    data = estimated_book(repo)
    before = snapshot(repo)
    with pytest.raises(SystemExit, match="confirm-shares"):
        broker_correction(repo, monkeypatch, "90")
    assert snapshot(repo) == before
    broker_correction(repo, monkeypatch, "90", "--confirm-shares", "8")
    assert financial_quality.COST_LIMITS["ABC"] == "0.000001"
    assert financial_quality.cost_differences(data) == {"ABC": "80.000000"}
    baseline = lots.load_baseline(data / pending.ANCHOR)
    receipt = baseline.lots["ABC"].broker
    assert receipt.quantity == 8 and receipt.average_price == 90
    assert receipt.transactions == baseline.transactions
    assert receipt.splits == baseline.splits
    assert before[data / pending.LEDGER] == (data / pending.LEDGER).read_bytes()
    # Seal the new book for the next correction without recreating its baseline.
    manifest = data / financial_release.MANIFEST
    record = json.loads(manifest.read_bytes())
    for name in (pending.BOOK, pending.ANCHOR):
        record["inputs"][name] = hashlib.sha256((data / name).read_bytes()).hexdigest()
    manifest.write_text(json.dumps(record))
    with pytest.raises(SystemExit, match="confirm-shares"):
        broker_correction(repo, monkeypatch, "91")
    broker_correction(repo, monkeypatch, "100")
    assert lots.load_baseline(data / pending.ANCHOR).lots["ABC"].broker is None


def test_broker_confirmation_cannot_override_exact_lots(broker_repo, monkeypatch):
    repo = broker_repo
    before = snapshot(repo)
    with pytest.raises(SystemExit, match="AVERAGE_COST_MISMATCH"):
        broker_correction(repo, monkeypatch, "90", "--confirm-shares", "10")
    assert snapshot(repo) == before


@pytest.mark.parametrize(
    "change", ["price", "ticker", "prefix", "split", "quantity", "malformed", "nonfinite"]
)
def test_invalid_broker_receipt_is_rejected(broker_repo, monkeypatch, change):
    repo = broker_repo
    data = estimated_book(repo)
    broker_correction(repo, monkeypatch, "90", "--confirm-shares", "8")
    path = data / pending.ANCHOR
    payload = json.loads(path.read_bytes())
    lot = payload["lots"]["ABC"]
    receipt = lot["broker_confirmation"]
    if change == "prefix":
        receipt["transactions"]["sha256"] = "wrong"
    elif change == "split":
        receipt["splits"]["sha256"] = "wrong"
    elif change == "malformed":
        lot["broker_confirmation"] = None
    else:
        key, value = {
            "price": ("average_price", "89"),
            "ticker": ("ticker", "ZZ"),
            "quantity": ("quantity", "7"),
            "nonfinite": ("quantity", "NaN"),
        }[change]
        receipt[key] = value
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="broker|unreviewed cost discrepancy"):
        financial_quality.cost_differences(data)


@pytest.mark.parametrize("action", ["buy", "sell", "close"])
def test_confirmed_gap_after_a_later_fill(broker_repo, monkeypatch, action):
    repo = broker_repo
    data = estimated_book(repo)
    broker_correction(repo, monkeypatch, "90", "--confirm-shares", "8")
    ledger = data / pending.LEDGER
    work = repo / "later"
    work.mkdir()
    (work / pending.LEDGER).write_bytes(ledger.read_bytes())
    quantity = 8 if action == "close" else 2
    side = "Buy" if action == "buy" else "Sell"
    manager.record_transaction(
        side, "ABC", Decimal(quantity), Decimal(135), work / pending.LEDGER, trade_date=DAY
    )
    book = pending._replay(data, work / pending.LEDGER, 1)
    pending._prepare_apply(data, work, book)
    if action == "close":
        assert "ABC" not in lots.load_baseline(work / pending.ANCHOR).lots
        return
    expected = 80 if action == "buy" else 60
    assert Decimal(financial_quality.cost_differences(work)["ABC"]) == expected
    book["ABC"]["average_price"] = Decimal("10")
    with pytest.raises(ValueError, match="unreviewed cost discrepancy"):
        pending._prepare_apply(data, work, book)


@pytest.mark.parametrize("average", ["90", "110"])
def test_broker_confirmation_cannot_add_an_unreviewed_ticker(broker_repo, monkeypatch, average):
    estimated_book(broker_repo)
    before = snapshot(broker_repo)
    monkeypatch.setattr(financial_quality, "COST_LIMITS", {})
    with pytest.raises(SystemExit, match="unreviewed cost discrepancy"):
        broker_correction(broker_repo, monkeypatch, average, "--confirm-shares", "8")
    assert snapshot(broker_repo) == before


def test_broker_average_above_replayed_cost(broker_repo, monkeypatch):
    data = estimated_book(broker_repo)
    broker_correction(broker_repo, monkeypatch, "110", "--confirm-shares", "8")
    assert financial_quality.cost_differences(data) == {"ABC": "-80.000000"}


def test_confirmed_split_history_allows_unrelated_appends_only(broker_repo, monkeypatch):
    splits = broker_repo / "data" / pending.SPLITS
    original = splits.read_text() + "XYZ,2025-01-06,2:1\n"
    splits.write_text(original)
    data = estimated_book(broker_repo)
    broker_correction(broker_repo, monkeypatch, "90", "--confirm-shares", "8")
    assert financial_quality.cost_differences(data) == {"ABC": "80.000000"}
    splits.write_text(original + "XYZ,2026-01-06,3:1\n")
    assert financial_quality.cost_differences(data) == {"ABC": "80.000000"}

    # A later fill rebuilds the outer baseline. The original confirmation still binds
    # the earlier split rows even if the outer baseline now covers a longer prefix.
    work = broker_repo / "later"
    work.mkdir()
    (work / pending.LEDGER).write_bytes((data / pending.LEDGER).read_bytes())
    manager.record_transaction(
        "Buy", "ABC", Decimal(2), Decimal(135), work / pending.LEDGER, trade_date=DAY
    )
    pending._prepare_apply(data, work, pending._replay(data, work / pending.LEDGER, 1))
    assert financial_quality.cost_differences(work) == {"ABC": "80.000000"}
    path = work / pending.SPLITS
    path.write_text(path.read_text().replace("2:1", "4:1"))
    baseline = lots.load_baseline(work / pending.ANCHOR)
    new_source = replace(baseline.splits, sha256=lots.hash_data_row_prefix(path, 2))
    lots.save_baseline(replace(baseline, splits=new_source), work / pending.ANCHOR)
    with pytest.raises(ValueError, match="unreviewed cost discrepancy"):
        financial_quality.cost_differences(work)


@pytest.mark.parametrize("ratio,quantity", [("2:1", 16), ("1:2", 4), ("7:1", 56)])
def test_confirmed_position_survives_split_and_later_buy(broker_repo, monkeypatch, ratio, quantity):
    data = estimated_book(broker_repo)
    broker_correction(broker_repo, monkeypatch, "90", "--confirm-shares", "8")
    split_path = data / pending.SPLITS
    split_path.write_text(split_path.read_text() + f"ABC,2026-01-07,{ratio}\n")
    path = data / pending.ANCHOR
    before = lots.load_baseline(path)
    average = (Decimal(720) / quantity).quantize(Decimal("1e-12"))
    book = {"ABC": {"shares": Decimal(quantity), "average_price": average}}
    manager.save_holdings(data / pending.BOOK, book, precision=Decimal("1e-12"))
    before.lots["ABC"] = replace(
        before.lots["ABC"], quantity=Decimal(quantity), total_cost=quantity * average
    )
    lots.save_baseline(before, path)
    assert financial_quality.cost_differences(data) == {"ABC": "80.000000"}
    work = broker_repo / "later"
    work.mkdir()
    (work / pending.LEDGER).write_bytes((data / pending.LEDGER).read_bytes())
    manager.record_transaction(
        "Buy", "ABC", Decimal(2), Decimal(135), work / pending.LEDGER, trade_date=DAY
    )
    pending._prepare_apply(data, work, pending._replay(data, work / pending.LEDGER, 1))
    assert financial_quality.cost_differences(work) == {"ABC": "80.000000"}
    book["ABC"]["average_price"] -= Decimal("0.01")
    manager.save_holdings(data / pending.BOOK, book, precision=Decimal("1e-12"))
    before.lots["ABC"] = replace(
        before.lots["ABC"], total_cost=quantity * book["ABC"]["average_price"]
    )
    lots.save_baseline(before, path)
    with pytest.raises(ValueError, match="unreviewed cost discrepancy"):
        financial_quality.cost_differences(data)
