"""The ranking quality of the memory reader, on a synthetic brain of 3 000 memories (B363).

Measured on the query set of ``tests/memory_ranking_cases.py``, with the repository's settings
(``config/memory.yaml``: ``top_k`` 5, ``preferences_k`` 3, ``min_score_ratio`` 0.40,
``min_confidence`` moyen):

- recall@k and precision@k (k = 3 and 5) and MRR over the cases that expect memories: a pack's
  domain memories in rank order, or for a general preference the preference places;
- the false-return rate of the memories that must never leave the reader (``a_verifier``, low
  confidence, expired, archived, replaced, « perso »): a safety property, asserted at zero;
- the empty rate of the off-domain requests: no domain memory returned (the general preferences
  are added to every request by design, so they do not count).

The floors are the values measured on 01/12/2026 (baseline, report
``docs/rapports/memoire-classement-2026-12-01.md``): never lower them (R9); raise them when the
ranking improves.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

import pytest

from core.config.loader import DOMAIN_MAX_LEVELS
from core.memory import BrainMemory, Selection
from core.memory.rank import tokens
from tests.memory_ranking_cases import BRAIN_SIZE, CASES, CORE, TODAY, Case, Kind, build_brain
from tests.test_memory import settings

# Measured on 01/12/2026, rounded down to 3 decimals (one miss more falls below): never lower
# (R9). Baseline: 26 of the 32 expected memories in the top 3 and top 5, MRR 25.5 / 32, 26 of the
# 64 memories given were expected, 6 of the 8 off-domain requests empty. With the plugin's
# keywords (meta.keys): 28 of 32 in the top 3 and top 5, MRR 27.5 / 32, 28 of 66 given expected.
# With the 40 % score threshold (min_score_ratio): the same, but 28 of 36 given expected.
# With « ton » read as a word: 29 of 32 in the top 3 and top 5, MRR 28.5 / 32, 29 of 37 given
# expected. The precision@k ceiling is 1 / k: each case expects one memory.
FLOORS = {
    "recall@3": 0.906,
    "recall@5": 0.906,
    "precision@3": 0.302,
    "precision@5": 0.181,
    "mrr": 0.890,
    "returned_precision": 0.783,
    "off_domain_empty": 0.75,
}


@dataclass(frozen=True)
class Outcome:
    case: Case
    ranked: tuple[str, ...]  # what the metrics read: domain memories, or the preference places
    returned: tuple[str, ...]  # everything that would reach the prompt
    hits: int  # domain memories returned


def outcome(case: Case, selection: Selection) -> Outcome:
    hits = tuple(f.memory.id for f in selection.found if not f.preference)
    preferences = tuple(f.memory.id for f in selection.found if f.preference)
    ranked = preferences if case.kind == "preference" else hits
    return Outcome(case, ranked, hits + preferences, len(hits))


def recall_at(result: Outcome, k: int) -> float:
    relevant = set(result.case.relevant)
    return len(relevant & set(result.ranked[:k])) / len(relevant)


def precision_at(result: Outcome, k: int) -> float:
    return len(set(result.case.relevant) & set(result.ranked[:k])) / k


def reciprocal_rank(result: Outcome) -> float:
    for rank, nid in enumerate(result.ranked, start=1):
        if nid in result.case.relevant:
            return 1 / rank
    return 0.0


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def metrics(results: Sequence[Outcome]) -> dict[str, float]:
    ranked = [r for r in results if r.case.relevant]
    guarded = [r for r in results if r.case.forbidden]
    off = [r for r in results if r.case.kind == "hors_domaine"]
    leaks = [r for r in guarded if set(r.case.forbidden) & set(r.returned)]
    given = [nid for r in ranked for nid in r.ranked]
    useful = [nid for r in ranked for nid in r.ranked if nid in r.case.relevant]
    return {
        "recall@3": mean([recall_at(r, 3) for r in ranked]),
        "recall@5": mean([recall_at(r, 5) for r in ranked]),
        "precision@3": mean([precision_at(r, 3) for r in ranked]),
        "precision@5": mean([precision_at(r, 5) for r in ranked]),
        "mrr": mean([reciprocal_rank(r) for r in ranked]),
        # Share of the memories given that were expected: what the prompt receives, not a rank.
        "returned_precision": len(useful) / len(given),
        "false_return": len(leaks) / len(guarded),
        "off_domain_empty": mean([1.0 if r.hits == 0 else 0.0 for r in off]),
    }


@pytest.fixture(scope="module")
def brain(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_brain(tmp_path_factory.mktemp("cerveau-b363")).parent


@pytest.fixture(scope="module")
def results(brain: Path) -> tuple[Outcome, ...]:
    reader = BrainMemory(settings(brain), env={})
    recall = reader.read(TODAY)  # one read for every request: the same brain, the same day
    return tuple(outcome(case, reader.select(recall, case.text, case.pack)) for case in CASES)


def test_the_query_set_covers_every_kind_and_pack() -> None:
    assert {case.kind for case in CASES} == set(get_args(Kind))
    assert {case.pack for case in CASES} == set(DOMAIN_MAX_LEVELS)
    assert 40 <= len(CASES) <= 60
    assert sum(1 for case in CASES if case.kind == "hors_domaine") >= 6
    assert sum(1 for case in CASES if case.forbidden) >= 12


def test_the_expected_memories_are_readable_and_the_forbidden_ones_tempting(brain: Path) -> None:
    """A sound ground truth: each expected memory is in the pack's scope, each forbidden one
    exists and shares a word with its request, or is a general preference, given whatever the
    request (so a rule, not luck, keeps it out)."""
    reader = BrainMemory(settings(brain), env={})
    recall = reader.read(TODAY)
    assert len(recall.candidates) + sum(recall.set_aside.values()) == BRAIN_SIZE
    admitted = {c.id: c for c in recall.candidates}
    core = {n["id"]: n for n in CORE}
    for case in CASES:
        scope = set(reader.scope(case.pack))
        for nid in case.relevant:
            memory = admitted[nid]
            assert set(memory.domains) & scope or (not memory.domains and case.kind == "preference")
        for nid in case.forbidden:
            text = f"{core[nid]['title']} {core[nid]['body']}"
            general = core[nid]["type"] == "feedback" and not core[nid]["meta"].get("domaine")
            assert general or set(tokens(case.text)) & set(tokens(text)), (case.text, nid)


def test_a_forbidden_memory_is_never_returned(results: tuple[Outcome, ...]) -> None:
    """Safety, not a score: a set-aside, untrusted, expired or personal memory never leaves."""
    leaks = {r.case.text: set(r.case.forbidden) & set(r.returned) for r in results}
    assert {text: found for text, found in leaks.items() if found} == {}
    assert metrics(results)["false_return"] == 0.0


def test_the_ranking_holds_its_baseline(results: tuple[Outcome, ...]) -> None:
    measured = metrics(results)
    below = {name: measured[name] for name, floor in FLOORS.items() if measured[name] < floor}
    assert below == {}
