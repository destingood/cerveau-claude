"""The emploi pack's lexicon: skills, diplomas and languages, each with its synonyms (ADR-078).

The truthfulness check reads it to find, in a text the model wrote, every skill, diploma level or
language it claims. A term is known by its canonical label: « master » and « Bac+5 » are one
diploma, « anglais » and « anglophone » one language. Matching ignores case, accents and
punctuation, on whole words. The lexicon is a starting list, not the whole world: a term it does
not know is not checked, which the pack's prompt and its evals say (R12).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

LEXICON_PATH = (
    Path(__file__).resolve().parents[2] / "domain_packs" / "emploi" / "knowledge" / "lexique.yaml"
)
Category = Literal["competence", "diplome", "langue"]
CATEGORIES: tuple[Category, ...] = ("competence", "diplome", "langue")
_NOT_WORD = re.compile(r"[^0-9a-z]+")
Label = Annotated[str, Field(min_length=1, max_length=80)]


class LexiconError(Exception):
    """The lexicon file is missing or malformed."""


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    libelle: Label
    synonymes: tuple[Label, ...] = Field(default=(), max_length=30)


class LexiconFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    competences: tuple[Entry, ...] = Field(min_length=1)
    diplomes: tuple[Entry, ...] = Field(min_length=1)
    langues: tuple[Entry, ...] = Field(min_length=1)
    cecrl: tuple[Literal["A1", "A2", "B1", "B2", "C1", "C2"], ...] = Field(min_length=6)
    permis: tuple[Label, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _each_form_once(self) -> LexiconFile:
        seen: set[str] = set()
        for group in (self.competences, self.diplomes, self.langues):
            for entry in group:
                for form in (entry.libelle, *entry.synonymes):
                    key = normalise(form)
                    if not key:
                        raise ValueError("forme vide une fois normalisée")
                    if key in seen:
                        raise ValueError(f"forme en double : {form}")
                    seen.add(key)
        return self


def normalise(text: str) -> str:
    """Lower case, no accent, words separated by one space: « Bac+5 » → « bac 5 »."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return " ".join(_NOT_WORD.sub(" ", plain).split())


@dataclass(frozen=True)
class Term:
    category: Category
    label: str


@dataclass(frozen=True)
class Lexicon:
    forms: tuple[tuple[str, Term], ...]  # normalised form, term; longest forms first
    permis: frozenset[str] = frozenset()  # the driving licence categories (core/emploi/claims.py)

    def terms(self, text: str) -> set[Term]:
        """The terms ``text`` names, each by its canonical label."""
        padded = f" {normalise(text)} "
        return {term for form, term in self.forms if f" {form} " in padded}

    def terms_of(self, texts: Iterable[str]) -> set[Term]:
        found: set[Term] = set()
        for text in texts:
            found |= self.terms(text)
        return found


def build(data: LexiconFile) -> Lexicon:
    forms: list[tuple[str, Term]] = []
    groups: tuple[tuple[Category, tuple[Entry, ...]], ...] = (
        ("competence", data.competences),
        ("diplome", data.diplomes),
        ("langue", data.langues),
    )
    for category, entries in groups:
        for entry in entries:
            term = Term(category, entry.libelle)
            forms += [(normalise(form), term) for form in (entry.libelle, *entry.synonymes)]
    forms.sort(key=lambda item: (-len(item[0]), item[0]))
    return Lexicon(tuple(forms), frozenset(data.permis))


def load_lexicon(path: Path = LEXICON_PATH) -> Lexicon:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return build(LexiconFile.model_validate(raw))
    except (OSError, yaml.YAMLError) as exc:
        raise LexiconError(f"lexique illisible ({type(exc).__name__})") from None
    except ValidationError as exc:
        reasons = "; ".join(str(error["msg"]) for error in exc.errors())
        raise LexiconError(f"lexique invalide ({reasons})") from None


@cache
def default_lexicon() -> Lexicon:
    return load_lexicon()


__all__ = [
    "CATEGORIES",
    "LEXICON_PATH",
    "Category",
    "Lexicon",
    "LexiconError",
    "Term",
    "build",
    "default_lexicon",
    "load_lexicon",
    "normalise",
]
