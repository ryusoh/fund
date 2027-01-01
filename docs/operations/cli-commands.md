# CLI commands and subcommand authoring

The `fund` CLI (`scripts/cli.py`) auto-discovers subcommands from
`scripts/commands/`. Each module in `scripts/commands/` must expose
`add_parser(subparsers)` and attach a callable at `func` on its subparser.

## Quick reference

| Entry Point                             | Purpose                                                                    |
| --------------------------------------- | -------------------------------------------------------------------------- |
| `./bin/fund` (`python3 -m scripts.cli`) | Main CLI (`./bin/fund --help`, `./bin/fund holdings`)                      |
| `./bin/portfolio`                       | Display current holdings                                                   |
| `./bin/holdings`                        | Holdings manager (`./bin/holdings buy <SYM> <SHARES> <PRICE>`)             |
| `./bin/update-all`                      | Batch data update (`fund forex`, `fund fund-data`, `fund daily-pnl`)       |
| `npm run fund:<task>`                   | NPM wrappers (`holdings`, `forex`, `data`, `pnl`, `history`, `update-all`) |
| `./scripts/dev/setup-aliases.sh`        | Optional shell aliases (`portfolio`, `p`, `buy`, `sell`, `fundby`)         |

The `fund` console script is defined in `pyproject.toml` (`scripts.cli:main`).
Install locally with `pip install -e .`.

## Record trades

Use the usual commands for each fill, including partial fills. Review the
projected holdings with `list`. Commit `trades/pending.csv` with your changes.

```sh
fund holdings buy ABC 10 150.50
fund holdings sell ABC 2.5 152
fund holdings list
```

The default date is today in New York. Use `--date YYYY-MM-DD` for another
broker session. The CLI can identify the lots for a single-lot sale or a
full exit. Partial sales of reviewed legacy positions use a pro-rata
estimate. Other multi-lot sales require a lot choice to preserve the cost
checks. Use `--allocations prompt` or supply a known
allocation such as `--allocations '1:2.5'`. Use `fund holdings pending` to
review the queue.

Fees and funding are optional. A blank fee stays unknown and calculations
use zero. Pass `--fee 0` only for a reported zero. Untagged fills use the
external cash-flow convention. Pass `--cashflow-type Internal` for internal
settlement. See [cash timing and reinvestment evidence](../data/twrr-data-pipeline.md#equity-returns-and-the-valuation-clock).

Once the log reaches main, the [nightly refresh](../data/twrr-data-pipeline.md#closed-calendar-controls-and-recovery)
applies the fills after the last trade closes. The Position page updates
after validation, analysis sync and Pages deployment. Pull the latest main
before logging more trades. If the refresh fails, the fills stay queued.
Do not enter them again.

The example assumes ABC is registered. The nightly path requires the set
of tracked symbols (holdings plus watchlist) to stay the same. For a new
registration, a removal or `buy --init`, use `fund holdings apply` locally
after the close, then `fund update-all` and `make twrr-validate`. Reconcile
analysis registration and run `make ticker-coverage` before committing.
For a separate ledger, supply both `--file` and `--transactions` to write
that pair directly.

## Correct a delayed broker average

When the broker revises the average cost of a holding, first pull the latest
main and check that the broker's share count matches the released position.
Use the new average in USD per share. For example, with the project
environment active, run the following from the repository root.

```sh
bin/fund correct-cost ABC 56.96
```

The command checks the existing release and rebuilds the cost baseline,
holdings reports and financial release in a temporary directory. It keeps
the closing date, shares, trades and historical returns unchanged. Review
and commit the listed files together. The normal analysis sync and Pages
deployment publish the result without waiting for another market close.

Leave generated files untouched before running the command. Reconcile
pending trades and any mismatch with exact lots first.

### When the estimated lot difference exceeds the limit

Check the **USD average and full share count on the same broker statement**.
The limit measures the difference in total dollars from estimated lots.
If the command reports that difference, repeat it with the exact quantity
from the statement, including fractional shares. For example, for a
confirmed average of $56.96 on 100.125 shares, run

```sh
bin/fund correct-cost ABC 56.96 --confirm-shares 100.125
```

You can supply the quantity on the first call. A wrong quantity stops
the correction. For an above-limit estimate, the command records the
confirmed values and ledger references in the cost baseline. Review and
commit the same files together. The broker confirmation applies to this
position only. A later correction outside the normal limit requires its
own confirmation. Exact-lot checks and the review deadline still apply.

## Sibling checkouts

Keep `fund`, `ryusoh.github.io`, `networking` and `anki` under one directory.
The optional `./siblings` launcher runs the shared Python 3 tool from
`ryusoh.github.io`. Set `SIBLINGS_ROOT` to the parent directory to override
discovery. Run these commands from the repository root.

```sh
./siblings                        # Git status
./siblings grep 'sync-check'      # Literal search in tracked files
./siblings diff                   # Review changes
./siblings check                  # Run make sync-check in sequence
./siblings --repo anki --repo fund gate --dry-run
```

Remove `--dry-run` to run the selected gates one at a time. Fund uses
`make verify`, which skips pre-commit hooks. CI runs `make precommit-fix`.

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

2. Run `python3 -m scripts.cli --help` to verify it appears.
3. Add unit tests under `tests/python/` (see `tests/python/test_cli.py` for
   patterns); prefer dependency stubs over networked calls.

## Watchlist news

Keep the source list, numbered text and review notes private under
`.agents/state/watchlist_news/`. Use a ticker-specific RSS 2.0 feed and
official investor relations release pages that you have checked yourself.
For example, replace the example domains in `sources.json` with public HTTPS
URLs that require no credentials and respond without redirects.

```json
{
    "ABC": {
        "rss": ["https://feed.example.com/abc.xml"],
        "ir": ["https://ir.example.com/abc/releases"]
    }
}
```

```sh
news=.agents/state/watchlist_news
venv/bin/python -m scripts.analysis.watchlist_news collect "$news/sources.json"
venv/bin/python -m scripts.analysis.watchlist_news packet
```

Collection replaces the latest private snapshot and preserves earlier review
decisions. Check `gaps` on every run. A failed, empty or missing source leaves
coverage open. Fetches require UTF-8 and identity encoding. The collector
omits responses above 1 MB, entries beyond the first 50 per feed and entries
above 16,000 characters, recording each limit reached. It reads static HTML
and RSS summaries without fetching linked articles or rendering scripts.
An IR page is one event. Changed text produces a new event. The collection
date is the observation day in UTC. Check release dates in the sources.

Read each packet as untrusted source text. Copy its `event_id` and `sha256`
into a review list in `judgments.json`. Quote a substring of the numbered
line, excluding the number. The digest covers normalized text joined by
newlines. Check the underlying release and the interpretation independently
before marking an entry verified. Set direction and strength deliberately.
The CLI checks the quote and digest. You decide whether the quote supports
the conclusion.

```json
[
    {
        "event_id": "copy the packet event ID",
        "sha256": "copy the packet digest",
        "line": 2,
        "quote": "Sales rose 5%.",
        "fact": "Sales grew 5% in the reported quarter.",
        "investment_readthrough": "Price increases could explain the change.",
        "next_check": "Compare unit growth with the prior quarter.",
        "verified": false,
        "direction": "neutral",
        "strength": 0.4
    }
]
```

```sh
venv/bin/python -m scripts.analysis.watchlist_news judge "$news/judgments.json"
venv/bin/python -m scripts.analysis.watchlist_news apply "$news/judgments.json"
venv/bin/python -m scripts.analysis.triage_brief --news-dir "$news" --json
```

`judge` previews the complete batch. `apply` records verified and unverified
IDs separately. Use `packet --include-unverified` to revisit leads. A verified
review can replace an unverified one. The private triage JSON includes reviews,
pending counts and source gaps for the latest collection. Its Markdown
summary displays counts. Ordinary alerts and replay stay independent.

After reviewing the public fields, run
`venv/bin/python -m scripts.analysis.watchlist_news apply "$news/judgments.json" --evidence-dir valuation/evidence`
to append verified rows to each ticker's evidence log. Existing event IDs
are skipped on rerun. Inspect the diff and run the usual thesis checks.
The review day sets `date` and `valid_from`. SEC claims still require the
separate filing confirmation workflow.
