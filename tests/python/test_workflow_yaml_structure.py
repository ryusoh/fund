"""Every workflow file must parse the way GitHub parses it: no duplicate keys.

GitHub rejects duplicate mapping keys, and a rejected file only shows up as a
`startup_failure` run with zero jobs and no logs. PyYAML's default loader
silently keeps the last duplicate, so this gate uses a strict loader.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

WORKFLOWS_DIR = Path(".github/workflows")
WORKFLOW_GLOBS = ("*.yml", "*.yaml")


class DuplicateKeyError(ValueError):
    """Raised when a workflow mapping repeats a key."""


class StrictLoader(yaml.SafeLoader):
    """`yaml.SafeLoader` that rejects duplicate mapping keys."""


def _no_duplicate_keys(loader: StrictLoader, node: Any, deep: bool = False) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise DuplicateKeyError(f"duplicate key: {key!r}")
        seen.add(key)
    return dict(yaml.SafeLoader.construct_mapping(loader, node, deep))


StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicate_keys)


def _workflow_files() -> list[Path]:
    if not WORKFLOWS_DIR.is_dir():
        pytest.skip("workflows directory not found")
    files: list[Path] = []
    for pattern in WORKFLOW_GLOBS:
        files.extend(sorted(WORKFLOWS_DIR.glob(pattern)))
    return files


def _load(path: Path) -> dict[Any, Any]:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=StrictLoader)
    assert isinstance(data, dict), f"{path.name} is not a mapping"
    return data


def _triggers(data: dict[Any, Any]) -> dict[Any, Any]:
    # YAML 1.1 parses the bare key `on:` as boolean True.
    triggers = data.get("on", data.get(True))
    assert triggers is not None, "missing `on:` trigger block"
    assert isinstance(triggers, dict), "`on:` must be a mapping"
    return triggers


def test_workflows_parse_without_duplicate_keys() -> None:
    """A duplicated key (e.g. two `steps:` blocks) ships as a zero-job startup_failure."""
    files = _workflow_files()
    assert files, "no workflow files found"
    for path in files:
        _load(path)


def test_workflows_declare_triggers_and_jobs() -> None:
    """Each file must declare at least one trigger and one runnable job."""
    for path in _workflow_files():
        data = _load(path)
        assert _triggers(data), f"{path.name} declares no triggers"
        jobs = data.get("jobs") or {}
        assert jobs, f"{path.name} declares no jobs"
        for name, job in jobs.items():
            assert isinstance(job, dict), f"{path.name}:{name} is not a mapping"
            runnable = "uses" in job or ("runs-on" in job and "steps" in job)
            assert runnable, f"{path.name}:{name} needs `uses`, or `runs-on` + `steps`"


def test_strict_loader_rejects_duplicate_keys() -> None:
    """Guard the loader itself: the gate is worthless if PyYAML tolerates duplicates."""
    with pytest.raises(DuplicateKeyError):
        yaml.load("jobs:\n  a: 1\n  a: 2\n", Loader=StrictLoader)


def test_analysis_sync_pushes_to_checkout_remote() -> None:
    """A lone HEAD:main argument is interpreted as an SSH destination."""
    steps = _load(WORKFLOWS_DIR / "analysis-sync.yml")["jobs"]["sync"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "autocommit")
    push = "git push origin HEAD:main"
    assert push in script
    assert script.index("risk_alerts --check-inputs") < script.index(push)
    assert (
        script.index("for i in")
        < script.index("scripts.analysis.ticker_coverage")
        < script.index(push)
    )


def test_analysis_validates_inputs_before_any_rewrite_and_after_sync() -> None:
    steps = _load(WORKFLOWS_DIR / "analysis-sync.yml")["jobs"]["sync"]["steps"]
    script = next(
        step["run"] for step in steps if "scripts.analysis.sync_configs" in step.get("run", "")
    )
    validation = "python -m scripts.agents.validate_data_schemas"
    assert script.index(validation) < script.index("scripts.analysis.event_scanner")
    assert (
        script.index("scripts.analysis.sync_configs")
        < script.index("scripts.analysis.ticker_coverage")
        < script.rindex(validation)
    )
