"""Outcome-only proposals must preserve every other byte of financial inputs."""

import hashlib
import json

import pytest

from scripts.agents import outcome_review as guard


def fixture():
    prediction = dict(
        id="revenue",
        claim="FY22 revenue > USD 5M",
        probability=0.8,
        registered_date="2022-01-01",
        target_date="2022-12-31",
        resolved=False,
        outcome=None,
    )
    data = dict(symbol="GOOG", predictions=[prediction], position={"cap": 1})
    return data, dict(
        outcome=True,
        outcome_available_date="2023-01-02",
        resolved_date="2023-01-03",
        outcome_source="https://www.sec.gov/Archives/edgar/data/1652044/000000000000000001/file.htm",
        outcome_source_sha256=hashlib.sha256(b"fixture").hexdigest(),
        outcome_observation="FY22 revenue USD 6M, consolidated income statement",
    )


def test_settlement():
    src, answer = fixture()
    changed = guard.project(src, src, "revenue", answer)
    assert changed["predictions"][0]["resolved"] is True
    assert src["predictions"][0]["resolved"] is False
    assert changed["position"] == src["position"]


def files():
    data, answer = fixture()
    src, output = guard.paths("GOOG")
    base = {
        src: guard.render(data),
        output: guard.render(data),
        guard.TEST: b"PINS: list[str] = []\n",
    }
    return base, guard.build(
        "GOOG", "revenue", dict(reversed(list(answer.items()))), base.__getitem__
    )


def test_rebuild_rejects_unrelated_changes():
    base, changed = files()
    assert guard.valid_delta("GOOG", base.__getitem__, changed)
    for path in changed:
        tampered = dict(changed)
        tampered[path] = (
            changed[path].replace(b'"cap": 1', b'"cap": 2')
            if path != guard.TEST
            else changed[path] + b"print(0)"
        )
        assert not guard.valid_delta("GOOG", base.__getitem__, tampered)


@pytest.mark.parametrize(
    "patch",
    [
        {"outcome": 1},
        {"outcome_source_sha256": "no digest"},
        {"outcome_source": "https://www.sec.gov.evil.example/a"},
        {"resolved_date": "2022-12-30"},
        {"resolved_date": "2999-01-01"},
        {"outcome_available_date": "2022-01-01"},
        {"outcome_observation": ""},
        {"probability": 1},
    ],
)
def test_invalid_answer(patch):
    data, answer = fixture()
    with pytest.raises(ValueError):
        guard.project(data, data, "revenue", answer | patch)


def test_duplicate_and_closed_claims():
    data, answer = fixture()
    closed = guard.project(data, data, "revenue", answer)
    for doc in (closed, dict(data, predictions=data["predictions"] * 2)):
        with pytest.raises(ValueError):
            guard.project(doc, doc, "revenue", answer)


def test_github_trees(monkeypatch):
    import base64

    base, changed = files()
    a, b = "a" * 40, "b" * 40
    replies = {"commits/" + b: dict(parents=[{"sha": a}])}
    for sha, docs in [(a, base), (b, changed)]:
        rows = []
        for n, (name, raw) in enumerate(docs.items()):
            oid = sha + str(n)
            rows.append(dict(path=name, mode="100644", sha=oid, type="blob"))
            replies["blobs/" + oid] = dict(content=base64.b64encode(raw).decode())
        replies["trees/" + sha + "?recursive=1"] = dict(tree=rows, truncated=False)

    def fake(args):
        assert args[:2] == ["gh", "api"]
        return json.dumps(replies[args[2].split("/git/")[1]])

    monkeypatch.setattr(guard.subprocess, "check_output", fake)
    assert guard.eligible(set(base), a, b)
    tree = replies["trees/" + b + "?recursive=1"]
    tree["truncated"] = True
    assert not guard.eligible(set(base), a, b)
    tree["truncated"] = False
    rows.append(dict(rows[0], path="other"))
    assert not guard.eligible(set(base), a, b)
    rows.pop()
    rows[0]["mode"] = "120000"
    assert not guard.eligible(set(base), a, b)
    replies["commits/" + b]["parents"] = []
    assert not guard.eligible(set(base), a, b)
    assert not guard.eligible(set(base), a, "bad")
    assert not guard.eligible({guard.TEST, "foo", "bar"}, a, b)


def test_cli(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    monkeypatch.chdir(tmp_path)
    original, changed = files()
    for name, content in original.items():
        Path(name).parent.mkdir(parents=True, exist_ok=True)
        Path(name).write_bytes(content)
    answer = fixture()[1]
    answer.pop("outcome_source_sha256")
    Path("answer").write_text(json.dumps(answer))
    Path("document").write_bytes(b"fixture")
    monkeypatch.setattr(sys, "argv", ["guard", "GOOG", "revenue", "answer", "document"])
    guard.main()
    assert {p: Path(p).read_bytes() for p in changed} == changed
    Path("document").write_bytes(b"")
    with pytest.raises(ValueError, match="primary document"):
        guard.main()


def test_mandatory_human_approval_is_preserved(monkeypatch, capsys):
    from scripts.agents import release

    monkeypatch.setattr(release, "outcome_eligible", lambda *_: True)
    monkeypatch.setattr(release, "approved", lambda *_: False)
    release.report([guard.TEST], "head", None, "base")
    assert "evidence" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        release.report([guard.TEST], "head", 1, "base")


def test_noncanonical_projection():
    base, changed = files()
    base["data/analysis/GOOG.json"] += b" "
    with pytest.raises(ValueError, match="projection format"):
        guard.valid_delta("GOOG", base.__getitem__, changed)


@pytest.mark.parametrize(
    ("ticker", "url"),
    [
        (
            "GOOG",
            "https://abc.xyz/files/doc_financials/2026/q3/2026q3-alphabet-earnings-release.pdf",
        ),
        ("GOOG", "https://s206.q4cdn.com/479360582/files/doc_financials/2026/q3/results.pdf"),
        (
            "TSM",
            "https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/abcdef/3Q26%20ManagementReport.pdf",
        ),
        (
            "PDD",
            "https://investor.pddholdings.com/news-releases/news-release-details/pdd-holdings-announces-third-quarter-2026-unaudited-financial",
        ),
        (
            "AEHR",
            "https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-financial-results/",
        ),
        (
            "VT",
            "https://workplace.vanguard.com/assets/corp/fund_communications/pdf_publish/us-products/fact-sheet/F3141.pdf",
        ),
        (
            "NVDA",
            "https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-first-quarter-fiscal-2027",
        ),
        ("GOOG", "https://www.ftc.gov/news-events/news/press-releases/2026/12/ftc-decision"),
        ("PDD", "https://digital-strategy.ec.europa.eu/en/news/commission-decision"),
        ("ANET", "https://www.bls.gov/news.release/archives/cpi_12102026.htm"),
    ],
)
def test_primary_publications(ticker, url):
    assert guard.primary_source(ticker, url)


def test_issuer_hosted_document_ids():
    root = "https://celestica.gcs-web.com/static-files/"
    assert guard.primary_source("CLS", root + "eae1cdfa-c5fe-40df-84d4-fa8f145491aa")
    assert not guard.primary_source("CLS", root + "-" * 36)
    assert not guard.primary_source("GOOG", root + "eae1cdfa-c5fe-40df-84d4-fa8f145491aa")


@pytest.mark.parametrize(
    "bad",
    [
        "https://abc.xyz.evil.example/files/doc_financials/release.pdf",
        "https://abc.xyz@evil.example/files/doc_financials/release.pdf",
        "https://abc.xyz:8443/files/doc_financials/release.pdf",
        "http://abc.xyz/files/doc_financials/release.pdf",
        "https://abc.xyz/files/doc_financials/../press.pdf",
        "https://abc.xyz/files/doc_financials/%2e%2e/press.pdf",
        "https://abc.xyz/files/doc_financials/release.pdf?url=https://example.org",
        "https://abc.xyz/files/doc_financials/",
        "https://s206.q4cdn.com/000000000/files/doc_financials/2026/q3/results.pdf",
        "https://investor.pddholdings.com/news-releases/news-release-details/results",
        "https://www.sec.gov/Archives/edgar/data/1737806/000000000000000001/file.htm",
        "https://finance.yahoo.com/news/results",
        "https://www.bls.gov/news.release/cpi.nr0.htm",
    ],
)
def test_wrong_authority_or_ambiguous_url(bad):
    data, answer = fixture()
    data["symbol"] = "GOOG"
    with pytest.raises(ValueError):
        guard.project(data, data, "revenue", dict(answer, outcome_source=bad))


def test_issuer_release_roundtrip_binds_reviewed_document():
    data, answer = fixture()
    answer["outcome_source"] = "https://abc.xyz/files/doc_financials/2022/q4/release.pdf"
    src, out = guard.paths("GOOG")
    base = {src: guard.render(data), out: guard.render(data), guard.TEST: b"PINS: list[str] = []\n"}
    proposal = guard.build("GOOG", "revenue", answer, base.__getitem__)
    assert guard.valid_delta("GOOG", base.__getitem__, proposal)
    changed = proposal[out].replace(answer["outcome_source_sha256"].encode(), b"0" * 64)
    assert not guard.valid_delta("GOOG", base.__getitem__, proposal | {out: changed})
