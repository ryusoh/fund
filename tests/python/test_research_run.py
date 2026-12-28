"""Private research, isolated inputs, stale answer rejection and review integrity."""

import json
import sqlite3
from contextlib import closing

import pytest

from scripts.analysis import research_inbox, research_notes, research_run
from scripts.analysis.research_review import objection, review

DRAFT = "# Capacity\nRisk production started.\nVolume is still pending."
ISSUE = dict(heading="Capacity", passage="Volume", remedy="reopen", driver="capacity")
DECISION = dict(
    action="pause",
    conflict=True,
    reason="Risk production only",
    blocker="Missing volume",
    trigger="Issuer discloses volume or revises the date",
)
CHECK = dict(verdict="PASS", objections=[], overviewLines=[3], decision=DECISION)


@pytest.fixture()
def work(tmp_path, monkeypatch, capsys):
    root = tmp_path / "vault"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("FUND_INBOX_DIR", str(root))
    monkeypatch.setattr(
        research_notes,
        "search",
        lambda *a, **kw: [
            dict(path="docs/thesis/ABC.md", raw="prior"),
            dict(path="docs/thesis/XYZ.md", raw="other"),
        ],
    )

    def write(name, data):
        (root / name).write_text(json.dumps(data))

    roles = {}
    for role in research_run.ROLES:
        sources = []
        if role in research_run.ANALYSTS[:4]:
            write(role + ".txt", f"Public evidence for {role}")
            sources.append(
                dict(
                    file=role + ".txt",
                    url="https://example.org/result",
                    published="2026-04-20T16:00:00Z",
                )
            )
        roles[role] = dict(worker=role, version="v1", question="What changed?", sources=sources)
    plan = dict(
        symbol="ABC",
        as_of="2026-04-20",
        cutoff="2026-04-20T16:00:00Z",
        roles=roles,
        revision="a" * 40,
        assignment=dict(commit="a" * 40, scope="issuer/ABC"),
    )
    write(
        "forecast.json",
        dict(
            symbol="ABC", observed=plan["as_of"], paths=dict(agent=[1]), snapshot={"base": "secret"}
        ),
    )

    def invoke(*args, error=""):
        write("plan.json", plan)
        status = research_inbox.main(["work", "plan.json", *args])
        output = capsys.readouterr()
        if error:
            assert status == 2 and error in output.err, output
            return None
        assert status == 0, output
        return json.loads(output.out)

    def packet(role):
        return invoke("packet", role)["packet"]

    def submit(role, text="Checked", error="", **kw):
        value = dict(key=packet(role)["key"], complete=True, text=text)
        value.update(kw)
        write("result.json", value)
        return invoke("submit", role, "result.json", error=error)

    return root, plan, write, invoke, packet, submit


def finish(work):
    root, plan, write, invoke, packet, submit = work
    plan["registration"] = "forecast.json"
    for role in research_run.ANALYSTS:
        submit(role)
    submit("synthesis", DRAFT)
    submit("review", **CHECK)
    return invoke("note")


def test_resume_and_blind_boundary(work):
    root, plan, write, invoke, packet, submit = work
    assert invoke("status")["internal"] == "blocked"
    invoke("packet", "internal", error="waiting")
    submit("alpha", complete=False, error="incomplete")
    assert invoke("status")["alpha"] == "ready"
    submit("alpha")
    alpha = packet("alpha")
    plan["registration"] = "forecast.json"
    assert invoke("status")["internal"] == "blocked"
    submit("downside")
    assert packet("alpha") == alpha and "prior" not in str(alpha)
    assert "inputs" not in packet("downside") and "forecast" not in str(packet("web"))
    internal = packet("internal")
    assert [c["raw"] for c in internal["commitments"]] == ["prior"]
    assert "secret" not in str(internal)
    submit("internal")
    submit("web")
    status = invoke("status")
    assert status["filings"] == "ready" and status["synthesis"] == "blocked"
    assert invoke("packet", "web")["saved"]["text"] == "Checked"
    submit("filings")
    assert set(packet("synthesis")["inputs"]) == set(research_run.ANALYSTS)
    submit("synthesis", DRAFT)
    assert set(packet("review")["inputs"]) == {"synthesis"}
    note = submit("review", **CHECK)
    assert note["overview"] == ["Volume is still pending."]
    assert note["decision"]["tentative"] and note["decision"]["action"] == "pause"
    assert invoke("note") == invoke("note")
    assert not (root / "research.sqlite").exists()

    old = packet("web")["key"]
    write("web.txt", "corrected evidence")
    state = invoke("status")
    assert state["web"] == "ready" and state["alpha"] == "complete"
    assert state["synthesis"] == state["review"] == "blocked"
    submit("web", key=old, error="Stale")
    submit("web")
    assert invoke("status")["synthesis"] == "ready"
    invoke("note", error="Complete independent")
    plan["roles"]["web"]["version"] = "v2"
    assert invoke("status")["web"] == "ready"
    plan["cutoff"] = "2026-04-20T16:01:00Z"
    assert invoke("status")["alpha"] == "ready"


def test_generated_note_requires_live_assignment_and_review(work):
    root, plan, write, invoke, packet, submit = work
    report = finish(work)
    name = report["evidence"]
    note = root / name
    args = plan["assignment"]
    journal = root / "research.sqlite"
    journal.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(journal)) as db, db:
        db.execute("CREATE TABLE tasks (revision TEXT,scope TEXT,done INTEGER,payload TEXT)")
        db.execute(
            "INSERT INTO tasks VALUES (?,?,0,?)",
            (args["commit"], args["scope"], json.dumps(dict(kind="source_review", ticker="ABC"))),
        )
    research_inbox.record(journal, **args, outcome="WAITING_FOR_EVIDENCE", evidence=name)
    with pytest.raises(ValueError, match="Foreign"):
        research_run.validate_receipt(note, **args, ticker="XYZ")
    orig = note.read_text()
    note.write_text(orig.replace("Risk production only", "changed"))
    with pytest.raises(ValueError, match="Stale"):
        research_run.validate_receipt(note, **args, ticker="ABC")
    invoke("note", error="Conflicting evidence")
    note.write_text(orig)
    (root / "review.json").write_text(orig)
    write("alpha.txt", "new")
    with pytest.raises(ValueError, match="Renamed"):
        research_inbox.record(
            journal, **args, outcome="RESEARCHED_NO_CHANGE", evidence="review.json"
        )
    with pytest.raises(ValueError, match="independent review"):
        research_inbox.record(journal, **args, outcome="RESEARCHED_NO_CHANGE", evidence=name)


def test_corrections_require_independent_recheck(work):
    root, plan, write, invoke, packet, submit = work
    finish(work)
    blocked = submit("review", objections=[ISSUE, dict(ISSUE, passage="Missing")])
    assert blocked["repairs"][0]["line"] == 3 and "blocked" in blocked["repairs"][1]
    assert invoke("status")["review"] == "changes_requested"
    invoke("note", error="Unresolved")
    submit("review", error="Revise", **CHECK)
    old = packet("review")["key"]
    submit("synthesis", DRAFT, updated="today")
    assert invoke("status")["review"] == "changes_requested"
    submit("review", error="Revise", **CHECK)
    submit("synthesis", DRAFT.replace("pending", "unverified"))
    assert invoke("status")["review"] == "ready"
    submit("review", error="Stale", key=old, **CHECK)
    submit("review", **CHECK)
    assert invoke("note")["overview"] == ["Volume is still unverified."]


def test_warn_only_when_full_results_repeat(work):
    root, plan, write, invoke, packet, submit = work

    def observe(text, role="web", **kwargs):
        write(
            "call.json",
            dict(
                key=packet(role)["key"],
                tool="read",
                arguments={"id": 5},
                result={"text": text},
                **kwargs,
            ),
        )
        return invoke("observe", role, "call.json")["warning"]

    assert not observe("one") and not observe("two")
    assert observe("two") and observe("two")
    assert not observe("two", role="alpha")
    assert not observe("two", pending=True)
    write("web.txt", "new source")
    assert not observe("two")
    submit("web")
    assert invoke("status")["web"] == "complete"


def test_reject_mixed_or_untrusted_inputs(work):
    root, plan, write, invoke, packet, submit = work
    spec = plan["roles"]["web"]
    spec["worker"] = " ALPHA "
    invoke("status", error="Independent")
    spec["worker"] = "web"
    spec["sources"][0]["published"] = "2026-04-20T16:00:01Z"
    invoke("status", error="after cutoff")
    spec["sources"][0]["published"] = "2026-04-20"
    invoke("status", error="UTC")
    spec["sources"][0]["published"] = "2026-04-19T16:00:00Z"
    plan["registration"] = "forecast.json"
    spec["sources"][0]["file"] = "forecast.json"
    invoke("status", error="Separate forecast")
    spec["sources"][0]["file"] = "../web.txt"
    invoke("status", error="private filename")
    spec["sources"][0]["file"] = "link.txt"
    (root / "link.txt").symlink_to(root / "web.txt")
    invoke("status", error="unsafe")
    spec["sources"][0]["file"] = "web.txt"
    write("forecast.json", dict(symbol="WRONG"))
    submit("alpha")
    submit("downside")
    invoke("status", error="Wrong forecast")
    del plan["registration"]
    saved = root / ".research" / (packet("web")["key"] + ".json")
    write(str(saved.relative_to(root)), [])
    invoke("status", error="JSON object")
    write(str(saved.relative_to(root)), dict(answer=dict(key="wrong")))
    invoke("status", error="Invalid checkpoint")


def test_objection_resolution_and_decision_validation():
    assert "blocked" in objection(DRAFT + "\nVolume", ISSUE)
    assert "blocked" in objection(DRAFT + " Volume", ISSUE)
    assert objection(DRAFT, dict(ISSUE, remedy="withdraw"))["line"] == 3
    citation = dict(ISSUE, remedy="correct_citation", correction="Page 2")
    assert objection(DRAFT, citation)["original"] == DRAFT.splitlines()[2]
    for bad in [
        dict(CHECK, overviewLines=[4]),
        dict(CHECK, verdict="unknown"),
        dict(CHECK, decision=dict(DECISION, action="buy")),
        dict(CHECK, decision=dict(DECISION, trigger=" ")),
    ]:
        with pytest.raises(ValueError):
            review(DRAFT, bad)


def test_call_evidence_follows_registration_and_observation_cutoff(work, monkeypatch, tmp_path):
    from scripts.earnings_calls.archive import archive, store

    root, plan, write, invoke, packet, submit = work
    monkeypatch.setenv("FUND_CALLS_DIR", str(tmp_path / "calls"))
    plan["earningsCalls"] = dict(through="2026Q1", topic="capacity")
    plan["registration"] = "forecast.json"
    assert "earningsCalls" not in packet("alpha")
    submit("alpha")
    assert invoke("status")["internal"] == "blocked"
    submit("downside")
    with archive(write=True) as db:
        key = store(
            db,
            "ABC",
            "2026Q1",
            "third-party",
            "https://example.org/call",
            b"early",
            [dict(text="Capacity up", speaker="Sam", section="prepared")],
        )
        db.execute("UPDATE calls SET observed=? WHERE id=?", ("2026-04-20T16:00:00+00:00", key))
        db.commit()
        internal = packet("internal")
        evidence = internal["earningsCalls"]["quarters"][-1]
        assert evidence["transcript"]["status"] == "UNVERIFIED"
        assert evidence["excerpts"][0]["quote"] == "Capacity up"
        submit("internal")
        later = store(
            db,
            "ABC",
            "2026Q1",
            "issuer",
            "https://example.org/new",
            b"late",
            [dict(text="Capacity changed", speaker="Sam", section="qa")],
        )
        db.execute("UPDATE calls SET observed=? WHERE id=?", ("2026-04-20T16:00:01+00:00", later))
        db.commit()
        assert packet("internal") == internal
        db.execute("UPDATE calls SET observed=? WHERE id=?", ("2026-04-20T15:59:59+00:00", later))
        db.commit()
        assert invoke("status")["internal"] == "ready"
        assert (
            packet("internal")["earningsCalls"]["quarters"][-1]["transcript"]["status"] == "issuer"
        )


def test_blind_v2_freeze_and_reconciliation(work):
    root, plan, write, invoke, packet, submit = work
    plan.update(protocol="blind-v2", registration="forecast.json")
    for spec in plan["roles"].values():
        for src in spec["sources"]:
            src.update(eventId="release", kind="primary")
    a = plan["roles"]["alpha"]
    a["question"] = "Test prior $415"
    first = packet("alpha")
    assert "415" not in str(first)
    a["sources"] *= 2
    assert packet("alpha") == first
    submit("alpha", error="Quantified")
    driver = dict(
        eventId="release",
        channel="sales",
        end="2027-01-31",
        unit="USD",
        estimate=2,
        impactPerShare=1,
        locator="Page 2",
        calculation="1 x 2",
        overlap="included",
        reversal="lost order",
    )
    submit("alpha", drivers=[driver, driver], error="repeated")
    submit("alpha", drivers=[driver])
    submit("alpha", text="change", drivers=[driver], error="Frozen")
    submit("downside", drivers=[dict(driver, impactPerShare=-1)])
    assert len(packet("internal")["locked"]) == 2
    for role in ("filings", "web", "internal"):
        submit(role)
    bridge = dict(
        baseline=10,
        up=12,
        down=8,
        both=9,
        other=1,
        final=11,
        otherReason="rates",
        decisions=dict(release="timing"),
    )
    submit("synthesis", DRAFT, bridge=bridge, error="Unreconciled")
    bridge["final"] = 10
    submit("synthesis", DRAFT, bridge=bridge)
    assert packet("review")["inputs"]["synthesis"]["bridge"]["interaction"] == -1
    submit("review", **CHECK)
    assert invoke("note")["decision"]["action"] == "pause"
    plan["roles"]["alpha"]["version"] = "v2"
    assert invoke("status")["internal"] == "blocked"
