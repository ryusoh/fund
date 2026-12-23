"""Tests for deterministic documentation moves and repository validation."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.agents import doc_structure


def _write(root: Path, relative: str, content: str = '# Document\n') -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    return path


def _init_repo(root: Path) -> None:
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    _write(root, 'docs/README.md', '# Docs\n')


def test_move_rewrites_nested_links_and_preserves_external_urls(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/ui/old-name.md', '# Old\n')
    _write(tmp_path, 'docs/README.md', '# Docs\n[Old](ui/old-name.md)\n')
    _write(
        tmp_path,
        'docs/research/note.md',
        '[Old](../ui/old-name.md#contract) and old-name.md\n',
    )
    _write(
        tmp_path,
        'AGENTS.md',
        'docs/ui/old-name.md\ndocs/old-name.md\nhttps://example.com/docs/ui/old-name.md\n',
    )

    changed = doc_structure.move_document(
        tmp_path, 'docs/ui/old-name.md', 'docs/data/new-name.md', apply=True
    )

    assert not (tmp_path / 'docs/ui/old-name.md').exists()
    assert (tmp_path / 'docs/data/new-name.md').is_file()
    assert (tmp_path / 'docs/README.md').read_text() == '# Docs\n[Old](data/new-name.md)\n'
    research = (tmp_path / 'docs/research/note.md').read_text()
    assert '[Old](../data/new-name.md#contract)' in research
    assert 'new-name.md' in research
    agents = (tmp_path / 'AGENTS.md').read_text()
    assert 'docs/data/new-name.md' in agents
    assert 'docs/old-name.md\n' not in agents
    assert 'https://example.com/docs/ui/old-name.md' in agents
    assert set(changed) == {
        'AGENTS.md',
        'docs/README.md',
        'docs/research/note.md',
    }
    assert doc_structure.check(tmp_path) == []


def test_move_defaults_to_dry_run(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/ui/old-name.md')
    original = _write(tmp_path, 'AGENTS.md', 'docs/ui/old-name.md\n').read_text()

    changed = doc_structure.move_document(tmp_path, 'docs/ui/old-name.md', 'docs/data/new-name.md')

    assert changed['AGENTS.md'] == 'docs/data/new-name.md\n'
    assert (tmp_path / 'docs/ui/old-name.md').is_file()
    assert not (tmp_path / 'docs/data/new-name.md').exists()
    assert (tmp_path / 'AGENTS.md').read_text() == original


def test_move_rejects_missing_source_collision_and_invalid_name(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/data/existing.md')
    _write(tmp_path, 'docs/data/other.md')

    with pytest.raises(ValueError, match='source document does not exist'):
        doc_structure.move_document(tmp_path, 'docs/data/missing.md', 'docs/ui/new.md')
    with pytest.raises(ValueError, match='destination already exists'):
        doc_structure.move_document(tmp_path, 'docs/data/existing.md', 'docs/data/other.md')
    with pytest.raises(ValueError, match='kebab-case'):
        doc_structure.move_document(tmp_path, 'docs/data/existing.md', 'docs/ui/bad_name.md')


def test_check_accepts_valid_structure_and_ignores_external_urls(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/data/example-doc.md')
    _write(
        tmp_path,
        'docs/research/tickers/example.md',
        'docs/missing-history.md\nA required fund-repo `file://` link is historical prose.\n',
    )
    _write(tmp_path, 'docs/thesis/GOOG.md')
    _write(tmp_path, 'docs/thesis/industry/ai-networking.md')
    _write(tmp_path, 'AGENTS.md', 'docs/research/task.md\n')
    _write(tmp_path, '.agents/skills/sibling-repo-sync/SKILL.md', 'docs/gotchas.md\n')
    _write(tmp_path, 'tests/python/test_example.py', 'MISSING = "docs/missing-fixture.md"\n')
    _write(
        tmp_path,
        'docs/README.md',
        '# Docs\n[Example](data/example-doc.md)\n'
        '[docs/missing.md](https://example.com/docs/missing.md)\n'
        '[Research](research/)\n$\\tfrac{1}{2}K(\\text{forwardEps})$\n',
    )

    assert doc_structure.check(tmp_path) == []


def test_check_reports_broken_root_relative_and_file_references(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(
        tmp_path,
        'docs/README.md',
        '# Docs\n[missing](data/missing.md)\n'
        '[local](file:///tmp/example.md)\ndocs/missing-root.md\n',
    )

    errors = doc_structure.check(tmp_path)

    assert any('missing referenced doc docs/missing-root.md' in error for error in errors)
    assert any('file:// links are not portable' in error for error in errors)
    assert any('broken Markdown link data/missing.md' in error for error in errors)


def test_check_enforces_naming_categories_and_readme_coverage(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/unexpected.md')
    _write(tmp_path, 'docs/data/bad_name.md')
    _write(tmp_path, 'docs/unknown/topic.md')

    errors = doc_structure.check(tmp_path)

    assert 'docs/unexpected.md: unexpected top-level document' in errors
    assert any(
        'docs/data/bad_name.md: filename must be lowercase kebab-case' in error for error in errors
    )
    assert 'docs/unknown/topic.md: unknown documentation category: unknown' in errors
    assert 'docs/README.md: living doc is not indexed: docs/data/bad_name.md' in errors


def test_check_rejects_thesis_ticker_subdirs_and_jekyll_relics(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/thesis/GOOG/GOOG-base-evidence.md')
    _write(tmp_path, 'docs/thesis/industry/ai-networking.md')
    _write(tmp_path, 'docs/thesis/ANET.md', '---\n---\n\n{% raw %}\n# ANET\n{% endraw %}\n')

    errors = doc_structure.check(tmp_path)

    assert (
        'docs/thesis/GOOG/GOOG-base-evidence.md: '
        'unexpected thesis subdirectory: GOOG (use data/analysis/*.evidence.jsonl)'
    ) in errors
    assert 'docs/thesis/ANET.md: empty YAML front matter (legacy Jekyll relic)' in errors
    assert 'docs/thesis/ANET.md: Liquid raw/endraw tag (legacy Jekyll relic)' in errors
    assert not any('industry/ai-networking.md' in error for error in errors)


def test_check_requires_index_and_allows_named_readmes(tmp_path: Path) -> None:
    subprocess.run(['git', 'init', '-q'], cwd=tmp_path, check=True)
    _write(tmp_path, 'docs/data/README.md', '# Data\n')

    errors = doc_structure.check(tmp_path)

    assert 'docs/README.md: missing documentation index' in errors


def test_check_ignores_generated_data_and_binary_files(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'data/generated.json', '{"ref": "docs/missing.md"}')
    (tmp_path / 'binary.bin').write_bytes(b'\x00docs/missing.md')

    assert doc_structure.check(tmp_path) == []


def test_main_check_and_move_dry_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _init_repo(tmp_path)
    _write(tmp_path, 'docs/ui/old-name.md')

    assert doc_structure.main(['check'], root=tmp_path) == 1
    assert 'docs-check:' in capsys.readouterr().out
    assert (
        doc_structure.main(['move', 'docs/ui/old-name.md', 'docs/data/new-name.md'], root=tmp_path)
        == 0
    )
    output = capsys.readouterr().out
    assert 'DRY-RUN docs/ui/old-name.md -> docs/data/new-name.md' in output
    assert 'No files written' in output


def test_main_rejects_invalid_move(tmp_path: Path) -> None:
    _init_repo(tmp_path)

    with pytest.raises(SystemExit):
        doc_structure.main(['move', 'docs/missing.md', 'docs/data/new.md'], root=tmp_path)


def test_heading_links_and_live_commands(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _write(
        tmp_path,
        "docs/README.md",
        """# Docs
[Guide](agents/guide.md#start-here)
[Gone](agents/guide.md#gone)
[Local](#docs)
[Missing](#removed)
""",
    )
    _write(
        tmp_path,
        "docs/agents/guide.md",
        """# Start `Here`!
# Start Here
[Duplicate](#start-here-1)
[Named](#custom)
<a id="custom"></a>
`bin/agent dispatch` and `bin/agent retired`
`bin/agent history invalid pilot`
`bin/agent eval --builder a --checker b --typo`
`bin/agent handoff guide 1 --check make --silent docs-check`
~~~sh
# example
bin/agent status --missing
~~~
[Example](#example)
""",
    )
    _write(tmp_path, "docs/research/past.md", "`bin/agent archived` [old](#old)")
    errors = doc_structure.check(tmp_path)
    assert len(errors) == 7, errors
    for missing in ("#gone", "#removed", "#example", "retired", "invalid", "--typo", "--missing"):
        assert any(missing in error for error in errors), errors
