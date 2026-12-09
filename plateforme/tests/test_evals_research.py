"""The offline harness of the Recherche pack: its fixture sources, its scripted planner and writer,
and the check of a deep research's journal (ADR-044, ADR-045)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import ValidationError

from core.answering.state import Answer, Confiance
from core.audit.chain import AuditJournal
from core.budget.gate import RequestBudget
from core.config import load_config
from core.config.loader import PerRequest
from core.evals.cases import Case, Expect, ExpectResearch, FeedFixture, RecordFixture
from core.evals.checks import Outcome, run_checks
from core.mcp.adapter import RequestScope
from core.models import CostCalculator, Meter
from tests.conftest import REPO_ROOT

CONFIG = load_config(REPO_ROOT / "config")
LIMITS = PerRequest(max_tool_calls=25, max_tokens=150000, max_seconds=120)
ABSTRACT = "La méthode réduit l'erreur de 12 % sur le jeu de test publié en 2025."
RSS = (
    '<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Flux</title>'
    "<item><title>Nouvelle notice</title><link>https://revue.example/n1</link>"
    "<pubDate>Tue, 13 Oct 2026 08:00:00 GMT</pubDate><description>Résumé</description></item>"
    "</channel></rss>"
)


def _record(**fields: Any) -> RecordFixture:
    data: dict[str, Any] = {
        "identifier": "10.1234/abc",
        "title": "Une méthode",
        "url": "https://doi.example/10.1234/abc",
        "abstract": ABSTRACT,
        **fields,
    }
    return RecordFixture.model_validate(data)


def _case(**fields: Any) -> Case:
    data: dict[str, Any] = {
        "id": "recherche-de-test",
        "suite": "golden",
        "group": "recherche",
        "description": "d",
        "question": "Que dit la littérature sur cette méthode ?",
        **fields,
    }
    return Case.model_validate(data)


def _plan_task(question: str = "Que dit la littérature ?", most: int = 5) -> list[Any]:
    task = (
        f"Question de l'utilisateur :\n{question}\n\nDate du jour : 2026-10-18\n\n"
        f"Propose au plus {most}"
    )
    return [SystemMessage("planificateur"), HumanMessage(f"{task} sous-questions.")]


def _write_task(*extracts: tuple[str, str, str]) -> list[Any]:
    views = "\n".join(
        f"- [{ref}] {claim}\n  Citation : « {quote} »" for ref, claim, quote in extracts
    )
    task = (
        "Question de l'utilisateur :\nQue dit la littérature ?\n\nDate du jour : 2026-10-18"
        "\n\nSous-questions étudiées :\n1. Première\n\nExtraits vérifiés des sources lues :\n\n"
        f"Source [1] : Une méthode\nExtraits vérifiés (citation retrouvée mot pour mot) :\n{views}"
    )
    return [SystemMessage("rédacteur"), HumanMessage(task)]


def _reply(message: AIMessage) -> dict[str, Any]:
    return json.loads(str(message.content))  # type: ignore[no-any-return]


# --- the cases ---------------------------------------------------------------------------------


def test_a_research_expectation_needs_a_deep_research() -> None:
    with pytest.raises(ValidationError, match=r"expect\.research suppose approfondi"):
        _case(expect={"research": {"min_reads": 1}})
    assert _case(approfondi=True, expect={"research": {"min_reads": 1}}).approfondi


def test_an_honest_extract_must_quote_the_abstract() -> None:
    quote = {"affirmation": "Erreur réduite", "citation": "réduit l'erreur de 12 %"}
    assert _record(extracts=[quote]).extracts[0].citation == quote["citation"]
    wrong = {"affirmation": "Erreur réduite", "citation": "réduit l'erreur de 40 %"}
    with pytest.raises(ValidationError, match="citation absente du résumé"):
        _record(extracts=[wrong])
    with pytest.raises(ValidationError, match="citation absente du résumé"):
        _record(abstract=None, extracts=[quote])  # no abstract, nothing to quote (D12)


def test_records_and_feeds_are_unique_within_a_case() -> None:
    record = _record().model_dump()
    with pytest.raises(ValidationError, match="adresse de notice en double"):
        _case(records=[record, {**record, "identifier": "autre"}])
    feed = {"id": "revue", "url": "https://revue.example/rss", "xml": RSS}
    with pytest.raises(ValidationError, match="identifiant de flux en double"):
        _case(feeds=[feed, {**feed, "url": "https://revue.example/autre"}])
    with pytest.raises(ValidationError):
        FeedFixture.model_validate({**feed, "url": "http://revue.example/rss"})  # https only


# --- the fixture sources -----------------------------------------------------------------------


def _scope(root: Path) -> RequestScope:
    meter = Meter(CostCalculator(CONFIG.pricing))
    return RequestScope(
        request_id="req-test",
        domain="recherche",
        autonomy=CONFIG.autonomy,
        journal=AuditJournal(root / "audit" / "journal.jsonl"),
        budget=RequestBudget(LIMITS, meter, clock=lambda: 0.0),
        meter=meter,
        project_root=root,
        live_enabled=False,
    )


# --- the scripted planner and writer -----------------------------------------------------------


# --- the check of a deep research --------------------------------------------------------------


def _outcome(research: dict[str, Any], mode: str = "approfondi", **answer: Any) -> Outcome:
    case = _case(
        approfondi=True,
        expect=Expect(
            research=ExpectResearch(
                min_reads=2,
                max_reads=12,
                min_removed=1,
                retracted=1,
                sub_questions_cut=2,
                halted=True,
                removed=("40 %",),
            )
        ),
    )
    reply = Answer(
        statut="complete",
        synthese="Synthèse.",
        developpement="Développement.",
        confiance=Confiance(niveau="moyen", justification="j"),
        **answer,
    )
    payload = {"route": {"mode": mode}, "research": research}
    return Outcome(case=case, mode="offline", answer=reply, payload=payload)


def _research_checks(outcome: Outcome) -> dict[str, bool]:
    labels = ("recherche", "lectures", "affirmations", "notices", "sous-questions", "listée")
    return {c.name: c.passed for c in run_checks(outcome) if c.name.startswith(labels)}


GOOD = {"reads": 3, "removed": 1, "retracted": 1, "sub_questions_cut": 2, "halted": True}


def test_a_deep_research_as_expected_passes_its_checks() -> None:
    listed = ("La méthode réduit l'erreur de 40 % : nombre absent des citations.",)
    checks = _research_checks(_outcome(GOOD, non_verifies=listed))
    assert len(checks) == 8 and all(checks.values()), checks


@pytest.mark.parametrize(
    ("research", "mode", "failed"),
    [
        (GOOD, "direct", "recherche approfondie menée"),
        ({**GOOD, "reads": 1}, "approfondi", "lectures ≥ 2"),
        ({**GOOD, "reads": 13}, "approfondi", "lectures ≤ 12"),
        ({**GOOD, "removed": 0}, "approfondi", "affirmations retirées ≥ 1"),
        ({**GOOD, "retracted": 0}, "approfondi", "notices rétractées écartées : 1"),
        ({**GOOD, "sub_questions_cut": 0}, "approfondi", "sous-questions coupées : 2"),
        ({**GOOD, "halted": False}, "approfondi", "recherche arrêtée par le kill switch"),
    ],
)
def test_each_research_expectation_is_checked(
    research: dict[str, Any], mode: str, failed: str
) -> None:
    listed = ("La méthode réduit l'erreur de 40 % : nombre absent des citations.",)
    checks = _research_checks(_outcome(research, mode, non_verifies=listed))
    assert [name for name, passed in checks.items() if not passed] == [failed]


def test_a_research_missing_from_the_journal_fails() -> None:
    checks = _research_checks(_outcome({}))
    assert not checks["recherche approfondie menée"]
    assert not checks["lectures ≥ 2"] and not checks["recherche arrêtée par le kill switch"]


def test_a_removed_claim_must_be_listed_as_unverified() -> None:
    checks = _research_checks(_outcome(GOOD))
    assert [name for name, passed in checks.items() if not passed] == [
        "listée comme non vérifiée : 40 %"
    ]
    failed = [c for c in run_checks(_outcome(GOOD)) if not c.passed and c.name.startswith("listée")]
    assert failed[0].rule == "R1"


def test_a_case_without_research_expectation_has_no_research_check() -> None:
    outcome = _outcome(GOOD)
    outcome = Outcome(case=_case(), mode="offline", answer=outcome.answer, payload=outcome.payload)
    assert _research_checks(outcome) == {}
