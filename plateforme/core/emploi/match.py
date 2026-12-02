"""The match between the profile and an offer: requirements read by rule, a score by formula
(ADR-080, R1). No model reads the offer for this, and no model gives the score.

Requirements come from the requirement lines of the offer (``core/emploi/offer.py``), with the
pack's lexicon (``core/emploi/lexicon.py``):

- skills and their synonyms (``competences``);
- « N ans d'expérience » (``experience``), compared with the total length of the profile's
  experiences, overlaps counted once, an ongoing one up to the month the offer was read;
- languages with a CECRL level or « courant », « bilingue », « natif », « notions »
  (``langues``);
- diplomas by level, « Bac+N » included (``diplome``);
- driving licences and mobility (``permis_mobilite``).

Each requirement is « requis » or « souhaité » (weight 1 or 1/2 within its category). A covered
requirement names the profile items that prove it; a requirement line where the lexicon finds
nothing is listed as « non évalué », never counted. The score is the weighted mean of the
categories the offer names, with the weights of ``config/emploi.yaml`` (« compétences d'abord »,
decision of the user of 02/12/2026); an offer where nothing is recognised has no score.

Not checked: the field of an experience (three years in another trade count), the meaning of a
line, a requirement the lexicon does not know.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.emploi.claims import CECRL_RANK
from core.emploi.lexicon import Lexicon, normalise
from core.emploi.offer import REQUIREMENT_SECTIONS, ParsedOffer
from core.emploi.profile import Formation, Profil
from core.verification.figures import Figure, count, plain

Category = Literal["competences", "experience", "langues", "diplome", "permis_mobilite"]
CATEGORIES: tuple[Category, ...] = (
    "competences",
    "experience",
    "langues",
    "diplome",
    "permis_mobilite",
)
DIPLOMA_RANK = {
    "CAP": 1,
    "BEP": 1,
    "Bac": 2,
    **{f"Bac+{n}": n + 2 for n in range(1, 9)},
}
LEVEL_WORDS = {"notions": "A2", "courant": "C1", "couramment": "C1", "bilingue": "C2"}
NATIVE_WORDS = ("natif", "native", "maternelle")
WISHED = Decimal("0.5")
MAX_UNASSESSED = 20
MAX_UNASSESSED_CHARS = 160
CUES = (
    "maitrise",
    "connaissance",
    "experience",
    "competence",
    "requis",
    "exige",
    "diplome",
    "formation",
    "niveau",
    "capacite",
    "aptitude",
    "savoir",
)
RULES = (
    "exigences lues par règle avec le lexique du pack, jamais par un modèle",
    "preuve : l'identifiant de l'élément du profil qui couvre l'exigence",
    "requis : poids 1 ; souhaité : poids 1/2 dans sa catégorie",
    "score : moyenne pondérée des catégories présentes dans l'offre (config/emploi.yaml)",
    "non évalué : exigence que le lexique ne connaît pas, listée sans être comptée",
)
_YEARS = (
    re.compile(r"\b(\d{1,2})(?: a \d{1,2})? ans? (?:minimum |au moins )?(?:d )?experiences?\b"),
    re.compile(
        r"\bexperiences? (?:de |d au moins |minimum (?:de )?|significative de |confirmee de )?"
        r"(\d{1,2})(?: a \d{1,2})? ans?\b"
    ),
)
_BAC = re.compile(r"\bbac ([1-8])\b")
_CECRL = re.compile(r"\b(A1|A2|B1|B2|C1|C2)\b")
_LICENCE = re.compile(r"\b(?i:permis)\s+([A-Z][A-Z0-9]{0,2})\b")


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    categorie: Category
    libelle: str
    requis: bool
    niveau: str | None = None  # CECRL, years, diploma level or licence category, as text


class Covered(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    exigence: Requirement
    preuves: tuple[str, ...]  # profile item ids, or « permis.B », « mobilite »


class Missing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    exigence: Requirement
    raison: str


class MatchReport(BaseModel):
    """What ``cv_offre`` returns; every number is a figure (R1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    couvertes: tuple[Covered, ...]
    manquantes: tuple[Missing, ...]
    non_evaluees: tuple[str, ...]
    score: Figure | None
    categories: dict[str, Figure]
    poids: dict[str, Figure]
    experience_profil: Figure
    exigences: Figure
    regles: tuple[str, ...]


@dataclass
class _Found:
    requis: bool
    niveau: str | None


def _rank(category: Category, level: str | None) -> int:
    if level is None:
        return 0
    if category == "langues":
        return CECRL_RANK[level]
    if category == "diplome":
        return DIPLOMA_RANK[level]
    if category == "experience":
        return int(level)
    return 0  # a licence category: one requirement per category, nothing to rank


def _line_requirements(line: str, lexicon: Lexicon) -> list[tuple[Category, str, str | None]]:
    flat = normalise(line)
    words = set(flat.split())
    found: list[tuple[Category, str, str | None]] = []
    terms = sorted(lexicon.terms(line), key=lambda t: (t.category, t.label))
    found += [("competences", t.label, None) for t in terms if t.category == "competence"]
    levels = [CECRL_RANK[level] for level in _CECRL.findall(line)]
    levels += [CECRL_RANK[level] for word, level in LEVEL_WORDS.items() if word in words]
    levels += [CECRL_RANK["maternelle"] for word in NATIVE_WORDS if word in words]
    level = next((k for k, v in CECRL_RANK.items() if v == max(levels)), None) if levels else None
    found += [("langues", t.label, level) for t in terms if t.category == "langue"]
    diplomas = [t.label for t in terms if t.category == "diplome"]
    diplomas += [f"Bac+{n}" for n in _BAC.findall(flat)]
    if any(label != "Bac" for label in diplomas):  # « bac » is also read inside « Bac+2 »
        diplomas = [label for label in diplomas if label != "Bac"]
    if diplomas:
        lowest = min(diplomas, key=lambda label: DIPLOMA_RANK[label])
        found.append(("diplome", f"diplôme {lowest}", lowest))
    years = [int(m.group(1)) for pattern in _YEARS for m in pattern.finditer(flat)]
    if years and min(years) > 0:
        found.append(("experience", _years(str(min(years))), str(min(years))))
    licences = [c for c in _LICENCE.findall(line) if c in lexicon.permis]
    found += [("permis_mobilite", f"permis {c}", c) for c in licences]
    if not licences and "permis" in words and "conduire" in words:
        found.append(("permis_mobilite", "permis de conduire", None))
    if words & {"mobilite", "deplacements", "deplacement"}:
        found.append(("permis_mobilite", "mobilité", None))
    return found


def requirements(offer: ParsedOffer, lexicon: Lexicon) -> tuple[list[Requirement], list[str]]:
    """The offer's requirements, merged (« requis » wins, the highest level wins), and its
    requirement lines the lexicon could not read."""
    merged: dict[tuple[Category, str], _Found] = {}
    unassessed: list[str] = []
    for section, line, wish in offer.requirement_lines():
        found = _line_requirements(line, lexicon)
        if not found:
            cue = any(word in normalise(line).split() for word in CUES)
            if section in REQUIREMENT_SECTIONS or cue:
                unassessed.append(line[:MAX_UNASSESSED_CHARS])
            continue
        for category, label, level in found:
            key = (category, label if category != "experience" else "experience")
            known = merged.get(key)
            if known is None:
                merged[key] = _Found(not wish, level)
                continue
            known.requis = known.requis or not wish
            if _rank(category, level) > _rank(category, known.niveau):
                known.niveau = level
    result = [
        Requirement(
            categorie=category,
            libelle=label if category != "experience" else _years(str(found.niveau)),
            requis=found.requis,
            niveau=found.niveau,
        )
        for (category, label), found in merged.items()
    ]
    order = {category: index for index, category in enumerate(CATEGORIES)}
    result.sort(key=lambda r: (order[r.categorie], r.libelle))
    return result, list(dict.fromkeys(unassessed))[:MAX_UNASSESSED]


def _month(value: str, *, end: bool = False) -> int:
    """Months since year 0; a year alone is its January, or its December for an end."""
    year, _, month = value.partition("-")
    return int(year) * 12 + (int(month) - 1 if month else 11 if end else 0)


def _years(count: str) -> str:
    return f"{count} an d'expérience" if count == "1" else f"{count} ans d'expérience"


def experience_months(profil: Profil, until: date) -> tuple[int, tuple[str, ...]]:
    """Months of experience, overlaps counted once, an ongoing job up to ``until``; and the
    experiences that count."""
    end_of_reading = until.year * 12 + until.month - 1
    spans = sorted(
        (
            _month(e.debut),
            min(_month(e.fin, end=True) if e.fin else end_of_reading, end_of_reading) + 1,
            e.id,
        )
        for e in profil.experiences
    )
    total, reach, ids = 0, None, []
    for start, end, item in spans:
        if end <= start:
            continue
        ids.append(item)
        if reach is None or start > reach:
            total += end - start
            reach = end
        elif end > reach:
            total += end - reach
            reach = end
    return total, tuple(ids)


def _cover(
    need: Requirement, profil: Profil, lexicon: Lexicon, months: int, worked: tuple[str, ...]
) -> tuple[str, ...] | str:
    """The proofs of ``need``, or why it is missing."""
    if need.categorie == "competences":
        label = need.libelle
        proofs = [c.id for c in profil.competences if _names(lexicon, c.libelle, label)]
        for experience in profil.experiences:
            if _names(lexicon, experience.poste, label):
                proofs.append(experience.id)
            proofs += [r.id for r in experience.resultats if _names(lexicon, r.texte, label)]
        proofs += [f.id for f in profil.formations if _names(lexicon, _formation(f), label)]
        return tuple(proofs) or "compétence absente du profil"
    if need.categorie == "langues":
        spoken = [lang for lang in profil.langues if _names(lexicon, lang.langue, need.libelle)]
        if not spoken:
            return "langue absente du profil"
        wanted = _rank("langues", need.niveau)
        good = [lang.id for lang in spoken if CECRL_RANK.get(lang.cecrl or "", 0) >= wanted]
        return tuple(good) or "niveau de langue inférieur à celui demandé"
    if need.categorie == "diplome":
        good = [
            f.id
            for f in profil.formations
            if _diploma_rank(f.niveau, f.diplome, lexicon) >= _rank("diplome", need.niveau)
        ]
        return tuple(good) or "niveau de diplôme inférieur à celui demandé"
    if need.categorie == "experience":
        enough = months >= 12 * _rank("experience", need.niveau)  # at least a year asked
        return worked if enough else "expérience totale inférieure à celle demandée"
    if need.niveau is not None:  # a licence category
        held = need.niveau in profil.permis
        return (f"permis.{need.niveau}",) if held else "permis absent du profil"
    if need.libelle == "mobilité":
        return ("mobilite",) if profil.mobilite else "mobilité absente du profil"
    return tuple(f"permis.{c}" for c in profil.permis) or "permis absent du profil"


def _names(lexicon: Lexicon, text: str, label: str) -> bool:
    return any(term.label == label for term in lexicon.terms(text))


def _formation(formation: Formation) -> str:
    return f"{formation.diplome} {formation.detail or ''}"


def _diploma_rank(level: str | None, title: str, lexicon: Lexicon) -> int:
    ranks = [DIPLOMA_RANK[level]] if level else []
    ranks += [DIPLOMA_RANK[t.label] for t in lexicon.terms(title) if t.category == "diplome"]
    return max(ranks, default=0)


def _score(value: Decimal, figure_id: str) -> Figure:
    rounded = value.quantize(Decimal("0.01"), ROUND_HALF_UP)
    return plain(figure_id, float(rounded), "score")


def match(
    profil: Profil,
    offer: ParsedOffer,
    lexicon: Lexicon,
    weights: Mapping[str, Decimal],
    read_on: date,
) -> MatchReport:
    """The covered, missing and unassessed requirements of ``offer`` and the score (R1)."""
    needs, unassessed = requirements(offer, lexicon)
    months, worked = experience_months(profil, read_on)
    covered: list[Covered] = []
    missing: list[Missing] = []
    totals: dict[Category, list[Decimal]] = {}
    for need in needs:
        weight = Decimal(1) if need.requis else WISHED
        found = _cover(need, profil, lexicon, months, worked)
        share = totals.setdefault(need.categorie, [Decimal(0), Decimal(0)])
        share[1] += weight
        if isinstance(found, tuple):
            covered.append(Covered(exigence=need, preuves=found))
            share[0] += weight
        else:
            missing.append(Missing(exigence=need, raison=found))
    ratios = {category: got / out for category, (got, out) in totals.items()}
    used = sum((weights[c] for c in ratios), Decimal(0))
    weighted = sum((weights[c] * r for c, r in ratios.items()), Decimal(0))
    score = _score(weighted / used, "cv_offre.score") if used > 0 else None
    return MatchReport(
        couvertes=tuple(covered),
        manquantes=tuple(missing),
        non_evaluees=tuple(unassessed),
        score=score,
        categories={c: _score(r, f"cv_offre.{c}") for c, r in ratios.items()},
        poids={c: _score(weights[c], f"cv_offre.poids.{c}") for c in CATEGORIES},
        experience_profil=plain(
            "cv_offre.experience_profil", round(months / 12, 1), "ans", 1, show_unit=True
        ),
        exigences=count("cv_offre.exigences", len(needs), "exigences"),
        regles=RULES,
    )


__all__ = [
    "CATEGORIES",
    "Category",
    "Covered",
    "MatchReport",
    "Missing",
    "Requirement",
    "experience_months",
    "match",
    "requirements",
]
