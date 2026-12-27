"""Point-in-time note lookup, including both styles of quarterly tracker."""

import json
import subprocess

from scripts.analysis import research_notes as notes

TSM = r"""# Thesis
## Cross-quarter management claim tracker

| Quarter / Event | Operating Question | Management Claim & Conditions | Subsequent Actions & Verified Outcome | Delta |
| --- | --- | --- | --- | --- |
| 2025-Q4 | N2 execution | A \| B | 42 | pending |
| 2026-Q1 | A14 | risk in 2027, volume in 2028 | risk started | open |
| 2026-Q1 | broken | A | B | 42 | pending |

## Caveats
Revisit N2 execution
"""
GOOG = """**Management claim tracker** · [call](https://example.org)
Claim | Q2 2026 | Q3 2026 | Next test
--- | --- | --- | ---
Cloud | Customer demand | Growth | Check collections
"""


def test_read_and_search():
    rows = list(notes.parse(TSM))
    assert rows[0]["line"] == 1
    one, two, broken = [r for r in rows if "headers" in r]
    assert one["cells"][2:4] == ["A | B", "42"]
    assert one["line"] == 6 and one["raw"] == TSM.splitlines()[5]
    assert one["commitment"]["claim"] == "A | B"
    assert two["commitment"]["outcome"] == "risk started"
    assert "volume in 2028" in two["commitment"]["claim"]
    assert broken["gap"] and "cells" not in broken and "commitment" not in broken
    assert rows[-1]["heading"] == "Caveats"
    cloud = list(notes.parse(GOOG))[-1]["commitment"]
    assert cloud["period"] == "Q2 2026" and cloud["outcome"] == "Q3 2026: Growth"
    assert cloud["nextTest"] == "Check collections"


def test_literal_blocks_and_unsupported_tables():
    text = "~~~py\n## Fake\n" + TSM + "\n~~~\n# Real\nA | B\n---|---\nFoo | 42\n"
    rows = list(notes.parse(text))
    assert [r["cells"] for r in rows if "cells" in r] == [["Foo", "42"]]
    assert rows[-1]["heading"] == "Real"
    assert "gap" in list(notes.parse(GOOG.replace("Next test", "Target")))[-1]
    assert "gap" in list(notes.parse(GOOG.replace("Q2 2026 | Q3 2026", "Q2 2026 | Q2 2026")))[-1]
    assert "gap" in list(notes.parse(GOOG.replace("Q2 2026", "Q4 2026")))[-1]
    assert "commitment" in list(notes.parse(GOOG.replace("Q2 2026", "Q4 2025")))[-1]
    malformed = list(notes.parse(GOOG.replace("--- | --- | --- | ---", "--- | ---")))[-1]
    assert "gap" in malformed and "cells" not in malformed


def test_pinned_corpus(tmp_path, monkeypatch, capsys):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()

    git("init", "-q")
    monkeypatch.setattr(notes, "ROOT", tmp_path)
    thesis = tmp_path / "docs/thesis/XYZ.md"
    dossier = tmp_path / "docs/research/tickers/xyz.md"
    for path, text in [(thesis, TSM), (dossier, GOOG), (tmp_path / "other.md", TSM)]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (thesis.parent / "link.md").symlink_to("../../other.md")

    def commit():
        git("add", "docs", "other.md")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "notes")
        return git("rev-parse", "HEAD")

    before = commit()
    thesis.write_text("# Intro\n" + TSM)
    after = commit()
    thesis.write_text("working copy")
    assert notes.main(["--revision", before, "--query", "n2 EXECUTION", "--commitments"]) == 0
    [hit] = json.loads(capsys.readouterr().out)
    assert hit["revision"] == before and hit["line"] == 6 and hit["path"] == "docs/thesis/XYZ.md"
    assert notes.main(["--section", "management", "--query", "A | B"]) == 0
    later, ambiguous = json.loads(capsys.readouterr().out)
    assert "gap" in ambiguous
    assert later["revision"] == after and later["line"] == 7
    assert len(notes.search(after, commitments=True)) == 4
    assert len(notes.search(after, path="docs/thesis/XYZ.md", query="n2")) == 2
    assert notes.main(["--path", "other.md"]) == 2
    assert notes.main(["--revision", "absent"]) == 2
    assert notes.search(before, query="no matches") == []
    assert "Blocked" in capsys.readouterr().err
