"""Check the position fallback against the full P/E figure in the index or HEAD."""

import argparse
import json
import subprocess
import sys
from typing import Any

from scripts.utils import strict_json


def _figure(revision: str, name: str) -> Any:
    content = subprocess.check_output(
        ["git", "show", f"{revision}:data/output/figures/{name}.json"], text=True
    )
    return strict_json.loads(content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Check the Git index before commit")
    revision = "" if parser.parse_args(argv).staged else "HEAD"
    try:
        full = _figure(revision, "pe_ratio")
        compact = _figure(revision, "forward_pe")
    except (subprocess.CalledProcessError, ValueError):
        print("Missing or invalid P/E figure", file=sys.stderr)
        return 1
    if (
        not isinstance(full, dict)
        or not isinstance(compact, dict)
        or json.dumps(full.get("forward_pe"), sort_keys=True) != json.dumps(compact, sort_keys=True)
    ):
        print("forward_pe.json must match pe_ratio.json's forward_pe object", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
