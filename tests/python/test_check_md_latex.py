"""Unit tests for scripts.agents.check_md_latex."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.agents.check_md_latex import check_text, main


def test_single_line_display_math_is_expanded_and_idempotent() -> None:
    """Column-0 single-line $$expr$$ expands into standalone $$ lines with blank lines."""
    raw = 'Before:\n$$ 1 + R_{i,k} = (1 + r_i)\\exp(\\sigma z_k) $$\nAfter.\n'
    fixed, violations = check_text(raw, Path('sample.md'))
    assert [v.code for v in violations] == [
        'display-math-blank-line',
        'display-math-fence',
        'display-math-blank-line',
    ]
    assert fixed == (
        'Before:\n' '\n' '$$\n' '1 + R_{i,k} = (1 + r_i)\\exp(\\sigma z_k)\n' '$$\n' '\n' 'After.\n'
    )
    refixed, second_violations = check_text(fixed, Path('sample.md'))
    assert second_violations == []
    assert refixed == fixed


def test_multiline_display_math_splits_delimiters_and_drops_stray_dd() -> None:
    """$$ \\begin{aligned} ... \\end{aligned}$$ followed by stray $$ fixes cleanly."""
    raw = '## Summary\n' '\n' '$$ \\begin{aligned}\n' 'a &= b \\\\\n' '\\end{aligned}$$\n' '$$\n'
    fixed, violations = check_text(raw, Path('arch.md'))
    assert any(v.code == 'unmatched-display-math' for v in violations)
    assert any(v.code == 'display-math-fence' for v in violations)
    assert fixed == (
        '## Summary\n' '\n' '$$\n' '\\begin{aligned}\n' 'a &= b \\\\\n' '\\end{aligned}\n' '$$\n'
    )
    refixed, second_violations = check_text(fixed, Path('arch.md'))
    assert second_violations == []
    assert refixed == fixed


def test_caret_star_in_inline_and_display_math_becomes_ast() -> None:
    """^* inside math is rewritten to ^{\\ast} to avoid CommonMark emphasis stripping."""
    raw = (
        'Solve $f^* = \\arg\\max f$ and set $f_{\\text{scaled}} = c \\cdot f^*$.\n'
        '\n'
        '$$\n'
        'L^* = f^{*}\n'
        '$$\n'
    )
    fixed, violations = check_text(raw, Path('kelly.md'))
    assert [v.code for v in violations] == [
        'caret-star-in-math',
        'caret-star-in-math',
        'caret-star-in-math',
    ]
    assert fixed == (
        'Solve $f^{\\ast} = \\arg\\max f$ and set $f_{\\text{scaled}} = c \\cdot f^{\\ast}$.\n'
        '\n'
        '$$\n'
        'L^{\\ast} = f^{\\ast}\n'
        '$$\n'
    )
    refixed, second_violations = check_text(fixed, Path('kelly.md'))
    assert second_violations == []
    assert refixed == fixed


def test_ignores_code_fences_inline_code_and_currency_prose() -> None:
    """Code blocks, inline code spans, and financial $ amounts must not be flagged."""
    raw = (
        '```markdown\n'
        '$$ x = 1 $$\n'
        '$f^*$\n'
        '```\n'
        '\n'
        'Backlog $80.6M vs $100.6M, inline `$$f^*$$` and `$f^*$`, and price $120 – $155.\n'
    )
    fixed, violations = check_text(raw, Path('thesis.md'))
    assert violations == []
    assert fixed == raw


def test_unambiguous_unclosed_display_math_reports_error_even_with_fix(tmp_path: Path) -> None:
    """An unclosed $$ block before prose cannot be guessed and fails both check and --fix."""
    md = tmp_path / 'broken.md'
    md.write_text('$$\nx = 1\n\nSome prose with no closing fence\n', encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1


def test_indented_display_math_in_lists_fails_without_mangling(tmp_path: Path) -> None:
    """Indented $$ blocks inside list items fail check and --fix without breaking list indentation."""
    raw_multi = '- Bullet:\n\n    $$\n    x = 1\n    $$\n'
    fixed, violations = check_text(raw_multi, Path('list.md'))
    assert [v.code for v in violations] == ['indented-display-math']
    assert fixed == raw_multi

    md = tmp_path / 'list_single.md'
    raw_single = '- Bullet:\n  $$x = 1$$\n'
    md.write_text(raw_single, encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1
    assert md.read_text(encoding='utf-8') == raw_single


def test_main_check_and_fix_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI exits 1 on violations, rewrites on --fix, and exits 0 afterwards."""
    md = tmp_path / 'math.md'
    md.write_text('Text\n$$x = f^*$$\nMore text\n', encoding='utf-8')
    assert main([str(md)]) == 1
    err = capsys.readouterr().err
    assert 'display-math-fence' in err
    assert 'caret-star-in-math' in err

    assert main(['--fix', str(md)]) == 0
    assert main([str(md)]) == 0
    assert md.read_text(encoding='utf-8') == 'Text\n\n$$\nx = f^{\\ast}\n$$\n\nMore text\n'


def test_escaped_underscore_and_text_underscore_in_math_fail_check_and_fix(
    tmp_path: Path,
) -> None:
    """Escaped \\_ in inline math and unescaped _ in \\text{} fail check and --fix."""
    raw = (
        '**Label ($V\\_{\\text{buy}}$):** $\\text{solve\\_gh7\\_kelly}(x)$ and '
        '$\\text{bad_name}(x)$.\n'
        '\n'
        '$$\n'
        '\\mathrm{snake_case} = 1\n'
        '$$\n'
    )
    fixed, violations = check_text(raw, Path('bad.md'))
    codes = [v.code for v in violations]
    assert codes.count('escaped-underscore-in-math') == 2
    assert codes.count('text-underscore-in-math') == 2
    assert fixed == raw

    md = tmp_path / 'bad.md'
    md.write_text(raw, encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1


def test_commonmark_emphasis_underscore_pairing_in_math_is_flagged(tmp_path: Path) -> None:
    """CommonMark pairing }_i with E_{ across inline math triggers emphasis-underscore-in-math."""
    bad = 'Elasticity $E_{\\text{exitPe}_i} = s_i$ and $E_{1 + g_i} = T \\cdot s_i$.\n'
    _, violations = check_text(bad, Path('em.md'))
    assert [v.code for v in violations] == ['emphasis-underscore-in-math']
    assert 'exitPe' in violations[0].message

    md = tmp_path / 'em.md'
    md.write_text(bad, encoding='utf-8')
    assert main(['--fix', str(md)]) == 1

    # Safe forms (no }_x opener, or separate list items / table cells) must pass cleanly
    safe = (
        'Elasticity $E_{\\text{exitPe}, i} = s_i$ and $E_{1 + g_i} = T \\cdot s_i$.\n\n'
        '- $E_{\\text{exitPe}_i} = s_i$\n'
        '- $E_{1 + g_i} = T \\cdot s_i$\n\n'
        '| Col A | Col B |\n'
        '| :--- | :--- |\n'
        '| $E_{\\text{exitPe}_i} = s_i$ | $E_{1 + g_i} = T$ |\n'
    )
    _, safe_violations = check_text(safe, Path('safe.md'))
    assert safe_violations == []


def test_inline_math_inside_bold_is_flagged(tmp_path: Path) -> None:
    """Inline $...$ wrapped inside **...** fails check and --fix as math-in-bold."""
    bad = '- **Half-life ($t_{50\\%}$):** value.\n'
    _, violations = check_text(bad, Path('bold.md'))
    assert [v.code for v in violations] == ['math-in-bold']

    md = tmp_path / 'bold.md'
    md.write_text(bad, encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1

    ok = '- **Half-life** ($t_{50\\%}$): value.\n'
    _, ok_violations = check_text(ok, Path('ok.md'))
    assert ok_violations == []

    currency = '**$(47.5)M**, capex **$(548.9)M** and **$210.8M**.\n'
    _, currency_violations = check_text(currency, Path('currency.md'))
    assert currency_violations == []


def test_inline_math_glued_to_hyphen_or_alnum_is_flagged(tmp_path: Path) -> None:
    """Inline $...$ preceded by hyphen/alnum or followed by alnum fails check and --fix."""
    bad = (
        'The excess-over-$r_f$ variant, high-$\\Pi$ conviction, word$x$ gluing, '
        'and $x$s plural.\n'
    )
    _, violations = check_text(bad, Path('boundary.md'))
    assert [v.code for v in violations] == ['inline-math-boundary'] * 4

    md = tmp_path / 'boundary.md'
    md.write_text(bad, encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1

    ok = 'The excess over $r_f$ variant, high $\\Pi$ conviction, and $T$-year horizon.\n'
    _, ok_violations = check_text(ok, Path('ok.md'))
    assert ok_violations == []


def test_operatorname_in_inline_and_display_math_becomes_mathrm(tmp_path: Path) -> None:
    """\\operatorname and \\operatorname* inside math are rewritten to \\mathrm; code is ignored."""
    raw = (
        'Score $\\operatorname{clamp}(100(1 - \\sigma/\\lvert\\mu\\rvert), 0, 100)$.\n'
        'Also `\\operatorname{ignored}` and\n'
        '\n'
        '```latex\n'
        '$\\operatorname{fenced}(x)$\n'
        '```\n'
        '\n'
        '$$\n'
        'x^{\\ast} = \\operatorname*{arg\\,max} f(x) + \\operatorname {clip}(x)\n'
        '$$\n'
    )
    fixed, violations = check_text(raw, Path('op.md'))
    assert [v.code for v in violations] == ['operatorname-in-math', 'operatorname-in-math']
    assert fixed == (
        'Score $\\mathrm{clamp}(100(1 - \\sigma/\\lvert\\mu\\rvert), 0, 100)$.\n'
        'Also `\\operatorname{ignored}` and\n'
        '\n'
        '```latex\n'
        '$\\operatorname{fenced}(x)$\n'
        '```\n'
        '\n'
        '$$\n'
        'x^{\\ast} = \\mathrm{arg\\,max} f(x) + \\mathrm{clip}(x)\n'
        '$$\n'
    )
    refixed, second_violations = check_text(fixed, Path('op.md'))
    assert second_violations == []
    assert refixed == fixed

    md = tmp_path / 'op.md'
    md.write_text('Value $\\operatorname{clamp}(x, 0, 1)$.\n', encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 0
    assert main([str(md)]) == 0
    assert md.read_text(encoding='utf-8') == 'Value $\\mathrm{clamp}(x, 0, 1)$.\n'


def test_inline_math_paren_suffix_before_closing_paren_fails(tmp_path: Path) -> None:
    """Inline math ending in ) immediately followed by ) is rejected; safe forms pass."""
    bad = (
        'Boundary ($V_{\\text{buy}} = V(r_{\\text{tgt}}, 0)$):\n'
        'and drift in $q(\\theta)$) plus $f(x)$) and $a$ $f(y)$).\n'
    )
    fixed, violations = check_text(bad, Path('paren.md'))
    assert [v.code for v in violations] == ['inline-math-paren-suffix'] * 4
    assert [v.line_no for v in violations] == [1, 2, 2, 2]
    assert fixed == bad

    md = tmp_path / 'paren.md'
    md.write_text(bad, encoding='utf-8')
    assert main([str(md)]) == 1
    assert main(['--fix', str(md)]) == 1
    assert md.read_text(encoding='utf-8') == bad

    safe = (
        'Boundary $V_{\\text{buy}} = V(r_{\\text{tgt}}, 0)$, ($x$), ($V_{\\text{buy}}$), '
        '$x}$), `($f(x)$)` and $g(y)$.\n'
        '\n'
        '```markdown\n'
        '($f(x)$)\n'
        '```\n'
        '\n'
        '$$\n'
        'f(x)) \n'
        '$$\n'
    )
    _, safe_violations = check_text(safe, Path('safe.md'))
    assert safe_violations == []
