"""Private source review, dual-engine replay and exact tree enrollment."""

import json
import sys
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest

from scripts.agents import financial_clearance as local
from scripts.agents import financial_review as gate
from scripts.agents import research_handoff, review

URL = "https://www.sec.gov/Archives/edgar/data/810136/000081013626000013/plab-20261222.htm"
DAY = date(2026, 12, 31)
NOTE = dict(url=URL, reviewed_date="2026-12-30", note="Repurchases were authorized only")
CFG = dict(
    symbol="PLAB",
    reviewed_filings=[],
    market=dict(eps=2.09),
    model=dict(preferences=dict(overrides=dict(eps=1.75), researchHold=True)),
)


def write(path, text):
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def commit():
    gate.git("add", ".")
    gate.git("commit", "-qm", "fixture")
    return gate.git("rev-parse", "HEAD").strip()


@pytest.fixture
def draft(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    git = gate.git
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.org")
    for p in gate.paths("PLAB"):
        write(p, json.dumps(CFG))
    for p in gate.TESTS.values():
        write(p, "import json\n")
    for p in (
        "data/fund_data.json",
        "data/holdings_details.json",
        "docs/thesis/PLAB.md",
        "valuation/evidence/PLAB.jsonl",
    ):
        write(p, "{}\n")
    commit()
    git("switch", "-qc", "topic")
    for p in gate.paths("PLAB"):
        write(p, json.dumps(dict(CFG, reviewed_filings=[dict(NOTE, reviewed_date="2024-01-01")])))
    write("docs/thesis/PLAB.md", "{}\n- New disclosure [filing](" + URL + ")\n")
    test = gate.TESTS["filing"]
    write(test, "import json\n\ndef test_added():\n    assert 1\n")
    head = commit()
    git("switch", "-q", "main")
    write("readme", "another change")
    base = commit()
    changed = set(git("diff", "--name-only", head + "^", head).splitlines())
    return base, head, changed


def test_owner_receipt(draft, monkeypatch, capsys):
    base, head, changed = draft
    record = dict(
        base=base,
        head=head,
        author="coordinator",
        reviewer="reader",
        decision="evidence-only",
        frozenInputs="digest",
        reviews=dict(
            PLAB=dict(
                requests=["forecast"],
                sources=[URL],
                finding="Authorization only",
                contrary="No completed buyback",
                reopen="Cash statement changes",
            )
        ),
    )
    request = dict(configs=[dict(CFG, eventForecast={"branch": 1})])
    monkeypatch.setattr(local, "capture", lambda *_: (request, dict(frozenInputs="digest")))
    seen = []

    def evaluate(_, req):
        seen.append(req)
        return dict(PLAB=dict(board=dict(hold=True)))

    monkeypatch.setattr(local, "evaluate", evaluate)
    monkeypatch.setattr(research_handoff, "check_projection", lambda *_: None)
    monkeypatch.setattr(
        research_handoff,
        "diagnostic",
        lambda *_: dict(ticker="PLAB", requests=["forecast"], failures=[]),
    )
    path = Path.cwd().parent / "receipt"
    path.write_text(json.dumps(record))
    monkeypatch.setattr(sys, "argv", ["verify", base, head, str(path)])
    local.main()
    body = capsys.readouterr().out.strip()
    assert URL not in body and gate.eligible(body, changed, base, head)
    assert not seen[0]["configs"][0]["reviewed_filings"]
    assert seen[1]["configs"][0]["reviewed_filings"] and seen[1]["configs"][0]["eventForecast"]
    assert not gate.eligible(body, changed, base, "f" * 40)
    assert not gate.eligible(body, changed, "f" * 40, head)
    assert not gate.eligible(body + "\n" + body, changed, base, head)
    assert not gate.eligible(body, changed | {"other"}, base, head)
    assert not gate.eligible(body.replace(body.split()[5], "0" * 40), changed, base, head)
    wrong = deepcopy(record)
    wrong["reviews"]["PLAB"]["sources"] = [URL + "x"]
    with pytest.raises(ValueError):
        local.clearance(base, head, json.dumps(wrong).encode())
    monkeypatch.setattr(local, "differences", lambda *_: {"PLAB": "changed"})
    with pytest.raises(ValueError):
        local.clearance(base, head, path.read_bytes())
    for bad in [
        dict(base="other"),
        dict(reviewer="COORDINATOR "),
        dict(author="  "),
        dict(reviews={}),
        dict(decision="trade"),
    ]:
        with pytest.raises(ValueError):
            local.clearance(base, head, json.dumps(record | bad).encode())


def test_projection_forbids_any_other_change():
    old = json.dumps(CFG)
    for change in [
        dict(hold=False),
        dict(model={}),
        dict(reviewed_filings=[dict(NOTE, url=URL.replace("810136/", "1/"))]),
        dict(reviewed_filings=[dict(NOTE, reviewed_date="2027-01-01")]),
        dict(reviewed_filings=[NOTE, NOTE]),
    ]:
        with pytest.raises(ValueError):
            gate.projection(
                "PLAB", "filing", old, json.dumps(dict(CFG, reviewed_filings=[NOTE]) | change), DAY
            )
    cfg = deepcopy(CFG)
    entries = [dict(delta=-0.34, source=URL, basis="Exclude interest", available=str(DAY))]
    cfg["model"]["preferences"]["overrides"]["epsBridge"] = entries
    assert gate.projection("PLAB", "bridge", old, json.dumps(cfg), DAY)
    for change in [
        dict(delta=True),
        dict(delta=-0.33),
        dict(available="2027-01-01"),
        dict(source="http://example.com"),
    ]:
        entries[0].update(change)
        with pytest.raises(ValueError):
            gate.projection("PLAB", "bridge", old, json.dumps(cfg), DAY)
        entries[0].update(delta=-0.34, available=str(DAY))
    with pytest.raises(ValueError):
        gate.projection("PLAB", "filing", old, '{"a":true,"a":1}', DAY)


def test_neutral_expiring_review():
    row = dict(
        direction="neutral",
        strength=0.0,
        artifact_path="docs/thesis/PLAB.md",
        valid_from=str(DAY),
        valid_to=None,
        researchCheck="ownership and dilution",
        result="PASS",
        date=str(DAY),
        reviewBy="2027-01-30",
        confirm_confidence=0.8,
        claim="Conditional only",
        source_url=URL,
    )

    def check(**kw):
        gate.ownership("PLAB", "{}\n", "{}\n" + json.dumps(row | kw), DAY)

    check()
    for bad in [
        dict(direction="positive"),
        dict(strength=True),
        dict(reviewBy=str(DAY)),
        dict(reviewBy="2027-01-31"),
        dict(result="FAIL"),
        dict(researchCheck="branch odds"),
        dict(weight=1),
    ]:
        with pytest.raises(ValueError):
            check(**bad)


def test_history():
    data = dict(
        symbol="PLAB",
        ipoYear=2024,
        ipoDate="2024-02-01",
        fiscalEndMonth=1,
        source="Annual reports",
        ipoSource=URL,
        prices="https://query1.finance.yahoo.com/v8/finance/chart/PLAB?interval=1d&period1=1&period2=2&events=splits",
        notes=["Loss years count only for coverage."],
        annual=[
            dict(
                year=y,
                fiscalEnd=f"{y}-01-31",
                closeDate=f"{y}-01-30",
                close=2,
                dilutedEps=-1,
                filing=URL,
            )
            for y in (2025, 2026)
        ],
    )
    gate.archive("PLAB", json.dumps(data), DAY)
    for bad_meta in [
        dict(annual=data["annual"][:-1]),
        dict(annual=data["annual"][1:]),
        dict(fiscalEndMonth=3),
    ]:
        with pytest.raises(ValueError):
            gate.archive("PLAB", json.dumps(data | bad_meta), DAY)
    for bad in [
        dict(close=0),
        dict(dilutedEps=True),
        dict(year=2025),
        dict(closeDate="2026-02-01"),
        dict(price=1),
    ]:
        copy = deepcopy(data)
        copy["annual"][-1].update(bad)
        with pytest.raises(ValueError):
            gate.archive("PLAB", json.dumps(copy), DAY)


def test_allowlist(draft, monkeypatch):
    base, head, changed = draft
    assert all(
        not review.nonvisual(f"scripts/agents/{module}.py")
        for module in ("financial_review", "financial_clearance")
    )
    for extra in ("pass", "def test_bad(): pass", "def test_x(): assert 1\nx=1"):
        with pytest.raises(ValueError):
            gate.regression("filing", "old\n", "old\n" + extra)
    with pytest.raises(ValueError):
        gate.thesis("PLAB", "- Keep hold in place", "- Reviewed " + URL, URL)
    with pytest.raises(ValueError):
        gate.preview("main", head, changed)
    for kind in ("ownership", "history"):
        file = (
            "valuation/evidence/PLAB.jsonl"
            if kind == "ownership"
            else "valuation/pe-history/PLAB.json"
        )
        test = gate.TESTS[kind]
        write(file, "new")
        write(test, "import json\n\ndef test_new():\n    assert 2\n")
        tree = commit()
        monkeypatch.setattr(
            gate, "ownership" if kind == "ownership" else "archive", lambda *_: None
        )
        assert gate.validate(base, tree, {file, test}, DAY) == {"PLAB"}
        base = tree


def test_distinct_sources_and_repeated_actions_fetch(draft, monkeypatch):
    base, head, changed = draft
    old = URL.replace("/810136/", "/1058057/")
    prices = "https://example.com/prices"
    data = {"ipoSource": URL, "prices": prices, "annual": [dict(filing=old)]}
    monkeypatch.setattr(
        local, "git", lambda *_: json.dumps(data).replace(old, old.replace("/", r"\/"))
    )
    assert local.sources(base, head, "MRVL", {gate.TESTS["history"]}) == sorted([URL, old, prices])
    monkeypatch.setattr(local, "git", lambda *_: json.dumps(dict(source_url=URL)))
    assert local.sources(base, head, "MRVL", {gate.TESTS["ownership"]}) == [URL]
    ov = dict(epsBridge=[dict(source=URL), dict(source=old)])
    monkeypatch.setattr(
        local, "git", lambda *_: json.dumps(dict(model=dict(preferences=dict(overrides=ov))))
    )
    assert local.sources(base, head, "MRVL", {gate.TESTS["bridge"]}) == sorted([URL, old])
    calls = []
    original = gate.git

    def fake(*argv):
        if argv[0] == "fetch":
            calls.append(argv)
            return ""
        if argv[-1] == "--is-shallow-repository":
            return "false" if calls else "true"
        return original(*argv)

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(gate, "git", fake)
    gate.preview(base, head, changed)
    gate.preview(base, head, changed)
    assert len(calls) == 2 and "--unshallow" in calls[0] and "--unshallow" not in calls[1]


def test_guidance_citations_require_identical_projected_deltas(draft):
    base, _, _ = draft
    cfg = dict(CFG, guidance_history=[dict(period="Q", low=10, high=11, sourceUrl=URL)])
    for path in gate.paths("PLAB"):
        write(path, json.dumps(cfg))
    base = commit()
    gate.git("switch", "-qc", "citations")
    corrected = URL.replace("3626000013", "3626000014")
    assert corrected != URL
    updated = deepcopy(cfg)
    updated["guidance_history"][0]["sourceUrl"] = corrected
    for path in gate.paths("PLAB"):
        write(path, json.dumps(updated))
    test = "tests/python/test_guidance_calibration.py"
    write(test, "import json\n\ndef test_links():\n    assert 1\n")
    head = commit()
    gate.git("switch", "-q", "main")
    changed = set(gate.paths("PLAB")) | {test}
    tree = gate.preview(base, head, changed)
    assert local.sources(base, tree, "PLAB", changed) == [corrected]
    for patch in [
        dict(low=9),
        dict(sourceUrl=URL),
        dict(sourceUrl="https://example.org"),
        dict(sourceUrl="https://www.bls.gov/news.release/archives/test_01012026.htm"),
        dict(sourceUrl=corrected + "#page=0"),
        dict(sourceUrl=corrected.replace("810136/", "1045810/")),
    ]:
        bad = deepcopy(updated)
        bad["guidance_history"][0].update(patch)
        with pytest.raises(ValueError):
            gate.projection("PLAB", "guidance", json.dumps(cfg), json.dumps(bad), DAY)


def test_guidance_page_fragments_are_limited_to_primary_documents():
    before = dict(symbol="TSM", guidance_history=[dict(sourceUrl="old")])
    link = "https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/TSMC%203Q26%20Transcript.pdf#page=4"
    after = dict(symbol="TSM", guidance_history=[dict(sourceUrl=link)])
    assert gate.guidance_links("TSM", before, after) == [(0, "old", link)]
    assert after == before
    with pytest.raises(ValueError):
        gate.guidance_links("TSM", before, dict(symbol="TSM", guidance_history=[]))
