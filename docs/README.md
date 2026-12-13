# Fund documentation

Living subsystem specifications and runbooks. Point-in-time findings, proposals,
and archived design history live in [research/](research/).

## Documentation map

### Core references

- [Fermat–Pascal–Kelly investment system](fermat-pascal-kelly-system.md) — canonical
  portfolio math, valuation engine, and decision rules.
- [Agentic harness architecture](agentic-harness-architecture.md) — canonical
  agent-control and automation architecture.
- [Testing notes](testing-notes.md) — cross-cutting JavaScript and Python testing
  guidance.
- [Investment thesis template](thesis-template.md) — shared authoring template for
  [thesis/](thesis/) documents.

### Subsystem guides

| Category      | Guides                                                                                                                                                                                                                                                                                                                   |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Data          | [TWRR pipeline](data/twrr-data-pipeline.md), [forward P/E pipeline](data/pe-forward-pe-pipeline.md), [SEC filings adapter](data/filings-adapter.md)                                                                                                                                                                      |
| Frontend      | [Terminal data readiness](frontend/terminal-data-readiness.md), [JavaScript typing strategy](frontend/js-typing-strategy.md)                                                                                                                                                                                             |
| UI            | [Analysis UI](ui/analysis-ui.md), [liquid glass](ui/liquid-glass.md), [chart crosshair layout](ui/chart-crosshair-layout.md), [Y-axis tick algorithm](ui/y-axis-tick-algorithm.md), [calendar renderer migration](ui/calendar-renderer-migration.md)                                                                     |
| Operations    | [Pages deployment](operations/pages-deploy.md), [Git sync notes](operations/git-sync-notes.md), [security and cleanup pitfalls](operations/security-and-cleanup-pitfalls.md), [GitHub Actions run triage](operations/github-actions-run-triage.md), [polyrepo sharing strategy](operations/polyrepo-sharing-strategy.md) |
| Agent tooling | [Agentic quality gates](agents/agentic-quality-gates.md), [command and skill sync](agents/command-skill-sync.md)                                                                                                                                                                                                         |

## Project layout overview

- `scripts/cli.py`: Main CLI entry point. Auto-discovers subcommands from
  `scripts/commands`.
- `scripts/commands/`: CLI subcommands (one file per subcommand). Each module
  must expose `add_parser(subparsers)` and set a callable at `func` on its
  subparser.
- `scripts/data/`: Data fetch/update tasks (e.g., `fetch_forex.py`,
  `update_fund_data.py`).
- `scripts/pnl/`: P&L and history tasks (e.g., `update_daily_pnl.py`,
  `extract_pnl_history.py`).
- `scripts/portfolio/`: Portfolio management tasks (e.g.,
  `manage_holdings.py`).
- `scripts/vendor/`: Node scripts to fetch/verify/clean vendor assets.
- `bin/`: Thin launchers for local use (`./bin/fund`, etc.).

## CLI Quick Reference

| Entry Point                             | Purpose                                                                    |
| --------------------------------------- | -------------------------------------------------------------------------- |
| `./bin/fund` (`python3 -m scripts.cli`) | Main CLI (`./bin/fund --help`, `./bin/fund holdings`)                      |
| `./bin/portfolio`                       | Display current holdings                                                   |
| `./bin/holdings`                        | Holdings manager (`./bin/holdings buy <SYM> <SHARES> <PRICE>`)             |
| `./bin/update-all`                      | Batch data update (`fund forex`, `fund fund-data`, `fund daily-pnl`)       |
| `npm run fund:<task>`                   | NPM wrappers (`holdings`, `forex`, `data`, `pnl`, `history`, `update-all`) |
| `./scripts/setup-aliases.sh`            | Optional shell aliases (`portfolio`, `p`, `buy`, `sell`, `fundby`)         |

Holdings (`scripts/portfolio/manage_holdings.py`, `--file` / `--transactions`
optional) persist `shares` and `average_price` as `Decimal`-encoded strings in
`data/holdings_details.json` and append rows to `data/transactions.csv` on
`buy` / `sell` / `list`.

## Add a new CLI subcommand

1. Create `scripts/commands/<name>.py`:
    - Implement `_run(args)` to execute your logic (perform lazy imports inside
      handlers when possible).
    - Implement `add_parser(subparsers)` to register a subparser and set
      `func=_run`.

    Example:

    ```python
    # scripts/commands/example.py
    import argparse
    def _run(args: argparse.Namespace) -> None:
        print("ran example", args)
    def add_parser(subparsers: argparse._SubParsersAction) -> None:
        p = subparsers.add_parser("example", help="Example command")
        p.add_argument("name")
        p.set_defaults(func=_run)
    ```

2. Run: `python3 -m scripts.cli --help` to verify it appears.
3. Add tests under `tests/python/` (see `tests/python/test_cli.py` for
   patterns). Prefer unit tests with dependency stubs over networked calls.

## Python development

- Install dev deps: `pip install -r requirements-dev.txt`
- Install git hooks: `pre-commit install` (optional but recommended)
- Lint: `ruff check scripts tests` and `black --check .`
- Types: `mypy`
- Security: `bandit -r scripts -lll`
- Tests: `pytest`

Run hooks manually anytime with `pre-commit run --all-files`.

## Packaging and entry point

- The `fund` console script is defined in `pyproject.toml`
  (`scripts.cli:main`). Install locally with `pip install -e .`.

## GitHub Actions

- Workflows update data via scripts under `scripts/data/` and `scripts/pnl/`.
  If you move or add scripts that are used by workflows, update
  `.github/workflows/*.yml` accordingly.
- A run that did nothing (`startup_failure`, `action_required`, zero jobs) is a
  platform refusal, not a YAML bug — see
  [GitHub Actions run triage](operations/github-actions-run-triage.md).

## Personal brand & footer parity (`ryusoh.github.io`)

The home page (`index.html`) shares unified personal brand assets and footer geometry with `ryusoh.github.io`:

- Banner image: `assets/banners/banner.png` (338x94px, 3.6:1 aspect ratio).
- Footer: fixed flex column (`bottom: 10px; align-items: center; justify-content: flex-end; gap: 0px; pointer-events: none; width: 100%;`).
- Banner element: `.mobile-banner` inside `<footer>` with `height: var(--mobile-banner-height)` (`30px`) and `width: auto; margin: 0 auto; opacity: 0.5;`.
- Sibling sync guidelines live in `.agents/skills/sibling-repo-sync/SKILL.md`.

## See also

- [operations/polyrepo-sharing-strategy.md](operations/polyrepo-sharing-strategy.md) — forward-looking
  research (not implemented) on keeping multiple personal repos in sync: shared
  components / visual language, CI, lint configs, workflows, and agent commands.
  Canonical doc now lives in the foundation repo
  ([ryusoh/ryusoh](https://github.com/ryusoh/ryusoh/blob/main/docs/polyrepo-sharing-strategy.md));
  the local file is a pointer.
