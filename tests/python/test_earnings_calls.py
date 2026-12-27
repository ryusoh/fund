"""Synthetic transcript and audio contracts. No live research material or network."""

import datetime as dt
import io
import json
import sqlite3
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

from scripts.earnings_calls import __main__ as cli
from scripts.earnings_calls import archive as ar
from scripts.earnings_calls import audio, reader, snapshots, sources, transcript

URL = "https://abc.xyz/2026-Q3-transcript.html"
TEXT = (
    "# Prepared Remarks\n**Alice Anderson** (CEO)\nWe expect growth.\n"
    + "We plan to build capacity through the year. " * 125
    + "\nOperator: Our first question comes from Sam.\nSam Lee: What about pricing?\n"
    + "Alice Anderson: Our pricing is stable.\n"
).encode()
Q = "2026Q3"
FUTURE = dt.datetime(2099, 1, 1, tzinfo=dt.UTC)


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("FUND_CALLS_DIR", str(tmp_path / "private"))
    monkeypatch.setattr(sources, "download", lambda *a, **kw: pytest.fail("unexpected request"))
    with ar.archive(write=True) as connection:
        yield connection


def add(db, period=Q, kind="issuer", data=TEXT):
    return ar.store(db, "GOOG", period, kind, URL, data, transcript.parse(data))


def test_quarters_portfolio_and_privacy(tmp_path, monkeypatch):
    root = tmp_path / "data"
    (root / "analysis").mkdir(parents=True)
    (root / "holdings_details.json").write_text('{"VT": {}, "ABC": {}}')
    (root / "analysis/watchlist.json").write_text('{"tickers":["ABC","XYZ"]}')
    assert ar.portfolio(tmp_path) == ["ABC", "VT", "XYZ"]
    assert ar.periods("2027Q1", 3) == ["2026Q3", "2026Q4", "2027Q1"]
    for args in [("2026Q5", 8), ("2026Q2", 0)]:
        with pytest.raises(ValueError):
            ar.periods(*args)
    folder = tmp_path / "public"
    folder.mkdir()
    folder.chmod(0o755)
    monkeypatch.setenv("FUND_CALLS_DIR", str(folder))
    with pytest.raises(ValueError, match="0700"), ar.archive(write=True):
        pass
    folder.chmod(0o700)
    (folder / "calls.sqlite").touch()
    (folder / "calls.sqlite").chmod(0o644)
    with pytest.raises(ValueError, match="0600"), ar.archive():
        pass


def test_versions_are_immutable_and_point_in_time(db):
    key = add(db, kind="third-party")
    row = ar.records(db, "GOOG", Q, FUTURE)[0]
    when = dt.datetime.fromisoformat(row["observed"])
    assert not ar.records(db, "GOOG", Q, when - dt.timedelta(microseconds=1))
    assert add(db, kind="third-party") == key
    assert add(db) != key
    assert ar.records(db, "GOOG", Q, when) == [row]
    assert ar.content(db, row["sha"]) == TEXT
    assert len(ar.records(db, "GOOG", Q, FUTURE)) == 2
    with pytest.raises(ValueError, match="Empty"):
        add(db, data=b"")
    with ar.archive() as ro, pytest.raises(sqlite3.OperationalError):
        add(ro)
    db.execute("UPDATE files SET content=?", (b"tampered",))
    with pytest.raises(ValueError, match="corrupt"):
        ar.content(db, row["sha"])


def test_extraction_locators(monkeypatch):
    doc = b"<html><nav>menu</nav><article><p>Operator: Good morning.</p><p>Q&amp;A</p><p>Amy: Margin?</p></article>"
    assert [r["section"] for r in transcript.parse(doc)] == ["prepared", "qa"]
    monkeypatch.setattr(
        transcript,
        "PdfReader",
        lambda fp: SimpleNamespace(
            pages=[
                SimpleNamespace(extract_text=lambda: "Alice Anderson\nWelcome."),
                SimpleNamespace(extract_text=lambda: "Q&A\nSam Lee: Pricing?"),
            ]
        ),
    )
    assert transcript.parse(b"%PDF-1.4")[-1] == dict(
        speaker="Sam Lee", section="qa", text="Pricing?", page=2
    )
    assert (
        transcript.parse(b"After the presentation there will be a question and answer session.")[0][
            "section"
        ]
        == "prepared"
    )
    with pytest.raises(ValueError, match="timestamp"):
        transcript.timed([dict(t0_ms=-1, text="a")])
    assert (
        transcript.timed([dict(t0_ms=123, text="Our first question is on capacity.")])[0]["section"]
        == "qa"
    )


def test_bounded_transport(monkeypatch):
    class Response:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def iter_content(self, n):
            return iter(self.data)

    response = Response()

    def get(url, **kw):
        assert url == URL and not kw["allow_redirects"] and kw["stream"] and kw["timeout"]
        return response

    monkeypatch.setattr(requests, "get", get)
    response.data = [b"a", b"b"]
    assert sources.download(URL) == b"ab"
    response.data = [b"x" * 1024**2] * 25
    with pytest.raises(ValueError, match="large"):
        sources.download(URL)
    response.status_code = 302
    with pytest.raises(ValueError, match="302"):
        sources.download(URL)


def test_scope_matches_period_and_issuer():
    html = b"""
    <a href='/2026-Q3-call'>Third quarter 2026 earnings</a>
    <a href='/2025-Q3-transcript'>Q3 2026</a>
    <a href='http://abc.xyz/x'>Q3 2026 transcript</a>
    <a href='https://abc.xyz.bad/x'>Q3 2026 transcript</a>
    <a href='//127.0.0.1/q3-2026.mp3'>Replay</a>
    <a href='https://[/'>Bad link</a>
    <a href='/q2-2026-slides.pdf'>Q2 2026 deck</a>"""
    assert list(sources.links("GOOG", URL, html)) == [(Q, "event", "https://abc.xyz/2026-Q3-call")]
    assert not list(sources.links("GOOG", URL, html, "2025Q3"))
    assert sources.issuer("NVDA", "https://s201.q4cdn.com/141608511/3Q27.pdf")
    assert not sources.issuer("NVDA", "https://s201.q4cdn.com/141608511/%2e%2e/x")
    assert not sources.issuer("GOOG", "https://s201.q4cdn.com/141608511/3Q27.pdf")


def test_discovery_downloads_both_and_rejects_errors(db, monkeypatch):
    job = sources.Backfill(db)
    home = "https://" + sources.IR["GOOG"]

    def fetch(url, media):
        if media:
            return b"ID3" + bytes(50)
        return {
            home: b'<a href="/event">2026 Q3 earnings</a><a href="/q1-2025.mp3">old</a>',
            "https://abc.xyz/event": b'<a href="/2026-Q3-transcript.html">Transcript</a><audio src="/call.mp3">',
            URL: TEXT,
        }[url]

    monkeypatch.setattr(sources, "download", fetch)
    job.fill("GOOG", [Q], secondary=False)
    job.fill("GOOG", [Q], secondary=False)
    assert not job.errors
    assert [r["kind"] for r in ar.records(db, "GOOG", Q, FUTURE)] == ["issuer", "audio"]
    assert audio.transcribe(db, "GOOG", Q) == {}
    assert not job.ingest("GOOG", Q, "audio", URL, b"<html>sign in")
    assert not job.ingest("GOOG", Q, "issuer", URL, b"summary")
    assert not job.ingest("GOOG", Q, "issuer", URL, b"")
    monkeypatch.setattr(sources, "download", lambda *a, **kw: b"")
    assert job.fetch("test") == b"" and job.errors["test"] == "Empty response"
    assert not job.fetch("test")


def test_secondary_fallback_and_no_overwrite(db, monkeypatch):
    job = sources.Backfill(db)

    def fetch(url, media):
        if "stockanalysis" in url and url.endswith("/transcripts/"):
            return b'<a href="https://[/">malformed</a><a href="123-q3-2026/">Q3</a>'
        if url.endswith("123-q3-2026/"):
            return TEXT
        raise requests.ConnectionError("Unavailable")

    monkeypatch.setattr(sources, "download", fetch)
    job.fill("TSM", [Q], secondary=True)
    assert len(job.errors) >= 2
    assert ar.records(db, "TSM", Q, FUTURE)[0]["kind"] == "third-party"
    add(db)
    job.fill("GOOG", [Q], secondary=True)
    assert len(ar.records(db, "GOOG", Q, FUTURE)) == 1
    job.fill("CBRS", [Q], secondary=False)
    monkeypatch.setattr(sources, "download", lambda *a, **kw: b"")
    assert not job.secondary_links("TEST")


def test_pinned_parsers():
    assert not snapshots.candidates("CBRS", Q)
    assert snapshots.candidates("GOOG", Q) == [snapshots.BUNDLE, snapshots.HISTORY + "GOOGL.json"]
    bundle = {
        "2330.TW": dict(
            transcripts=[
                dict(ticker="2330.TW", quarter="Q3", fiscal_year=2026, content="Operator: Welcome")
            ]
        )
    }
    data = json.dumps(bundle).encode()
    assert snapshots.extract(snapshots.BUNDLE, data, "TSM", Q)[0]["text"] == "Welcome"
    assert not snapshots.extract(snapshots.BUNDLE, data, "TSM", "2025Q3")
    chunks = [
        dict(
            fiscal_period="Q3",
            fiscal_year=2026,
            transcript=[dict(chunk_index=1, text="Good morning.")],
        )
    ]
    data = json.dumps(chunks).encode()
    assert snapshots.extract(snapshots.HISTORY, data, "AEHR", Q)[0]["text"] == "Good morning."
    assert not snapshots.extract(snapshots.HISTORY, data, "AEHR", "2025Q2")
    with pytest.raises(ValueError, match="chunks"):
        snapshots.extract(snapshots.HISTORY, data.replace(b'index": 1', b'index": 3'), "AEHR", Q)
    url = snapshots.candidates("CLS", Q)[0]
    assert (
        snapshots.extract(url, b'{"segments":[{"t0_ms":12,"text":"Hello."}]}', "CLS", Q)[0]["ms"]
        == 12
    )
    assert snapshots.extract("file.md", TEXT, "CLS", "2026Q1")
    text = "Full Conference Call Transcript\nCEO: Hello.\nOperator: Please disconnect.\nMarketing"
    assert len(snapshots.extract("file.md", text.encode(), "PDD", "2026Q1")) == 1
    assert (
        len(snapshots.extract("file.json", json.dumps(dict(transcript=text)).encode(), "ANET", Q))
        == 1
    )


def wav_file():
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(bytes(3200))
    return out.getvalue()


def test_local_recognizers_share_pcm_resume_and_flag_differences(db, monkeypatch, tmp_path):
    wave_bytes = wav_file()
    job = sources.Backfill(db)
    assert job.ingest("GOOG", Q, "audio", URL, wave_bytes)
    runs = []

    def run(command, input, **kwargs):
        assert input == wave_bytes and "pipe:0" in command and kwargs["check"]
        Path(command[-1]).write_bytes(input)
        runs.append("decode")

    def whisper(path):
        def recognize(wav, **kw):
            assert Path(wav).read_bytes() == wave_bytes
            runs.append("whisper")
            return dict(segments=[dict(start=0.01, text="Sales up 10%")])

        return SimpleNamespace(transcribe=recognize)

    def qwen(path, **opts):
        assert opts["local_files_only"]

        def recognize(audio, **kw):
            assert audio[1] == 16000 and not audio[0].any()
            runs.append("qwen3")
            return [SimpleNamespace(text="Sales up 12%")]

        return SimpleNamespace(transcribe=recognize)

    monkeypatch.setattr(audio.subprocess, "run", run)
    monkeypatch.setitem(sys.modules, "whisper", SimpleNamespace(load_model=whisper))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32="float32"))
    monkeypatch.setitem(
        sys.modules,
        "qwen_asr",
        SimpleNamespace(Qwen3ASRModel=SimpleNamespace(from_pretrained=qwen)),
    )
    monkeypatch.setenv("FUND_WHISPER_MODEL", str(tmp_path))
    monkeypatch.delenv("FUND_QWEN3_MODEL", raising=False)
    assert "qwen3" in audio.transcribe(db, "GOOG", Q)
    rows = ar.records(db, "GOOG", Q, FUTURE)
    assert reader.coverage("GOOG", Q, rows)["asr"] == "single"
    assert reader.hits(rows[0], "sales")[0]["ms"] == 10
    monkeypatch.setenv("FUND_QWEN3_MODEL", str(tmp_path))
    assert not audio.transcribe(db, "GOOG", Q)
    assert not audio.transcribe(db, "GOOG", Q)
    assert runs == ["decode", "whisper", "decode", "qwen3"]
    rows = ar.records(db, "GOOG", Q, FUTURE)
    info = reader.coverage("GOOG", Q, rows)
    assert len(info["recognizers"]) == 2 and "numbers" in info["asr"]
    assert info["transcript"]["status"] == "UNVERIFIED"
    rows[1]["turns"] = rows[0]["turns"]
    assert audio.agreement(rows[:2]) == "same words"
    rows[1]["turns"] = rows[1]["turns"].replace("Sales", "Profit")
    assert audio.agreement(rows[:2]) == "check wording"
    ar.store(db, "GOOG", Q, "audio", URL, b"ID3more", [])
    assert reader.coverage("GOOG", Q, ar.records(db, "GOOG", Q, FUTURE))["asr"] == "none"

    def fail(*a, **kw):
        raise OSError("no decoder")

    monkeypatch.setattr(audio.subprocess, "run", fail)
    assert "audio" in audio.transcribe(db, "GOOG", Q)


def test_compare_outcomes_cutoff_and_locators(db, tmp_path, monkeypatch):
    add(db, "2026Q1", data=TEXT.replace(b"pricing", b"pricing expansion"))
    add(db, "2026Q2")
    add(db, data=TEXT.replace(b"pricing", b"contracts"))
    monkeypatch.setattr(reader, "ROOT", tmp_path)
    assert reader.guidance("GOOG", [Q]) == []
    folder = tmp_path / "valuation/assumptions"
    folder.mkdir(parents=True)
    ledger = [
        dict(fiscalYear=2026, fiscalQuarter=1, initialGuideRevB=10, actualRevB=11),
        dict(
            fiscalYear=2026,
            fiscalQuarter=2,
            initialGuideRevB=10,
            status="raised_guide",
            actualRevB=12,
        ),
        dict(fiscalYear=2026, fiscalQuarter=3, initialGuideRevB=12, status="open"),
        dict(fiscalYear=2023, initialGuideRevB=10, actualRevB=10),
    ]
    (folder / "GOOG.json").write_text(json.dumps(dict(guidance_history=ledger)))
    report = cli.execute(
        cli.arguments(
            [
                "compare",
                "pricing",
                "--ticker",
                "GOOG",
                "--outcomes",
                "--speaker",
                "alice",
                "--section",
                "qa",
            ]
        )
    )
    doc = report["companies"]["GOOG"]
    assert [r["status"] for r in doc["currentGuidance"]] == ["actual", "open"]
    assert doc["currentGuidance"][0]["realizationRatio"] == 1.1
    assert [r["state"] for r in doc["quarters"][-4:]] == [
        "unavailable",
        "matches",
        "matches",
        "no match",
    ]
    assert "expansion" in doc["quarters"][-2]["wordChange"]["removed"]
    assert doc["quarters"][-1]["wordChange"] is None
    hit = doc["quarters"][-2]["excerpts"][0]
    turn = json.loads(ar.records(db, "GOOG", "2026Q2", FUTURE)[0]["turns"])[hit["turn"] - 1]
    assert turn["text"][hit["offset"] :].startswith(hit["quote"])
    assert hit["speaker"] == "Alice Anderson"
    with pytest.raises(ValueError, match="literal"):
        reader.compare(db, "GOOG", [Q], FUTURE, " ")
    assert len(reader.hits(ar.records(db, "GOOG", Q, FUTURE)[0], "We", limit=1)) == 1


def test_cli(db, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "portfolio", lambda: ["GOOG", "UNKNOWN", "VT"])
    monkeypatch.setattr(sources, "download", lambda *a, **kw: b"")
    assert cli.main(["backfill"]) == 0
    companies = json.loads(capsys.readouterr().out)["companies"]
    assert companies["VT"]["excluded"] == "ETF" and "error" in companies["UNKNOWN"]
    assert len(companies["GOOG"]["quarters"]) == 8
    file = tmp_path / "call.txt"
    file.write_bytes(TEXT)
    cmd = ["import", "--ticker", "GOOG", "--quarter", Q, "--file", str(file), "--url", URL]
    assert cli.main(cmd) == 0
    key = json.loads(capsys.readouterr().out)["companies"]["GOOG"]["quarters"][0]["transcript"][
        "id"
    ]
    search = ["search", "pricing", "--ticker", "GOOG", "--quarter", Q, "--id", key]
    assert cli.main(search) == 0
    assert len(json.loads(capsys.readouterr().out)["companies"]["GOOG"]["quarters"][0]["hits"]) == 2
    past = cli.execute(cli.arguments(search + ["--cutoff", "2020-01-01T00:00:00Z"]))
    assert not past["companies"]["GOOG"]["quarters"][0]["hits"]
    file.write_bytes(b"empty")
    assert cli.main(cmd) == 2
    assert cli.main(["coverage", "--through", Q]) == 2
    assert cli.main(["coverage", "--ticker", "../GOOG"]) == 2
    assert (
        cli.main(
            ["compare", "a", "--ticker", "GOOG", "--outcomes", "--cutoff", "2026-12-20T00:00:00Z"]
        )
        == 2
    )
    assert cli.main(["search", "", "--ticker", "GOOG"]) == 2


def test_scoped_issuer_assets_are_unambiguous(db, monkeypatch):
    home = "https://" + sources.IR["GOOG"]
    common = b'<a href="/shared">Transcript</a><a href="/latest">Latest transcript</a>'
    pages = {
        home: b'<a href="/past">Q2 2026 Earnings</a><a href="/now">Q3 2026 Earnings</a>'
        b'<a href="/bad">Q2 FY2026 technology conference transcript</a>',
        "https://abc.xyz/past": common,
        "https://abc.xyz/now": common + b'<a href="/good">Transcript</a>',
        "https://abc.xyz/good": TEXT,
    }
    monkeypatch.setattr(sources, "download", lambda url, media: pages[url])
    job = sources.Backfill(db)
    job.official("GOOG", ["2026Q2", Q])
    assert job.errors == {"https://abc.xyz/shared": "Cross-quarter asset"}
    assert not ar.records(db, "GOOG", "2026Q2", FUTURE)
    assert ar.records(db, "GOOG", Q, FUTURE)[0]["url"] == "https://abc.xyz/good"


def test_short_replies_stay_with_speaker():
    turns = transcript.parse(b"Q&A\nJane Doe\nNo.\nYes.\nWe expect no change.")
    assert [t["text"] for t in turns] == ["No.", "Yes.", "We expect no change."]
    assert all(t["speaker"] == "Jane Doe" and t["section"] == "qa" for t in turns)


def test_modified_call_cannot_pass_as_issuer(db):
    add(db, kind="third-party")
    db.execute("UPDATE calls SET kind='issuer', turns='[]'")
    with pytest.raises(ValueError, match="identity"):
        reader.compare(db, "GOOG", [Q], FUTURE, "pricing")
    with pytest.raises(ValueError, match="recording"):
        sources.validate_audio(b"RIFF" + bytes(4) + b"WEBP" + bytes(20))


def test_import_plain_text_uses_only_known_snapshot_formats(db, tmp_path, capsys):
    file = tmp_path / "transcript.txt"
    file.write_bytes(TEXT)
    cmd = ["import", "--ticker", "GOOG", "--quarter", Q, "--file", str(file), "--url"]
    for url in [URL, snapshots.BASE + "example/archive/main/call.txt"]:
        assert cli.main(cmd + [url]) == 0
        capsys.readouterr()
    rows = ar.records(db, "GOOG", Q, FUTURE)
    assert len(rows) == 2 and rows[0]["turns"] == rows[1]["turns"]
    assert cli.main(cmd + [snapshots.BUNDLE]) == 2


def test_wrapped_phrases_retain_speaker_section_and_page(db, monkeypatch):
    plain = "Jane Doe: We expect capital expenditures to increase next year."
    wrapped = plain.replace("capital expenditures", "capital\nexpenditures")
    add(db, "2026Q2", data=plain.encode())
    add(db, Q, data=wrapped.encode())
    first, second = reader.compare(db, "GOOG", ["2026Q2", Q], FUTURE, "capital expenditures")
    assert first["state"] == second["state"] == "matches"
    assert first["excerpts"][0]["quote"] == second["excerpts"][0]["quote"]
    assert second["excerpts"][0]["speaker"] == "Jane Doe"
    for boundary in ["Sam Lee: ", "Q&A\n", "Jane Doe: ", "\n"]:
        turns = transcript.parse(wrapped.replace("\n", "\n" + boundary).encode())
        assert len(turns) == 2
    monkeypatch.setattr(transcript, "pages", lambda b: wrapped.splitlines())
    assert [r["page"] for r in transcript.parse(b"data")] == [1, 2]
