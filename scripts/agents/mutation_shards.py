"""Plan, resume and verify the Python matrix in mutation-testing.yml."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from importlib import import_module
from math import ceil
from pathlib import Path

ROOT = Path("mutants")
PLAN = ROOT / "plan.json"
STATS = "mutmut-cicd-stats.json"
RESULTS = "mutmut-results.txt"


def fingerprint(names: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()


def assign(costs: dict[str, float]) -> tuple[int, dict[str, int]]:
    """Stripe expensive mutants across runners, including those in one large function."""
    # Every running shard needs a test association for mutmut's import-path check.
    covered = sum(cost >= 0 for cost in costs.values())
    count = min(16, ceil(len(costs) / 7500), max(1, covered))
    ordered = sorted(costs, key=lambda key: (-costs[key], key))
    return count, {key: i % count for i, key in enumerate(ordered)}


def prepare(filters: list[str]) -> None:
    """Run the generation and stats phases of the workflow's pinned mutmut once."""
    if not filters:
        raise ValueError("Refusing an unscoped mutation run")
    mm = import_module("mutmut.__main__")
    workers = os.cpu_count() or 1
    mm.set_mutant_under_test("mutant_generation")
    ROOT.mkdir(exist_ok=True)
    mm.copy_src_dir()
    mm.copy_also_copy_files()
    mm.setup_source_paths()
    mm.store_lines_covered_by_tests()
    mm.create_mutants(workers)
    runner = mm.get_mutant_runner(workers)
    mm.collect_or_load_stats(runner, apply_config_invalidation=True)
    selected, files = mm.collect_source_file_mutation_data(mutant_names=filters)
    mm._check_test_to_mutant_associations(files)
    tests = mm.state().tests_by_mangled_function_name
    costs = {
        key: (
            mm.estimated_worst_case_time(key)
            if tests.get(mm.mangled_name_from_mutant_name(key))
            else -1
        )
        for _, key, _ in selected
    }
    if not costs or len(costs) != len(selected):
        raise ValueError("Expected distinct matching mutants")
    uncovered = max(costs.values()) < 0
    if uncovered:
        # A valid unmapped scope fails mutmut's association check after partitioning.
        # Run its clean and forced-failure controls here with the full mapping.
        mm.set_mutant_under_test("")
        if runner.run_clean_tests(tests=mm.tests_for_mutant_names(filters)) != 0:
            raise RuntimeError("Clean tests failed")
        mm.run_forced_fail_test(runner)
    count, assignment = assign(costs)
    plan = {
        path: {
            "hashes": data.hash_by_function_name,
            "shards": {k: assignment[k] for k in data.exit_code_by_key if k in assignment},
        }
        for path, data in files.items()
    }
    # Function-level mapping identifies a sole candidate, without claiming it killed a mutant.
    functions = {mm.mangled_name_from_mutant_name(key) for key in costs}
    single = {
        name: next(iter(ids)) for name, ids in tests.items() if name in functions and len(ids) == 1
    }
    PLAN.write_text(
        json.dumps({"files": plan, "uncovered": uncovered, "singleTests": single}), encoding="utf-8"
    )
    print(f"Selected {len(costs)} mutants across {count} shards")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        print(f"shards={json.dumps(list(range(count)))}", file=output)
        print(f"digest={fingerprint(list(costs))}", file=output)


def stage(index: int) -> None:
    """Limit the native work queue to this shard, retaining same-run checkpoints."""
    data_type = import_module("mutmut.mutation.data").SourceFileMutationData
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    total = 0
    for path, info in plan["files"].items():
        source = ROOT / path
        if not source.is_file():
            raise FileNotFoundError(source)
        data = data_type(path=path)
        data.load()
        data.hash_by_function_name = info["hashes"]
        # Exit 2 records an interrupted check. The native runner skips any non-null code.
        completed = {k: v for k, v in data.exit_code_by_key.items() if v != 2}
        data.exit_code_by_key = {
            # mutmut 3.10 uses exit code 33 for a mutant without associated tests.
            key: 33 if plan["uncovered"] else completed.get(key)
            for key, shard in info["shards"].items()
            if shard == index
        }
        total += len(data.exit_code_by_key)
        data.save()
        # mutmut regenerates a file (and all its keys) unless its copy is newer.
        source.touch()
    if not total:
        raise ValueError(f"Empty shard {index}")
    print(f"Shard {index} has {total} mutants")
    if plan["uncovered"]:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            print("uncovered=true", file=output)


def merge(digest: str) -> None:
    """Publish only a complete partition. Native exports include all checked statuses."""
    totals: Counter[str] = Counter()
    names: list[str] = []
    details: list[str] = []
    # download-artifact v8 extracts a single match directly into the destination.
    root = Path("parts")
    parts = sorted(root.glob("mutmut-part-*"))
    if (root / STATS).exists() or (root / RESULTS).exists():
        parts.append(root)
    for part in parts:
        stats = json.loads((part / STATS).read_text(encoding="utf-8"))
        lines = (part / RESULTS).read_text(encoding="utf-8").splitlines()
        if len(lines) != stats["total"]:
            raise ValueError(f"Inconsistent total in {part}")
        counts: Counter[str] = Counter()
        for line in lines:
            key, status = line.strip().rsplit(": ", 1)
            if status in {"not checked", "check was interrupted by user"}:
                raise ValueError(f"Incomplete result for {key}")
            counts[status.replace(" ", "_")] += 1
            names.append(key)
            if status != "killed":
                details.append(line)
        if any(stats.get(name) != value for name, value in counts.items()) or sum(
            value for name, value in stats.items() if name != "total"
        ) != len(lines):
            raise ValueError(f"Inconsistent counts in {part}")
        totals.update(stats)
    if not names or fingerprint(names) != digest:
        raise ValueError("Missing, duplicate or unexpected mutant results")
    ROOT.mkdir(exist_ok=True)
    (ROOT / STATS).write_text(json.dumps(totals, indent=4) + "\n", encoding="utf-8")
    (ROOT / RESULTS).write_text("".join(f"{line}\n" for line in sorted(details)), encoding="utf-8")


def main(args: list[str]) -> None:
    match args:
        case ["prepare"]:
            prepare(os.environ["PY_SCOPE"].split())
        case ["stage", index]:
            stage(int(index))
        case ["merge", digest]:
            merge(digest)
        case _:
            sys.exit("Expected prepare, stage INDEX or merge DIGEST")


if __name__ == "__main__":
    main(sys.argv[1:])
