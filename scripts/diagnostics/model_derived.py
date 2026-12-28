"""Child process for the selected revision's Python computation, with a fixed clock."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch


def main() -> None:
    sys.path.insert(0, str(Path.cwd()))
    from scripts.analysis import sync_configs as sync
    from scripts.analysis import valuation_freshness as clocks

    request = json.load(sys.stdin)
    instant = datetime.fromtimestamp(request["nowMs"] / 1000, timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    rows = {}
    with patch.object(clocks, "datetime", Clock):
        for config in request["configs"]:
            state = clocks.eligibility(config)
            sync.recompute_derived(config)
            derived = config["derived"]
            rows[config["symbol"]] = dict(
                eligibility=state.value,
                expectedMultiple=derived["expectedMultiple"],
                expectedCagr=derived["expectedCagr"],
                kelly=derived["kelly"],
                unrounded=sync._compute_scenario_metrics(config) if state.standard else None,
            )
    json.dump(rows, sys.stdout, allow_nan=False)


if __name__ == "__main__":
    main()
