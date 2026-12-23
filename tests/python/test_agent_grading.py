"""Persist completed decisions only. Keep distinct attempts separate."""

import json
import subprocess
from unittest.mock import Mock

import pytest

from scripts.agents import grading


def test_resume_failure_without_reroll(tmp_path):
    plan = {"checker": "local", "seeds": [1]}
    rows = [{"files": {"a": "original"}, "cost": 2}]
    scope = grading.pin(tmp_path, plan, rows)
    launch = Mock(side_effect=[False, subprocess.TimeoutExpired("docker", 120), True, True, True])
    with grading.checkpoint(tmp_path, scope, "0"):
        assert not grading.check("ledger", launch)
        with pytest.raises(subprocess.TimeoutExpired):
            grading.check("resume", launch)
    assert scope == grading.pin(tmp_path, plan, rows)
    with grading.checkpoint(tmp_path, scope, "0"):
        assert not grading.check("ledger", launch)
        assert grading.check("resume", launch)
    with grading.checkpoint(tmp_path, scope, "1"):
        assert grading.check("ledger", launch)
    assert grading.check("ledger", launch)
    assert launch.call_count == 5
    with pytest.raises(ValueError, match="grading.json"):
        grading.pin(tmp_path, plan, [dict(rows[0], cost=0)])
    with pytest.raises(ValueError, match="grading.json"):
        grading.pin(tmp_path, dict(plan, seeds=[2]), rows)


def test_refuse_corrupted_cache(tmp_path):
    with grading.checkpoint(tmp_path, "inputs", "controls"):
        assert not grading.check("check", lambda: False)
        path = next(tmp_path.glob("check-*.json"))
        data = json.loads(path.read_text())
        path.write_text(json.dumps(dict(data, passed=True)))
        with pytest.raises(ValueError, match="checkpoint changed"):
            grading.check("check", lambda: True)
