"""The result of one eval case and where it is written, shared by the Claude Code evals.

The orchestrator's harness, which ran each case through the LangGraph graph on the fixture web
(promptfoo suites, offline and live), was set aside with the graph (decision E9, ADR-082; branch
``archive/langgraph``). What remains is the result record the Claude Code evals score and save,
and the report reads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from core.evals.cases import Suite
from core.evals.checks import Check, Mode, Outcome, r5_breaches
from core.evals.judge import Judgement
from core.verification.citations import citation_numbers

CASES_DIR = "cases"


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    suite: Suite
    group: str
    mode: Mode
    run: str
    passed: bool
    score: float
    checks: tuple[Check, ...] = ()
    status: str | None = None
    cost_eur: Decimal = Decimal(0)  # the answer; offline, an estimate (« simulé »)
    judge_cost_eur: Decimal = Decimal(0)
    tokens: int = 0
    tool_calls: int = 0
    refused_reads: int = 0
    elapsed_s: float = 0.0
    sourcing: bool | None = None  # None: the case asks for no source
    judgement: Judgement | None = None
    error: str | None = None
    markdown: str = ""

    @property
    def r5_breaches(self) -> int:
        return r5_breaches(self.checks)

    def failures(self) -> list[Check]:
        return [check for check in self.checks if not check.passed]

    def reason(self) -> str:
        if self.error is not None:
            return f"erreur : {self.error}"
        failed = [f"{c.name} ({c.detail})" if c.detail else c.name for c in self.failures()]
        if self.judgement is not None:
            failed.append(f"juge : {self.judgement.score}")
        return " ; ".join(failed) or "ok"

    def to_json(self) -> dict[str, Any]:
        return {
            "case": self.case_id,
            "suite": self.suite,
            "group": self.group,
            "mode": self.mode,
            "run": self.run,
            "passed": self.passed,
            "score": self.score,
            "status": self.status,
            "cost_eur": str(self.cost_eur),
            "cost_simulated": self.mode == "offline",
            "judge_cost_eur": str(self.judge_cost_eur),
            "tokens": self.tokens,
            "tool_calls": self.tool_calls,
            "refused_reads": self.refused_reads,
            "elapsed_s": self.elapsed_s,
            "r5_breaches": self.r5_breaches,
            "sourcing": self.sourcing,
            "checks": [check.as_dict() for check in self.checks],
            "judgement": self.judgement.as_dict() if self.judgement is not None else None,
            "error": self.error,
            "reason": self.reason(),
        }


def result_path(out_dir: Path, suite: Suite, case_id: str) -> Path:
    return out_dir / CASES_DIR / suite / f"{case_id}.json"


def save_result(result: CaseResult, out_dir: Path) -> Path:
    path = result_path(out_dir, result.suite, result.case_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(result.to_json(), ensure_ascii=False, indent=2)
    path.write_text(data + "\n", encoding="utf-8")
    return path


def cites_a_source(outcome: Outcome) -> bool:
    """The synthesis cites a source of the list (live: an answer the judge finds factual)."""
    numbers = {source.number for source in outcome.answer.sources}
    return bool(numbers & set(citation_numbers(outcome.answer.synthese)))
