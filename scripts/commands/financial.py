"""Read-only valuation reports, using the project's Python environment."""

import argparse
import subprocess
import sys
from pathlib import Path


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    pilot = subparsers.add_parser(
        "anet-pilot", help="Replay the frozen ANET valuation study offline"
    )
    pilot.set_defaults(func=_pilot)
    for name, help_text in [
        ("explain", "Trace a published ticker through valuation, sizing and the decision gates"),
        ("impact", "Compare an ancestor's engines with the working tree on frozen inputs"),
    ]:
        cli = subparsers.add_parser(name, help=help_text)
        if name == "impact":
            cli.add_argument("--base", required=True, help="Trusted local ancestor, e.g. main")
        else:
            cli.add_argument("ticker")
        cli.add_argument("--as-of", help="ISO timestamp with offset, at or after snapshot capture")
        cli.set_defaults(func=_run)


def _pilot(args: argparse.Namespace) -> None:
    python = Path("venv/bin/python")
    program = str(python) if python.is_file() else sys.executable
    subprocess.run([program, "-m", "scripts.analysis.anet_pilot"], check=True)


def _run(args: argparse.Namespace) -> None:
    python = Path("venv/bin/python")
    program = str(python) if python.is_file() else sys.executable
    command = [program, "-m", "scripts.diagnostics.model_report", args.command]
    command.append(args.base if args.command == "impact" else args.ticker)
    if args.as_of is not None:
        command.append(args.as_of)
    result = subprocess.run(command)
    if result.returncode:
        raise SystemExit(result.returncode)
