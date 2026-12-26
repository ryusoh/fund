"""Tests for SEC Form 4 insider activity aggregator (scripts.analysis.insider_activity)."""

from __future__ import annotations

import json
from datetime import date

import pytest

from scripts.analysis import insider_activity
from scripts.filings.contracts.env_keys import SEC_USER_AGENT_ENV


def _sample_form4_xml(reporter: str, txs: list[tuple[str, str, float, float]]) -> str:
    blocks = []
    for tx_date, code, shares, price in txs:
        block = f"""
            <nonDerivativeTransaction>
              <transactionDate><value>{tx_date}</value></transactionDate>
              <transactionCoding><transactionCode>{code}</transactionCode></transactionCoding>
              <transactionAmounts>
                <transactionShares><value>{shares}</value></transactionShares>
                <transactionPricePerShare><value>{price}</value></transactionPricePerShare>
              </transactionAmounts>
            </nonDerivativeTransaction>
            """
        blocks.append(block)
    return (
        "<ownershipDocument>"
        f"<reportingOwner><reportingOwnerId><rptOwnerName>{reporter}</rptOwnerName></reportingOwnerId></reportingOwner>"
        f"<nonDerivativeTable>{''.join(blocks)}</nonDerivativeTable>"
        "</ownershipDocument>"
    )


def test_parse_form4_xml_filters_open_market_and_rejects_xxe() -> None:
    xml_doc = _sample_form4_xml(
        "Alice Director",
        [
            ("2026-11-10", "P", 1000.0, 42.5),
            ("2026-11-15", "A", 5000.0, 0.0),  # award -> ignored
            ("2026-11-20", "M", 2000.0, 10.0),  # exercise -> ignored
            ("2026-12-01", "S", 250.0, 48.0),
        ],
    )
    parsed = insider_activity.parse_form4_xml(xml_doc)
    assert len(parsed) == 2
    assert parsed[0]["transactionCode"] == "P"
    assert parsed[0]["shares"] == pytest.approx(1000.0)
    assert parsed[1]["transactionCode"] == "S"
    assert parsed[1]["shares"] == pytest.approx(250.0)

    with pytest.raises(ValueError, match="Unsafe|DOCTYPE|ENTITY|unsafe"):
        insider_activity.parse_form4_xml("<!DOCTYPE foo><ownershipDocument/>")


def test_summarize_form4_transactions_windows_and_cluster_buy() -> None:
    txs = [
        {
            "reporterName": "Alice",
            "transactionDate": "2026-11-01",
            "transactionCode": "P",
            "shares": 500,
        },
        {
            "reporterName": "Bob",
            "transactionDate": "2026-11-15",
            "transactionCode": "P",
            "shares": 300,
        },
        {
            "reporterName": "Carol",
            "transactionDate": "2026-04-01",
            "transactionCode": "S",
            "shares": 200,
        },
        {
            "reporterName": "Old",
            "transactionDate": "2024-01-01",
            "transactionCode": "P",
            "shares": 9999,
        },
    ]
    summary = insider_activity.summarize_form4_transactions(txs, as_of=date(2026, 12, 14))
    assert summary["buys90d"] == 2
    assert summary["sells90d"] == 0
    assert summary["netShares90d"] == pytest.approx(800.0)
    assert summary["clusterBuys90d"] == 2
    assert summary["clusterBuySignal"] is True
    assert summary["buys365d"] == 2
    assert summary["sells365d"] == 1
    assert summary["netShares365d"] == pytest.approx(600.0)


def test_fetch_insider_activity_fail_open_without_ua(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(SEC_USER_AGENT_ENV, raising=False)
    assert insider_activity.fetch_insider_activity("NVDA") is None
    assert insider_activity.fetch_insider_activity("VT") is None

    rc = insider_activity.main(["--ticker", "nvda", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "NVDA"
    assert payload["available"] is False


def test_parse_form144_xml_handles_namespace_dates_and_xxe() -> None:
    xml_doc = """<?xml version="1.0" encoding="UTF-8"?>
    <edgarSubmission xmlns="http://www.sec.gov/edgar/ownership">
      <formData>
        <issuerInfo>
          <nameOfPersonForWhoseAccountTheSecuritiesAreToBeSold>Walnut Street Investment, Ltd.</nameOfPersonForWhoseAccountTheSecuritiesAreToBeSold>
          <relationshipsToIssuer><relationshipToIssuer>10% Stockholder</relationshipToIssuer></relationshipsToIssuer>
        </issuerInfo>
        <securitiesInformation>
          <noOfUnitsSold>950000</noOfUnitsSold>
          <aggregateMarketValue>83087000.00</aggregateMarketValue>
          <approxSaleDate>12/11/2026</approxSaleDate>
        </securitiesInformation>
        <noticeSignature><noticeDate>12/11/2026</noticeDate></noticeSignature>
      </formData>
    </edgarSubmission>
    """
    parsed = insider_activity.parse_form144_xml(xml_doc)
    assert len(parsed) == 1
    assert parsed[0]["reporterName"] == "Walnut Street Investment, Ltd."
    assert parsed[0]["relationship"] == "10% Stockholder"
    assert parsed[0]["noticeDate"] == "2026-12-11"
    assert parsed[0]["shares"] == pytest.approx(950000.0)
    assert parsed[0]["marketValue"] == pytest.approx(83087000.0)

    with pytest.raises(ValueError, match="Unsafe|DOCTYPE|ENTITY|unsafe"):
        insider_activity.parse_form144_xml("<!DOCTYPE foo><edgarSubmission/>")


def test_summarize_tracks_form144_separately_from_form4() -> None:
    txs = [
        {
            "reporterName": "Director A",
            "transactionDate": "2026-11-15",
            "transactionCode": "S",
            "shares": 1000,
        }
    ]
    notices = [
        {"noticeDate": "2026-12-11", "shares": 950000, "marketValue": 83087000.0},
        {"noticeDate": "2026-03-30", "shares": 2000, "marketValue": 200000.0},
        {"noticeDate": "2024-01-01", "shares": 50000, "marketValue": 4000000.0},
    ]
    summary = insider_activity.summarize_form4_transactions(
        txs, as_of=date(2026, 12, 21), form144_notices=notices
    )
    assert summary["sells90d"] == 1
    assert summary["netShares90d"] == pytest.approx(-1000.0)
    assert summary["form144Count90d"] == 1
    assert summary["form144Shares90d"] == pytest.approx(950000.0)
    assert summary["form144Value90d"] == pytest.approx(83087000.0)
    assert summary["form144Count365d"] == 2
    assert summary["form144Shares365d"] == pytest.approx(952000.0)
    assert summary["form144Value365d"] == pytest.approx(83287000.0)

    md = insider_activity.format_markdown("PDD", summary)
    assert "Form 144 notices" in md
    assert "950,000" in md


def test_plan_footnotes_only_exclude_linked_transactions() -> None:
    xml = _sample_form4_xml(
        "Director",
        [
            ("2026-11-10", "P", 150, 10),
            ("2026-11-11", "S", 1000, 15),
            ("2026-11-12", "P", 200, 12),
        ],
    )
    xml = xml.replace("</transactionShares>", '<footnoteId id="F1"/></transactionShares>', 1)
    xml = xml.replace(
        "</nonDerivativeTransaction>",
        '<postTransactionAmounts><sharesOwnedFollowingTransaction><footnoteId id="F2"/></sharesOwnedFollowingTransaction></postTransactionAmounts></nonDerivativeTransaction>',
    )
    xml = xml.replace(
        "</ownershipDocument>",
        """
        <footnotes>
          <footnote id="F1">Acquired via the Employee Stock Purchase Plan.</footnote>
          <footnote id="F2">Total includes prior ESPP holdings.</footnote>
        </footnotes></ownershipDocument>""",
    )
    transactions = insider_activity.parse_form4_xml(xml)
    assert [(tx["transactionCode"], tx["shares"]) for tx in transactions] == [
        ("S", 1000),
        ("P", 200),
    ]


def test_cluster_counts_known_owners_once_across_name_changes() -> None:
    rows = []
    for name, cik in (("A", "000010"), ("A Director", "10"), ("", ""), ("Unknown", "")):
        xml = _sample_form4_xml(name, [("2026-12-01", "P", 1, 15)])
        xml = xml.replace("<rptOwnerName>", f"<rptOwnerCik>{cik}</rptOwnerCik><rptOwnerName>")
        rows.extend(insider_activity.parse_form4_xml(xml))
    summary = insider_activity.summarize_form4_transactions(rows, as_of=date(2026, 12, 20))
    assert summary["buys90d"] == 4
    assert summary["clusterBuys90d"] == 1
    assert not summary["clusterBuySignal"]


def _index(forms):
    return dict(
        form=forms,
        filingDate=["2026-12-02"] * len(forms),
        accessionNumber=[f"0001-{i:06d}" for i in range(len(forms))],
        primaryDocument=[f"xslF345X05/entry{i}.xml" for i in range(len(forms))],
    )


@pytest.fixture
def submissions(monkeypatch, tmp_path):
    class Download:
        def __init__(self):
            self.index = {"recent": _index(["4"]), "files": []}
            self.history = {}
            self.requests = []
            self.broken = None
            self.closed = False

        def normalize_ticker(self, ticker):
            return ticker

        async def resolve_company(self, ticker):
            return 1, "Sample", "0000000001"

        async def fetch_submissions(self, cik):
            return {"filings": self.index}

        async def fetch_json(self, url):
            assert url == "https://data.sec.gov/submissions/CIK0000000001-submissions-001.json"
            return self.history

        async def fetch_file_bytes(self, url):
            i = int(url.split("entry")[-1].split(".")[0])
            assert url == f"https://www.sec.gov/Archives/edgar/data/1/0001{i:06d}/entry{i}.xml"
            self.requests.append(i)
            if i == self.broken:
                raise OSError("Interrupted window")
            if i < len(self.index["recent"]["form"]) and self.index["recent"]["form"][i] == "144":
                return (
                    b"<edgarSubmission><formData><securitiesInformation>"
                    b"<noOfUnitsSold>3</noOfUnitsSold>"
                    b"</securitiesInformation></formData></edgarSubmission>"
                )
            return _sample_form4_xml(str(i), [("2026-12-01", "P", 2, 15)]).encode()

        async def close(self):
            self.closed = True

        def scan(self):
            return insider_activity.fetch_insider_activity(
                "ABC", workspace=tmp_path, as_of=date(2026, 12, 10)
            )

    client = Download()
    monkeypatch.setattr(insider_activity, "SecDownloader", lambda _: client)
    monkeypatch.setenv(SEC_USER_AGENT_ENV, "fixture")
    return client


@pytest.mark.parametrize("trades,notices", [(25, 15), (26, 0), (0, 16), (322, 69)])
def test_complete_window_includes_high_volume_issuers(submissions, trades, notices):
    submissions.index["recent"] = _index(["4"] * trades + ["144"] * notices)
    result = submissions.scan()
    assert result and result["complete"] and submissions.closed
    assert submissions.requests == list(range(trades + notices))
    assert result["buys365d"] == result["buys90d"] == trades
    assert result["netShares365d"] == 2 * trades
    assert result["form144Count365d"] == notices
    assert result["form144Shares365d"] == 3 * notices


@pytest.mark.parametrize("failure", [None, 41])
def test_guarded_report_requires_the_last_filing(submissions, failure):
    from scripts.analysis import risk_alerts, valuation_freshness

    submissions.index["recent"] = _index(["4"] * 26 + ["144"] * 16)
    submissions.broken = failure
    day = date(2026, 12, 10)
    cfg = {
        "symbol": "ABC",
        "market": {"insiderActivity": {"clusterBuySignal": True}},
        "refresh": {"issues": ["other review"], "lastSuccess": {}, "observedAt": day.isoformat()},
    }
    summary = submissions.scan()
    assert submissions.closed and submissions.requests[-1] == 41
    if summary:
        cfg["market"]["insiderActivity"] = summary
    valuation_freshness.filings(cfg, None, summary, day)
    alerts = risk_alerts.review_alerts({"ABC": cfg}, {})
    body = risk_alerts.render_issue_body(alerts, day.isoformat())
    assert "INPUT_REVIEW:ABC" in body and "other review" in body
    assert ("insider coverage incomplete" in body) == (failure is not None)
    assert ("insiderActivity" in cfg["market"]) == (failure is None)
    assert ("insiderActivity" in cfg["refresh"]["lastSuccess"]) == (failure is None)


def _archive():
    return {
        "name": "CIK0000000001-submissions-001.json",
        "filingFrom": "2025-12-08",
        "filingTo": "2026-12-02",
        "filingCount": 3,
    }


def test_history_covers_inclusive_cutoff_and_deduplicates_across_pages(submissions):
    submissions.index["files"] = [
        dict(_archive(), name="old.json", filingTo="2025-12-09"),
        _archive(),
    ]
    submissions.index["recent"] = _index(["4", "8-K", "4"])
    submissions.index["recent"]["filingDate"][2] = "2026-12-11"
    submissions.history = _index(["4"] * 3)
    submissions.history["accessionNumber"][0] = "0001000000"
    submissions.history["filingDate"] = ["2026-12-02", "2025-12-10", "2025-12-09"]
    result = submissions.scan()
    assert result and result["complete"] and result["buys365d"] == 2
    assert submissions.requests == [0, 1]


@pytest.mark.parametrize(
    "invalid",
    [
        {"name": "../outside.json"},
        {"name": "CIK0000000002-submissions-001.json"},
        {"filingCount": 4},
        {"filingTo": "undated"},
    ],
)
def test_invalid_archive_keeps_coverage_incomplete(submissions, invalid):
    submissions.index["files"] = [dict(_archive(), **invalid)]
    submissions.history = _index(["4"] * 3)
    assert submissions.scan() is None and submissions.closed


@pytest.mark.parametrize(
    "field,value",
    [
        ("accessionNumber", ""),
        ("primaryDocument", "bad/../../file.xml"),
        ("filingDate", "undated"),
        ("form", None),
    ],
)
def test_unusable_metadata_cannot_hide_a_missing_filing(submissions, field, value):
    submissions.index["recent"][field][0] = value
    assert submissions.scan() is None and not submissions.requests


@pytest.mark.parametrize(
    "form,content",
    [
        ("4", b""),
        ("4", b"<html/>"),
        ("144", b"<ownershipDocument/>"),
        ("144", b"<edgarSubmission/>"),
    ],
)
def test_wrong_document_is_not_empty_coverage(submissions, form, content):
    submissions.index["recent"] = _index([form])

    async def unavailable(url):
        return content

    submissions.fetch_file_bytes = unavailable
    assert submissions.scan() is None and submissions.closed


@pytest.mark.parametrize("conflict", [False, True])
def test_duplicate_accessions_are_fetched_once_or_rejected(submissions, conflict):
    page = _index(["4", "4"])
    page["accessionNumber"][1] = page["accessionNumber"][0].replace("-", "")
    if not conflict:
        page["primaryDocument"][1] = page["primaryDocument"][0]
    submissions.index["recent"] = page
    result = submissions.scan()
    if conflict:
        assert result is None and not submissions.requests
    else:
        assert result and result["buys365d"] == 1 and submissions.requests == [0]


def test_reversed_filing_interval_fails_closed(submissions):
    submissions.index["files"] = [dict(_archive(), filingFrom="2026-12-03")]
    assert submissions.scan() is None and not submissions.requests
