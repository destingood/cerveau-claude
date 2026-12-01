"""B364: the CI enforces the same full-coverage gate as `make test` (GATE_COVERAGE in the Makefile).

The CI used to list 9 modules against the Makefile's longer list, so a module added to the gate
was only checked on the user's PC. The two lists must stay identical; this test fails as soon as
one moves without the other.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
# GitHub reads workflows from the repository root; plateforme/.github/ is where the file goes once
# the platform has its own repository (D3).
WORKFLOWS = (ROOT.parent / ".github" / "workflows", ROOT / ".github" / "workflows")


def makefile_gate() -> list[str]:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    found = re.search(r"^GATE_COVERAGE\s*:=\s*(.+)$", text, re.MULTILINE)
    assert found, "GATE_COVERAGE is missing from the Makefile"
    return shlex.split(found.group(1))


def workflow() -> dict[str, object]:
    for folder in WORKFLOWS:
        path = folder / "plateforme.yml"
        if path.is_file():
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
            assert isinstance(loaded, dict)
            return loaded
    raise AssertionError("plateforme.yml not found in .github/workflows")


def ci_pytest_commands() -> list[list[str]]:
    jobs = workflow()["jobs"]
    assert isinstance(jobs, dict)
    commands = []
    for job in jobs.values():
        for step in job.get("steps", []):
            run = step.get("run")
            if isinstance(run, str) and run.split()[:3] == ["uv", "run", "pytest"]:
                commands.append(shlex.split(run)[3:])
    return commands


def test_the_ci_runs_the_tests_once_per_system() -> None:
    assert len(ci_pytest_commands()) == 1


def test_the_ci_enforces_the_makefile_coverage_gate() -> None:
    gate = makefile_gate()
    assert "--cov-fail-under=100" in gate and "--cov-branch" in gate
    (ci,) = ci_pytest_commands()
    assert ci == gate
