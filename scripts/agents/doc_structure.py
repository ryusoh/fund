"""Move Markdown docs safely and validate documentation structure and references."""

from __future__ import annotations

import argparse
import io
import os
import re
import shlex
import subprocess
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = 'docs'
TOP_LEVEL_DOCS = frozenset(
    {
        'README.md',
        'agentic-harness-architecture.md',
        'fermat-pascal-kelly-system.md',
        'testing-notes.md',
        'thesis-template.md',
    }
)
CATEGORY_DIRS = frozenset({'agents', 'data', 'frontend', 'operations', 'research', 'thesis', 'ui'})
LIVING_CATEGORY_DIRS = CATEGORY_DIRS - {'research', 'thesis'}
KEBAB_MD_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*\.md$')
THESIS_MD_RE = re.compile(r'^[A-Z0-9][A-Za-z0-9.-]*\.md$')
THESIS_ALLOWED_SUBDIRS = frozenset({'industry'})
LIQUID_RAW_TAG_RE = re.compile(r'\{%-?\s*(?:raw|endraw)\s*-?%\}')
EMPTY_FRONTMATTER_RE = re.compile(r'\A---\r?\n---\r?\n')
DOC_PATH_RE = re.compile(r'(?<![\w/-])(docs/[A-Za-z0-9_./-]+\.md)\b')
LINK_RE = re.compile(r'(?P<prefix>!?\[[^\]]*\]\()(?P<target>[^)\s]+)(?P<suffix>(?:\s+[^)]*)?\))')
EXTERNAL_MARKDOWN_LINK_RE = re.compile(r'!?\[[^\]]*\]\(https?://[^)]+\)')
FILE_MARKDOWN_LINK_RE = re.compile(r'!?\[[^\]]*\]\(file://[^)]+\)')
HTTP_URL_RE = re.compile(r'https?://[^\s)\]]+')
MAX_TEXT_BYTES = 2_000_000
EXCLUDED_TEXT_PREFIXES = ('data/', 'assets/vendor/', 'js/vendor/')
LITERAL_REFERENCE_EXCLUDED_PREFIXES = ('docs/research/', 'docs/thesis/', 'scripts/', 'tests/')
LITERAL_REFERENCE_EXCLUDED_FILES = {
    '.agents/skills/sibling-repo-sync/SKILL.md',
    '.claude/commands/sibling-repo-sync.md',
}
GENERATED_DOC_PATHS = {'docs/research/task.md'}


def _repo_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard'],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return sorted(line for line in result.stdout.splitlines() if line)


def _read_text_corpus(root: Path) -> dict[str, str]:
    corpus = {}
    for rel in _repo_paths(root):
        path = root / rel
        if rel.startswith(EXCLUDED_TEXT_PREFIXES) or not path.is_file():
            continue
        if path.stat().st_size > MAX_TEXT_BYTES:
            continue
        raw = path.read_bytes()
        if b'\0' in raw:
            continue
        try:
            corpus[rel] = raw.decode('utf-8')
        except UnicodeDecodeError:
            continue
    return corpus


def _is_link_target(target: str) -> bool:
    return target.endswith('/') or bool(Path(target.split('#', 1)[0]).suffix)


def _local_link_path(markdown_path: Path, target: str) -> Path | None:
    if not _is_link_target(target) or target.startswith(
        ('#', '/', 'http://', 'https://', 'file:', 'mailto:', '{{', '<')
    ):
        return None
    path_part = target.split('#', 1)[0]
    if not path_part:
        return None
    return markdown_path.parent / unquote(path_part)


def _linked_paths(root: Path, markdown_rel: str, text: str) -> set[Path]:
    linked = set()
    for match in LINK_RE.finditer(text):
        path = _local_link_path(root / markdown_rel, match.group('target'))
        if path is not None:
            linked.add(path.resolve())
    return linked


def _doc_path_error(relative: str) -> str | None:
    path = Path(relative)
    if path.is_absolute() or '..' in path.parts or not relative.startswith('docs/'):
        return 'path must stay inside docs/'
    if path.suffix != '.md':
        return 'document must use the .md suffix'
    if len(path.parts) == 2:
        if relative not in {f'docs/{name}' for name in TOP_LEVEL_DOCS}:
            return 'unexpected top-level document'
        return None
    category = path.parts[1]
    if category not in CATEGORY_DIRS:
        return f'unknown documentation category: {category}'
    name = path.name
    if name == 'README.md':
        return None
    if category == 'thesis':
        if len(path.parts) > 3 and path.parts[2] not in THESIS_ALLOWED_SUBDIRS:
            return (
                f'unexpected thesis subdirectory: {path.parts[2]} (use valuation/evidence/*.jsonl)'
            )
        if len(path.parts) == 3 and THESIS_MD_RE.fullmatch(name):
            return None
        if (
            len(path.parts) == 4
            and path.parts[2] in THESIS_ALLOWED_SUBDIRS
            and KEBAB_MD_RE.fullmatch(name)
        ):
            return None
        if len(path.parts) == 3:
            return 'thesis filename must be uppercase ticker .md'
        return 'industry thesis filename must be lowercase kebab-case'
    if not KEBAB_MD_RE.fullmatch(name):
        return 'filename must be lowercase kebab-case (README.md and thesis tickers excepted)'
    return None


def _structure_errors(root: Path) -> list[str]:
    errors = []
    for path in sorted((root / 'docs').rglob('*.md')):
        relative = path.relative_to(root).as_posix()
        error = _doc_path_error(relative)
        if error:
            errors.append(f'{relative}: {error}')
    return errors


FENCE_RE = re.compile(r'^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?^ {0,3}\1[ \t]*$', re.M | re.S)
AGENT_EXAMPLE = re.compile(r'(?:^\s*|`)bin/agent[ \t]+([^`\n]+)', re.M)


def _anchors(text: str) -> set[str]:
    """Collect heading slugs and explicit anchors outside fenced examples."""
    prose = FENCE_RE.sub('', text)
    anchors = set(re.findall(r"""<a\s+(?:id|name)=["']([^"']+)["']""", prose, re.I))
    for title in re.findall(r'^ {0,3}#{1,6}[ \t]+(.+)$', prose, re.M):
        title = LINK_RE.sub(lambda m: m.group(0).split('](')[0], title)
        title = re.sub(r'<[^>]+>|\s+#+$', '', title.strip())
        stem = re.sub(r'[^\w -]', '', title.lower()).replace(' ', '-')
        slug = stem
        number = 0
        while slug in anchors:
            number += 1
            slug = f'{stem}-{number}'
        anchors.add(slug)
    return anchors


def _agent_parsers() -> dict[str, argparse.ArgumentParser]:
    from scripts.agents import coordinator, history_trials, task_harness

    commands = next(
        action
        for action in task_harness.parser()._actions
        if isinstance(action, argparse._SubParsersAction)
    )
    return {
        **commands.choices,
        'history': history_trials.parser(),
        'run': coordinator.parser('run'),
        'eval': coordinator.parser('eval'),
    }


def _example_errors(
    relative: str, text: str, parsers: dict[str, argparse.ArgumentParser]
) -> list[str]:
    """Parse examples without invoking handlers or expanding shell expressions."""
    errors = []
    for example in AGENT_EXAMPLE.findall(text.replace('\\\n', ' ')):
        try:
            command, *args = shlex.split(example)
            if command == '--help':
                continue
            cli = parsers[command]
            if args and args != ['--help']:
                argv = ['1' if arg == '<number>' else arg for arg in args]
                with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                    cli.parse_args(argv)
        except (KeyError, ValueError, SystemExit) as exc:
            if isinstance(exc, SystemExit) and exc.code == 0:
                continue
            errors.append(f'{relative}: invalid command bin/agent {example}')
    return errors


def _reference_errors(root: Path, corpus: dict[str, str]) -> list[str]:
    errors = []
    anchors: dict[Path, set[str]] = {}
    parsers = _agent_parsers()
    for relative, text in sorted(corpus.items()):
        if not relative.startswith(LITERAL_REFERENCE_EXCLUDED_PREFIXES):
            if relative not in LITERAL_REFERENCE_EXCLUDED_FILES:
                plain_text = EXTERNAL_MARKDOWN_LINK_RE.sub('', text)
                for doc_path in DOC_PATH_RE.findall(plain_text):
                    if doc_path not in GENERATED_DOC_PATHS and not (root / doc_path).is_file():
                        errors.append(f'{relative}: missing referenced doc {doc_path}')
        if not relative.endswith('.md'):
            continue
        if FILE_MARKDOWN_LINK_RE.search(text):
            errors.append(f'{relative}: machine-specific file:// links are not portable')
        if relative.startswith('docs/'):
            if EMPTY_FRONTMATTER_RE.search(text):
                errors.append(f'{relative}: empty YAML front matter (legacy Jekyll relic)')
            if LIQUID_RAW_TAG_RE.search(text):
                errors.append(f'{relative}: Liquid raw/endraw tag (legacy Jekyll relic)')
        live = not relative.startswith(('docs/research/', 'docs/thesis/'))
        if live:
            errors.extend(_example_errors(relative, text, parsers))
        for match in LINK_RE.finditer(text):
            target = match.group('target')
            path = _local_link_path(root / relative, target)
            if path is not None and not path.resolve().exists():
                errors.append(f'{relative}: broken Markdown link {target}')
                continue
            fragment = unquote(target.partition('#')[2])
            if target.startswith('#'):
                path = root / relative
            if live and fragment and path and path.suffix == '.md' and path.is_file():
                path = path.resolve()
                if not path.is_relative_to(root.resolve()):
                    continue
                if path not in anchors:
                    anchors[path] = _anchors(path.read_text(encoding='utf-8'))
                if fragment not in anchors[path]:
                    errors.append(f'{relative}: broken heading link {target}')
    return errors


def _index_errors(root: Path) -> list[str]:
    readme = root / 'docs' / 'README.md'
    if not readme.is_file():
        return ['docs/README.md: missing documentation index']
    linked = _linked_paths(root, 'docs/README.md', readme.read_text(encoding='utf-8'))
    missing = []
    for path in sorted((root / 'docs').rglob('*.md')):
        relative = path.relative_to(root)
        if relative == Path('docs/README.md'):
            continue
        if len(relative.parts) == 2 or relative.parts[1] in LIVING_CATEGORY_DIRS:
            if path.resolve() not in linked:
                missing.append(relative.as_posix())
    return [f'docs/README.md: living doc is not indexed: {path}' for path in missing]


def check(root: Path = REPO_ROOT) -> list[str]:
    """Return all documentation structure and reference violations."""
    corpus = _read_text_corpus(root)
    return sorted(_structure_errors(root) + _reference_errors(root, corpus) + _index_errors(root))


def _replace_outside_http(text: str, old: str, new: str) -> str:
    chunks = []
    end = 0
    for match in HTTP_URL_RE.finditer(text):
        chunks.append(text[end : match.start()].replace(old, new))
        chunks.append(match.group(0))
        end = match.end()
    chunks.append(text[end:].replace(old, new))
    return ''.join(chunks)


def _rewrite_relative_links(text: str, markdown_path: Path, source: Path, destination: Path) -> str:
    def replace(match: re.Match[str]) -> str:
        target = match.group('target')
        path = _local_link_path(markdown_path, target)
        if path is None or path.resolve() != source.resolve():
            return match.group(0)
        fragment = target[len(target.split('#', 1)[0]) :]
        relative = os.path.relpath(destination, markdown_path.parent).replace(os.sep, '/')
        return f"{match.group('prefix')}{relative}{fragment}{match.group('suffix')}"

    return LINK_RE.sub(replace, text)


def _validate_move(root: Path, old: str, new: str) -> tuple[Path, Path]:
    source = root / old
    destination = root / new
    if not source.is_file():
        raise ValueError(f'source document does not exist: {old}')
    if destination.exists():
        raise ValueError(f'destination already exists: {new}')
    error = _doc_path_error(new)
    if error:
        raise ValueError(f'{new}: {error}')
    return source, destination


def move_document(root: Path, old: str, new: str, *, apply: bool = False) -> dict[str, str]:
    """Move one doc and return rewritten file contents; write only with apply=True."""
    source, destination = _validate_move(root, old, new)
    corpus = _read_text_corpus(root)
    changed = {}
    for relative, text in sorted(corpus.items()):
        updated = text
        if relative.endswith('.md'):
            updated = _rewrite_relative_links(updated, root / relative, source, destination)
        updated = _replace_outside_http(updated, old, new)
        root_alias = f'docs/{source.name}'
        if root_alias != old:
            updated = _replace_outside_http(updated, root_alias, new)
        if source.name != destination.name:
            updated = _replace_outside_http(updated, source.name, destination.name)
        if updated != text:
            changed[relative] = updated
    if apply:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
        for relative, content in changed.items():
            output = root / (new if relative == old else relative)
            output.write_bytes(content.encode('utf-8'))
    return changed


def main(argv: list[str] | None = None, *, root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)
    move_parser = subparsers.add_parser(
        'move', help='Move a doc and rewrite repo-local references.'
    )
    move_parser.add_argument('old')
    move_parser.add_argument('new')
    move_parser.add_argument(
        '--apply', action='store_true', help='Write changes; default is dry-run.'
    )
    subparsers.add_parser(
        'check', help='Validate doc naming, structure, links, and README coverage.'
    )
    args = parser.parse_args(argv)

    if args.command == 'check':
        errors = check(root)
        for error in errors:
            print(f'ERROR {error}')
        print(f'docs-check: {len(errors)} error(s)')
        return int(bool(errors))

    try:
        changed = move_document(root, args.old, args.new, apply=args.apply)
    except ValueError as error:
        parser.error(str(error))
    print(f'{"MOVE" if args.apply else "DRY-RUN"} {args.old} -> {args.new}')
    for relative in changed:
        print(f'UPDATE {relative}')
    if not args.apply:
        print('No files written; rerun with --apply to apply the move.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
