#!/usr/bin/env python3
"""Check and optionally auto-fix GitHub Markdown LaTeX formatting errors.

GitHub's GFM math parser (cmark-gfm) silently fails to render math when:
1. Display math ``$$ ... $$`` is written inline on a single line with leading
   whitespace or mixed with text, instead of standalone ``$$`` fence lines
   separated by blank lines.
2. Stray/unclosed ``$$`` lines remain in a document, inverting block parity.
3. ``^*`` inside inline ``$...$`` or display ``$$...$$`` math is paired by
   CommonMark as italic ``*...*`` emphasis, turning ``$f^*$ ... $f^*$`` into
   ``$f^$ ... $f^$``. Writing ``f^{\\ast}`` avoids ``*`` completely.
4. ``\\_`` inside inline ``$...$`` (e.g. Prettier escaping ``_`` inside bold
   ``**...**``, or ``\\text{snake_case}`` unescaped by CommonMark).
5. Unescaped ``_`` inside ``\\text{...}`` (or ``\\mathrm{...}`` / ``\\operatorname{...}``)
   breaking KaTeX text mode.
6. CommonMark ``_`` emphasis pairing (e.g. ``}_i`` paired with ``E_{``) across or
   within inline ``$...$`` math spans in a paragraph.
7. Inline ``$...$`` inside ``**bold**`` spans, where Prettier and Markdown
   renderers escape or break LaTeX underscores inside bold emphasis.
8. Inline ``$...$`` glued to a preceding hyphen or alphanumeric character
   (e.g. ``excess-over-$r_f$``) or followed by an alphanumeric character, which
   GitHub's ``cmark-gfm`` renders as literal ``$...$`` text.
9. ``\\operatorname{...}`` (or ``\\operatorname*{...}``) inside inline or
   display math, which GitHub's MathJax safe mode rejects with "The following
   macros are not allowed: operatorname". Rewritten to ``\\mathrm{...}``.

10. Inline ``$...$`` whose body ends with ``)`` and is immediately followed by
    ``)`` (e.g. ``($V(r, 0)$)``), which GitHub's parser leaves as literal text.

Fenced code blocks and inline code spans are left untouched.
"""

from __future__ import annotations

import argparse
import re
import string
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

EXCLUDED_PREFIXES = (
    'node_modules/',
    'venv/',
    '.venv/',
    '.claude/',
    '.qwen/',
    'mutants/',
    'reports/',
    '.stryker-tmp/',
    'data/',
    'assets/vendor/',
    'js/vendor/',
)

FENCE_OPEN_RE = re.compile(r'^(\s*)(`{3,}|~{3,})(.*)$')
INDENT_PREFIX_RE = re.compile(r'^(\s*(?:>\s*)*)(.*)$')
DOUBLE_DOLLAR_RE = re.compile(r'(?<!\\)\$\$')
CARET_STAR_RE = re.compile(r'\^(?:\{\*|\*)')
OPERATORNAME_RE = re.compile(r'\\operatorname\*?\s*(?=\{)')
INLINE_CODE_RE = re.compile(r'(`+)(?:(?!\1).)*?\1')
HEADING_OR_RULE_RE = re.compile(r'^\s*(?:#{1,6}\s|[-*_]{3,}\s*$)')
LIST_ITEM_RE = re.compile(r'^\s*(?:[-*+]|\d+[.)])\s')
TEXT_CMD_RE = re.compile(r'\\(?:text|mathrm|operatorname|mathbf|mathit)\{')
BOLD_SPAN_RE = re.compile(r'(?<!\*)\*\*(?!\s)(?:(?!(?<!\*)\*\*).)+?(?<!\s)\*\*(?!\*)', re.DOTALL)
PUNCT_CHARS = frozenset(string.punctuation)
UNFIXABLE_CODES = frozenset(
    {
        'unmatched-display-math',
        'indented-display-math',
        'escaped-underscore-in-math',
        'text-underscore-in-math',
        'emphasis-underscore-in-math',
        'math-in-bold',
        'inline-math-boundary',
        'inline-math-paren-suffix',
    }
)


@dataclass(frozen=True)
class LatexViolation:
    """Single Markdown LaTeX formatting violation."""

    path: Path
    line_no: int
    code: str
    message: str


def _mask_inline_code(line: str) -> tuple[str, list[str]]:
    """Replace inline code spans with null-byte placeholders."""
    spans: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        idx = len(spans)
        spans.append(match.group(0))
        return f'\x00CODE{idx}\x00'

    return INLINE_CODE_RE.sub(_repl, line), spans


def _unmask_inline_code(line: str, spans: list[str]) -> str:
    """Restore inline code placeholders back into the line."""
    for idx, span in enumerate(spans):
        line = line.replace(f'\x00CODE{idx}\x00', span)
    return line


def _fenced_line_flags(lines: list[str]) -> list[bool]:
    """Return a boolean mask marking lines inside fenced code blocks."""
    flags = [False] * len(lines)
    open_char = ''
    open_len = 0
    in_fence = False

    for idx, line in enumerate(lines):
        if not in_fence:
            match = FENCE_OPEN_RE.match(line)
            if match:
                fence = match.group(2)
                open_char = fence[0]
                open_len = len(fence)
                in_fence = True
                flags[idx] = True
            continue

        flags[idx] = True
        stripped = line.lstrip()
        if stripped.startswith(open_char * open_len) and stripped.lstrip(open_char).strip() == '':
            in_fence = False
    return flags


def _is_blank_in_container(line: str) -> bool:
    """Return True if line is blank or contains only blockquote markers."""
    _, body = _split_container_prefix(line)
    return body.strip() == ''


def _split_container_prefix(line: str) -> tuple[str, str]:
    """Split leading whitespace / blockquote prefix from line content."""
    match = INDENT_PREFIX_RE.match(line)
    if not match:
        return '', line
    return match.group(1), match.group(2)


def _blank_container_line(prefix: str) -> str:
    """Return a blank line matching the blockquote prefix (empty outside blockquotes)."""
    if '>' in prefix:
        return prefix.rstrip()
    return ''


def _replace_caret_star(expr: str) -> tuple[str, bool]:
    """Replace ^* and ^{* with ^{\\ast} and ^{\\ast inside math text."""
    changed = False

    def _repl(match: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        token = match.group(0)
        return r'^{\ast' if token == '^{*' else r'^{\ast}'

    return CARET_STAR_RE.sub(_repl, expr), changed


def _replace_operatorname(expr: str) -> tuple[str, bool]:
    """Replace \\operatorname{...} (and \\operatorname*{...}) with \\mathrm{...}."""
    fixed, count = OPERATORNAME_RE.subn(r'\\mathrm', expr)
    return fixed, count > 0


def _normalize_math_expr(
    expr: str, path: Path, line_no: int, scope: str, violations: list[LatexViolation]
) -> tuple[str, bool]:
    """Normalize disallowed/fragile LaTeX tokens inside inline or display math."""
    fixed, star_changed = _replace_caret_star(expr)
    if star_changed:
        violations.append(
            LatexViolation(
                path=path,
                line_no=line_no,
                code='caret-star-in-math',
                message=f'use ^{{\\ast}} instead of ^* inside {scope} math',
            )
        )
    fixed, op_changed = _replace_operatorname(fixed)
    if op_changed:
        violations.append(
            LatexViolation(
                path=path,
                line_no=line_no,
                code='operatorname-in-math',
                message=r'use \mathrm{...} instead of \operatorname{...} (disallowed by GitHub MathJax)',
            )
        )
    return fixed, star_changed or op_changed


def _find_inline_math_spans(masked_line: str) -> list[tuple[int, int]]:
    """Locate single-$ inline math spans (start_idx, end_idx inclusive) on a masked line."""
    spans: list[tuple[int, int]] = []
    n = len(masked_line)
    i = 0
    while i < n:
        ch = masked_line[i]
        if ch == '\\':
            i += 2
            continue
        if ch != '$':
            i += 1
            continue
        if i + 1 < n and masked_line[i + 1] == '$':
            i += 2
            continue
        if i + 1 >= n or masked_line[i + 1] in (' ', '\t'):
            i += 1
            continue
        close_idx = _find_inline_math_close(masked_line, i + 1)
        if close_idx != -1:
            spans.append((i, close_idx))
            i = close_idx + 1
            continue
        i += 1
    return spans


def _find_inline_math_close(line: str, start: int) -> int:
    """Find matching closing $ for an inline math opening $ at start-1."""
    n = len(line)
    j = start
    while j < n:
        ch = line[j]
        if ch == '\\':
            j += 2
            continue
        if ch == '*' and j + 1 < n and line[j + 1] == '*':
            return -1
        if ch == '$':
            if j + 1 < n and line[j + 1] == '$':
                return -1
            if line[j - 1] not in (' ', '\t') and (j + 1 >= n or not line[j + 1].isdigit()):
                return j
            return -1
        j += 1
    return -1


def _fix_inline_math(line: str, line_no: int, path: Path, violations: list[LatexViolation]) -> str:
    """Normalize fragile/disallowed macros inside inline $...$ spans on a non-math-block line."""
    masked, code_spans = _mask_inline_code(line)
    math_spans = _find_inline_math_spans(masked)
    if not math_spans:
        return line

    parts: list[str] = []
    cursor = 0
    line_changed = False
    for start, end in math_spans:
        parts.append(masked[cursor : start + 1])
        inner = masked[start + 1 : end]
        fixed_inner, changed = _normalize_math_expr(inner, path, line_no, 'inline', violations)
        if changed:
            line_changed = True
        parts.append(fixed_inner)
        parts.append('$')
        cursor = end + 1

    if not line_changed:
        return line
    parts.append(masked[cursor:])
    return _unmask_inline_code(''.join(parts), code_spans)


def _strip_stray_double_dollars(
    lines: list[str], fenced: list[bool], path: Path, violations: list[LatexViolation]
) -> list[str]:
    """Remove unambiguous stray standalone $$ lines when document $$ count is odd."""
    masked_lines = [_mask_inline_code(ln)[0] if not fenced[i] else '' for i, ln in enumerate(lines)]
    counts = [len(DOUBLE_DOLLAR_RE.findall(m)) for m in masked_lines]
    if sum(counts) % 2 == 0:
        return lines

    drop_indices: set[int] = set()
    in_math = False
    for idx, count in enumerate(counts):
        if fenced[idx] or count == 0:
            continue
        is_bare_dd = _split_container_prefix(masked_lines[idx])[1].strip() == '$$'
        if (
            count == 1
            and is_bare_dd
            and not in_math
            and _is_stray_bare_dd(masked_lines, fenced, idx + 1)
        ):
            drop_indices.add(idx)
            violations.append(
                LatexViolation(
                    path=path,
                    line_no=idx + 1,
                    code='unmatched-display-math',
                    message='stray unmatched $$ delimiter',
                )
            )
            continue
        if count % 2 == 1:
            in_math = not in_math

    if not drop_indices:
        return lines

    return [ln for idx, ln in enumerate(lines) if idx not in drop_indices]


def _is_stray_bare_dd(masked_lines: list[str], fenced: list[bool], start: int) -> bool:
    """Return True if the next non-blank line after a bare $$ is EOF, a heading, or a list item."""
    for idx in range(start, len(masked_lines)):
        if fenced[idx]:
            return False
        stripped = masked_lines[idx].strip()
        if not stripped:
            continue
        return bool(HEADING_OR_RULE_RE.match(stripped) or LIST_ITEM_RE.match(masked_lines[idx]))
    return True


def _normalize_single_line_display_math(
    line: str, line_no: int, path: Path, violations: list[LatexViolation]
) -> list[str]:
    """Expand column-0 single-line $$expr$$ into standalone $$ fence lines."""
    masked, code_spans = _mask_inline_code(line)
    matches = list(DOUBLE_DOLLAR_RE.finditer(masked))
    if len(matches) != 2:
        return [line]

    prefix, body = _split_container_prefix(masked)
    if prefix != _strip_list_indent(prefix):
        violations.append(
            LatexViolation(
                path=path,
                line_no=line_no,
                code='indented-display-math',
                message='display math $$ inside an indented list fails on GitHub; move to column 0 or use inline $...$',
            )
        )
        return [line]

    body_matches = list(DOUBLE_DOLLAR_RE.finditer(body))
    if len(body_matches) != 2:
        return [line]

    first, second = body_matches
    before = body[: first.start()].strip()
    expr = body[first.end() : second.start()].strip()
    after = body[second.end() :].strip()

    expr, _ = _normalize_math_expr(expr, path, line_no, 'display', violations)

    violations.append(
        LatexViolation(
            path=path,
            line_no=line_no,
            code='display-math-fence',
            message='place display math $$ delimiters on their own lines',
        )
    )

    out: list[str] = []
    if before:
        out.append(_unmask_inline_code(f'{prefix}{before}', code_spans))
        out.append(_blank_container_line(prefix))
    out.append(f'{prefix}$$')
    out.append(_unmask_inline_code(f'{prefix}{expr}', code_spans))
    out.append(f'{prefix}$$')
    if after:
        out.append(_blank_container_line(prefix))
        out.append(_unmask_inline_code(f'{prefix}{after}', code_spans))
    return out


def _append_blank_if_needed(out: list[str], prefix: str) -> bool:
    """Append a blank line before opening $$ when the previous line is non-blank."""
    if not out or _is_blank_in_container(out[-1]):
        return False
    out.append(_blank_container_line(prefix))
    return True


def _strip_list_indent(prefix: str) -> str:
    """Keep only blockquote '>' markers so display math delimiters sit at column 0."""
    return prefix.lstrip(' \t')


def _process_multiline_block(
    lines: list[str],
    start: int,
    end: int,
    path: Path,
    violations: list[LatexViolation],
    out: list[str],
) -> None:
    """Check and normalize a multi-line $$...$$ block spanning lines[start..end]."""
    open_prefix, open_body = _split_container_prefix(lines[start])
    close_prefix, close_body = _split_container_prefix(lines[end])
    bq_open = _strip_list_indent(open_prefix)
    bq_close = _strip_list_indent(close_prefix)

    if open_prefix != bq_open or close_prefix != bq_close:
        violations.append(
            LatexViolation(
                path=path,
                line_no=start + 1,
                code='indented-display-math',
                message='display math $$ inside an indented list fails on GitHub; move to column 0 or use inline $...$',
            )
        )
        for idx in range(start, end + 1):
            out.append(lines[idx])
        return

    if _append_blank_if_needed(out, bq_open):
        violations.append(
            LatexViolation(
                path=path,
                line_no=start + 1,
                code='display-math-blank-line',
                message='add blank line before display math $$ block',
            )
        )

    open_after = DOUBLE_DOLLAR_RE.sub('', open_body, count=1).strip()
    if open_body.strip() != '$$':
        violations.append(
            LatexViolation(
                path=path,
                line_no=start + 1,
                code='display-math-fence',
                message='place opening $$ delimiter on its own line',
            )
        )
    out.append(f'{bq_open}$$')
    if open_after:
        fixed_after, _ = _normalize_math_expr(open_after, path, start + 1, 'display', violations)
        out.append(f'{bq_open}{fixed_after}')

    for idx in range(start + 1, end):
        fixed_line, _ = _normalize_math_expr(lines[idx], path, idx + 1, 'display', violations)
        out.append(fixed_line)

    close_before = DOUBLE_DOLLAR_RE.sub('', close_body, count=1).rstrip()
    if close_body.strip() != '$$':
        violations.append(
            LatexViolation(
                path=path,
                line_no=end + 1,
                code='display-math-fence',
                message='place closing $$ delimiter on its own line',
            )
        )
    if close_before:
        fixed_before, _ = _normalize_math_expr(close_before, path, end + 1, 'display', violations)
        out.append(f'{bq_close}{fixed_before}')
    out.append(f'{bq_close}$$')


def _display_math_line_flags(lines: list[str], fenced: list[bool]) -> list[bool]:
    """Return a boolean mask marking lines inside $$...$$ display math blocks."""
    flags = [False] * len(lines)
    in_display = False
    for idx, line in enumerate(lines):
        if fenced[idx]:
            continue
        masked, _ = _mask_inline_code(line)
        dd_count = len(DOUBLE_DOLLAR_RE.findall(masked))
        if in_display:
            flags[idx] = True
            if dd_count % 2 == 1:
                in_display = False
        elif dd_count == 1:
            flags[idx] = True
            in_display = True
        elif dd_count >= 2 and dd_count % 2 == 0:
            flags[idx] = True
    return flags


def _has_text_mode_underscore(expr: str) -> bool:
    """Return True if an unescaped _ appears inside \\text{...} or similar math text commands."""
    for match in TEXT_CMD_RE.finditer(expr):
        depth = 1
        idx = match.end()
        while idx < len(expr) and depth > 0:
            ch = expr[idx]
            if ch == '\\':
                idx += 2
                continue
            if ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
            elif ch == '_':
                return True
            idx += 1
    return False


def _underscore_flanking(text: str, idx: int) -> tuple[bool, bool]:
    """Return (can_open, can_close) per CommonMark underscore emphasis rules."""
    prev_ch = text[idx - 1] if idx > 0 else ' '
    next_ch = text[idx + 1] if idx + 1 < len(text) else ' '
    prev_ws, next_ws = prev_ch.isspace(), next_ch.isspace()
    prev_p, next_p = prev_ch in PUNCT_CHARS, next_ch in PUNCT_CHARS
    left = (not next_ws) and (not next_p or prev_ws or prev_p)
    right = (not prev_ws) and (not prev_p or next_ws or next_p)
    return left and (not right or prev_p), right and (not left or next_p)


def _check_inline_container(
    container_lines: list[tuple[int, str]], path: Path, violations: list[LatexViolation]
) -> None:
    """Check one inline container (paragraph or table cell) for underscore issues in math."""
    joined = '\n'.join(ln for _, ln in container_lines)
    math_mask = [False] * len(joined)
    offset = 0
    for line_no, masked in container_lines:
        for start, end in _find_inline_math_spans(masked):
            for k in range(start, end + 1):
                math_mask[offset + k] = True
            inner = masked[start + 1 : end]
            if r'\_' in inner:
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=line_no,
                        code='escaped-underscore-in-math',
                        message=(
                            'avoid \\_ in inline math (move $...$ outside **bold** or avoid '
                            'snake_case inside \\text{...})'
                        ),
                    )
                )
            if _has_text_mode_underscore(inner):
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=line_no,
                        code='text-underscore-in-math',
                        message='unescaped _ inside \\text{...} breaks KaTeX; use camelCase or backticks',
                    )
                )
            prev_ch = masked[start - 1] if start > 0 else ''
            next_ch = masked[end + 1] if end + 1 < len(masked) else ''
            if prev_ch == '-' or prev_ch.isalnum() or next_ch.isalnum():
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=line_no,
                        code='inline-math-boundary',
                        message=(
                            'inline $...$ cannot be glued to a hyphen or alphanumeric character '
                            '(e.g. write "excess over $r_f$" instead of "excess-over-$r_f$")'
                        ),
                    )
                )
            if inner.endswith(')') and next_ch == ')':
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=line_no,
                        code='inline-math-paren-suffix',
                        message=(
                            'inline $...$ ending in ) immediately before ) fails to render on '
                            'GitHub; drop the outer parentheses or add text/space before the outer )'
                        ),
                    )
                )
        offset += len(masked) + 1

    openers: list[int] = []
    for idx, ch in enumerate(joined):
        if ch != '_' or (idx > 0 and joined[idx - 1] == '\\'):
            continue
        can_open, can_close = _underscore_flanking(joined, idx)
        if can_close and openers:
            opener_idx = openers.pop()
            if math_mask[opener_idx] or math_mask[idx]:
                lno = container_lines[0][0] + joined[:opener_idx].count('\n')
                snippet = (
                    joined[max(0, opener_idx - 12) : min(len(joined), opener_idx + 18)]
                    .replace('\n', ' ')
                    .strip()
                )
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=lno,
                        code='emphasis-underscore-in-math',
                        message=(
                            f'near {snippet!r}: CommonMark pairs _ inside inline math as <em>; '
                            'avoid }_x or }_{ (e.g. write E_{\\text{name}, i} instead of E_{\\text{name}_i})'
                        ),
                    )
                )
        elif can_open:
            openers.append(idx)

    for bold_match in BOLD_SPAN_RE.finditer(joined):
        b_start = bold_match.start()
        bold_inner = bold_match.group(0)[2:-2].replace('\n', ' ')
        if _find_inline_math_spans(bold_inner):
            lno = container_lines[0][0] + joined[:b_start].count('\n')
            violations.append(
                LatexViolation(
                    path=path,
                    line_no=lno,
                    code='math-in-bold',
                    message='move inline $...$ outside **bold** so Prettier and renderers do not mangle math',
                )
            )


def _check_math_underscores(lines: list[str], path: Path, violations: list[LatexViolation]) -> None:
    """Scan normalized lines for CommonMark _ mangling and \\_ / \\text{_} inside math."""
    fenced = _fenced_line_flags(lines)
    display_math = _display_math_line_flags(lines, fenced)
    para: list[tuple[int, str]] = []

    def _flush() -> None:
        if para:
            _check_inline_container(para, path, violations)
            para.clear()

    for idx, line in enumerate(lines):
        if fenced[idx]:
            _flush()
            continue
        if display_math[idx]:
            _flush()
            if _has_text_mode_underscore(line):
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=idx + 1,
                        code='text-underscore-in-math',
                        message='unescaped _ inside \\text{...} breaks KaTeX; use camelCase or backticks',
                    )
                )
            continue
        masked, _ = _mask_inline_code(line)
        _, body = _split_container_prefix(masked)
        if not body.strip():
            _flush()
            continue
        if body.lstrip().startswith('|'):
            _flush()
            for cell in body.split('|'):
                if cell.strip():
                    _check_inline_container([(idx + 1, cell)], path, violations)
            continue
        if HEADING_OR_RULE_RE.match(body) or LIST_ITEM_RE.match(body):
            _flush()
        para.append((idx + 1, masked))
    _flush()


def check_text(text: str, path: Path) -> tuple[str, list[LatexViolation]]:
    """Check Markdown text for LaTeX formatting errors and return (fixed_text, violations)."""
    has_trailing_nl = text.endswith('\n')
    lines = text.splitlines()
    violations: list[LatexViolation] = []

    fenced = _fenced_line_flags(lines)
    lines = _strip_stray_double_dollars(lines, fenced, path, violations)
    fenced = _fenced_line_flags(lines)

    out: list[str] = []
    idx = 0
    n = len(lines)
    while idx < n:
        if fenced[idx]:
            out.append(lines[idx])
            idx += 1
            continue

        masked, _ = _mask_inline_code(lines[idx])
        dd_count = len(DOUBLE_DOLLAR_RE.findall(masked))

        if dd_count == 2:
            prefix, _ = _split_container_prefix(lines[idx])
            bq_prefix = _strip_list_indent(prefix)
            if prefix == bq_prefix and _append_blank_if_needed(out, bq_prefix):
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=idx + 1,
                        code='display-math-blank-line',
                        message='add blank line before display math $$ block',
                    )
                )
            out.extend(_normalize_single_line_display_math(lines[idx], idx + 1, path, violations))
            if prefix == bq_prefix and idx + 1 < n and not _is_blank_in_container(lines[idx + 1]):
                out.append(_blank_container_line(bq_prefix))
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=idx + 1,
                        code='display-math-blank-line',
                        message='add blank line after display math $$ block',
                    )
                )
            idx += 1
            continue

        if dd_count == 1:
            end_idx = _find_closing_dd(lines, fenced, idx + 1)
            if end_idx == -1:
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=idx + 1,
                        code='unmatched-display-math',
                        message='unclosed $$ display math block',
                    )
                )
                out.append(lines[idx])
                idx += 1
                continue

            _process_multiline_block(lines, idx, end_idx, path, violations, out)
            open_prefix, _ = _split_container_prefix(lines[idx])
            close_prefix, _ = _split_container_prefix(lines[end_idx])
            bq_close = _strip_list_indent(close_prefix)
            if (
                open_prefix == _strip_list_indent(open_prefix)
                and close_prefix == bq_close
                and end_idx + 1 < n
                and not _is_blank_in_container(lines[end_idx + 1])
            ):
                out.append(_blank_container_line(bq_close))
                violations.append(
                    LatexViolation(
                        path=path,
                        line_no=end_idx + 1,
                        code='display-math-blank-line',
                        message='add blank line after display math $$ block',
                    )
                )
            idx = end_idx + 1
            continue

        out.append(_fix_inline_math(lines[idx], idx + 1, path, violations))
        idx += 1

    _check_math_underscores(out, path, violations)

    fixed_text = '\n'.join(out)
    if has_trailing_nl and fixed_text:
        fixed_text += '\n'
    elif has_trailing_nl and text == '\n':
        fixed_text = '\n'
    return fixed_text, violations


def _find_closing_dd(lines: list[str], fenced: list[bool], start: int) -> int:
    """Find the index of the next line containing a closing $$ outside code blocks."""
    for idx in range(start, len(lines)):
        if fenced[idx]:
            continue
        masked, _ = _mask_inline_code(lines[idx])
        if len(DOUBLE_DOLLAR_RE.findall(masked)) >= 1:
            return idx
    return -1


def iter_markdown_files(paths: list[str] | None = None) -> list[Path]:
    """Return Markdown files to inspect, either from explicit CLI args or git ls-files."""
    if paths:
        return sorted(Path(p) for p in paths if Path(p).is_file())

    try:
        out = subprocess.check_output(
            ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '*.md'],
            cwd=REPO_ROOT,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return sorted(
            p
            for p in REPO_ROOT.rglob('*.md')
            if not any(
                p.relative_to(REPO_ROOT).as_posix().startswith(pref) for pref in EXCLUDED_PREFIXES
            )
        )

    result: list[Path] = []
    for rel in out.splitlines():
        rel_norm = rel.replace('\\', '/')
        if any(rel_norm.startswith(pref) for pref in EXCLUDED_PREFIXES):
            continue
        candidate = REPO_ROOT / rel_norm
        if candidate.is_file():
            result.append(candidate)
    return sorted(result)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for checking or auto-fixing Markdown LaTeX formatting."""
    parser = argparse.ArgumentParser(
        description='Check and optionally auto-fix GitHub Markdown LaTeX formatting errors.'
    )
    parser.add_argument(
        '--fix',
        action='store_true',
        help='Rewrite files in place to fix LaTeX formatting errors.',
    )
    parser.add_argument(
        'files',
        nargs='*',
        help='Optional Markdown file paths (defaults to tracked/untracked repo .md files).',
    )
    args = parser.parse_args(argv)

    md_files = iter_markdown_files(args.files)
    all_violations: list[LatexViolation] = []
    fixed_count = 0

    for md_file in md_files:
        original = md_file.read_text(encoding='utf-8')
        fixed_text, violations = check_text(original, md_file)
        if not violations:
            continue
        if args.fix and fixed_text != original:
            md_file.write_text(fixed_text, encoding='utf-8')
            fixed_count += 1
        if args.fix:
            # Unfixable violations still fail --fix
            all_violations.extend(
                v
                for v in violations
                if v.code in UNFIXABLE_CODES
                and (v.code != 'unmatched-display-math' or fixed_text == original)
            )
        else:
            all_violations.extend(violations)

    if all_violations:
        for v in all_violations:
            try:
                rel = v.path.relative_to(REPO_ROOT)
            except ValueError:
                rel = v.path
            print(f'{rel}:{v.line_no}: [{v.code}] {v.message}', file=sys.stderr)
        return 1

    if args.fix:
        if fixed_count:
            print(f'md-latex-fix: fixed {fixed_count} file(s).')
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
