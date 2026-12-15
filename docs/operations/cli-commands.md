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
| `./scripts/setup-aliases.sh`            | Optional shell aliases (`portfolio`, `p`, `buy`, `sell`, `fundby`)         |

Holdings (`scripts/portfolio/manage_holdings.py`, `--file` / `--transactions`
optional) persist `shares` and `average_price` as `Decimal`-encoded strings in
`data/holdings_details.json` and append rows to `data/transactions.csv` on
`buy` / `sell` / `list`.

The `fund` console script is defined in `pyproject.toml` (`scripts.cli:main`).
Install locally with `pip install -e .`.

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
