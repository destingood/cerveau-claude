"""The user's job profile: one YAML file the user fills in, outside the repository (ADR-078).

``var/emploi/profil.yaml`` is the only source of the CV and the cover letter: no tool writes it,
and Claude Code is denied reading it (``.claude/settings.json``). It is a superset of the
``cv.json`` of the ``carriere-commerciale`` skill, with a stable identifier on every item, so that
a tool names an item without quoting it.

Two parts:

- ``identite`` (name, address, phone, e-mail, birth date, profile link) never leaves the plugin:
  the model sees placeholders such as ``{{identite.nom}}``, which only the local PDF renderer
  fills in;
- everything else (jobs, employers, schools, skills, languages) is visible to the model.

An error never quotes a value of the profile: it names the field by its path and the kind of
problem (the MCP adapter journals error texts, ADR-071, ADR-077).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from core.config.loader import MARKERS  # R7: a value the user still has to give
from core.emploi.glyphs import identity_glyph_problems

PROFILE_PATH = Path("var") / "emploi" / "profil.yaml"
OUTPUT_DIR = Path("var") / "emploi" / "sorties"
MAX_PROFILE_BYTES = 256 * 1024
ITEM_ID = r"^[a-z][a-z0-9-]{0,39}$"
RESERVED_ID = "accroche"  # the rewording key of the summary (core/emploi/truth.py)
EMAIL = r"^[^@\s{}]+@[^@\s{}]+\.[^@\s{}]+$"
MONTH = r"^[0-9]{4}(-(0[1-9]|1[0-2]))?$"  # AAAA or AAAA-MM
IDENTITY_FIELDS = (
    "prenom",
    "nom",
    "adresse",
    "code_postal",
    "ville",
    "telephone",
    "email",
    "date_naissance",
    "lien",
)
PLACEHOLDER = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
_FIELD_NAME = re.compile(r"^[a-z_]{1,40}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
ItemId = Annotated[str, Field(pattern=ITEM_ID)]
Cecrl = Literal["A1", "A2", "B1", "B2", "C1", "C2", "maternelle"]
Niveau = Literal[
    "CAP", "BEP", "Bac", "Bac+1", "Bac+2", "Bac+3", "Bac+4", "Bac+5", "Bac+6", "Bac+7", "Bac+8"
]
Maitrise = Literal["notions", "intermediaire", "avance", "expert"]
Permis = Literal["AM", "A1", "A2", "A", "B", "BE", "C1", "C1E", "C", "CE", "D1", "D1E", "D", "DE"]


def _clean(value: str) -> str:
    """No marker left from the template (R7), no placeholder in a value (only the renderer fills
    them) and no control character."""
    if value.strip() in MARKERS:
        raise ValueError(f"à remplir ({value.strip()})")
    if "{{" in value or "}}" in value:
        raise ValueError("accolades doubles interdites")
    if _CONTROL.search(value):
        raise ValueError("caractère de contrôle interdit")
    return value


Clean = AfterValidator(_clean)


def _text(limit: int) -> Any:
    return Annotated[str, Field(min_length=1, max_length=limit), Clean]


class ProfileError(Exception):
    """The profile is missing, unreadable or invalid; ``problems`` name paths, never values."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("profil invalide : " + " ; ".join(self.problems[:10]))


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Identite(_Strict):
    """Never shown to a model: the renderer alone fills these in (ADR-078)."""

    prenom: _text(60)
    nom: _text(80)
    adresse: _text(200) | None = None
    code_postal: Annotated[str, Field(pattern=r"^[0-9A-Z][0-9A-Z -]{1,9}$")] | None = None
    ville: _text(80) | None = None
    telephone: Annotated[str, Field(pattern=r"^\+?[0-9][0-9 .()-]{5,24}$")] | None = None
    email: (
        Annotated[str, Field(max_length=120, pattern=r"^[^@\s{}]+@[^@\s{}]+\.[^@\s{}]+$")] | None
    ) = None
    date_naissance: date | None = None
    lien: Annotated[str, Field(max_length=200, pattern=r"^https?://[^\s{}]+$")] | None = None

    def value(self, name: str) -> str | None:
        """The text the renderer writes for ``name``; ``None`` when the profile leaves it out."""
        raw = getattr(self, name)
        if raw is None:
            return None
        return raw.strftime("%d/%m/%Y") if isinstance(raw, date) else str(raw)


class Resultat(_Strict):
    id: ItemId
    texte: _text(400)


class Experience(_Strict):
    id: ItemId
    poste: _text(120)
    entreprise: _text(120)
    lieu: _text(120) | None = None
    debut: Annotated[str, Field(pattern=MONTH)]
    fin: Annotated[str, Field(pattern=MONTH)] | None = None  # None: en cours
    resultats: tuple[Resultat, ...] = Field(default=(), max_length=12)

    @model_validator(mode="after")
    def _ordered(self) -> Experience:
        if self.fin is not None and self.fin < self.debut:
            raise ValueError("fin antérieure au début")
        return self

    def period(self) -> str:
        """The period in words, the form the checks and the renderer read (« mars 2021 »)."""
        end = month_words(self.fin) if self.fin is not None else "aujourd'hui"
        return f"{month_words(self.debut)} – {end}"


class Formation(_Strict):
    id: ItemId
    diplome: _text(160)
    niveau: Niveau | None = None
    ecole: _text(160)
    annee: Annotated[int, Field(ge=1950, le=2100)] | None = None
    detail: _text(300) | None = None


class Competence(_Strict):
    id: ItemId
    libelle: _text(80)
    niveau: Maitrise | None = None


class Langue(_Strict):
    id: ItemId
    langue: _text(40)
    cecrl: Cecrl | None = None


class Profil(_Strict):
    version: Literal[1] = 1
    identite: Identite
    titre: _text(160)
    accroche: _text(600) | None = None
    experiences: tuple[Experience, ...] = Field(default=(), max_length=30)
    formations: tuple[Formation, ...] = Field(default=(), max_length=20)
    competences: tuple[Competence, ...] = Field(default=(), max_length=60)
    langues: tuple[Langue, ...] = Field(default=(), max_length=12)
    permis: tuple[Permis, ...] = Field(default=(), max_length=14)
    mobilite: _text(200) | None = None
    centres_interet: tuple[_text(120), ...] = Field(default=(), max_length=10)

    @field_validator("permis")
    @classmethod
    def _distinct_licences(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(value)) != len(value):
            raise ValueError("catégorie de permis en double")
        return value

    @model_validator(mode="after")
    def _unique_ids(self) -> Profil:
        ids = [item.id for item in self._all()]
        if len(set(ids)) != len(ids):
            raise ValueError("identifiant d'élément en double")
        if RESERVED_ID in ids:
            raise ValueError(f"identifiant « {RESERVED_ID} » réservé au résumé")
        return self

    def _all(self) -> Iterator[Experience | Resultat | Formation | Competence | Langue]:
        for experience in self.experiences:
            yield experience
            yield from experience.resultats
        yield from self.formations
        yield from self.competences
        yield from self.langues

    def items(self) -> dict[str, Experience | Resultat | Formation | Competence | Langue]:
        """Every item of the profile by its identifier, results included."""
        return {item.id: item for item in self._all()}

    def public(self) -> dict[str, Any]:
        """What a model may see: the profile with the identity replaced by placeholders, and no
        loose number (a year is text there: R1 wants every number a figure or a text)."""
        data = self.model_dump(mode="json", exclude={"version"})
        for formation in data["formations"]:
            if formation["annee"] is not None:
                formation["annee"] = str(formation["annee"])
        data["identite"] = {
            name: f"{{{{identite.{name}}}}}"
            for name in IDENTITY_FIELDS
            if getattr(self.identite, name) is not None
        }
        return data

    def digest(self) -> str:
        """The SHA-256 of the profile's canonical JSON: an output names the profile it used."""
        canonical = json.dumps(
            self.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def month_words(month: str) -> str:
    """``2021-03`` → « mars 2021 »; a year alone stays a year."""
    year, _, number = month.partition("-")
    return f"{MONTHS[int(number) - 1]} {year}" if number else year


_REASONS = {
    "missing": "champ obligatoire absent",
    "extra_forbidden": "champ inconnu",
    "string_too_long": "texte trop long",
    "string_too_short": "texte vide",
    "string_pattern_mismatch": "format invalide",
    "literal_error": "valeur hors de la liste permise",
    "too_long": "trop d'éléments",
    "greater_than_equal": "nombre trop petit",
    "less_than_equal": "nombre trop grand",
}


def _reason(error: Mapping[str, Any]) -> str:
    kind = str(error["type"])
    if kind == "value_error":
        return str(error["ctx"]["error"])  # our own messages: no value in them
    if kind.startswith("date"):
        return "date invalide (AAAA-MM-JJ attendu)"
    if kind.startswith("int"):
        return "nombre entier attendu"
    if kind in ("string_type", "str_type"):
        return "texte attendu"
    if kind in ("tuple_type", "list_type"):
        return "liste attendue"
    if kind in ("model_type", "dict_type", "model_attributes_type"):
        return "bloc attendu"
    return _REASONS.get(kind, "valeur invalide")


def _path(location: Sequence[Any]) -> str:
    """``experiences[0].resultats[1].texte``; a key that is not a field name is not shown."""
    path = ""
    for part in location:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            name = str(part) if _FIELD_NAME.match(str(part)) else "<champ>"
            path += f".{name}" if path else name
    return path or "profil"


def problems_of(exc: ValidationError) -> list[str]:
    """The problems of a validation, by path and kind: never the value (ADR-078). An unknown key
    is not named either: the user may have written a value where a key goes (« dupont: x »)."""

    def location(error: Mapping[str, Any]) -> Sequence[Any]:
        loc = tuple(error["loc"])
        return (*loc[:-1], "<champ>") if error["type"] == "extra_forbidden" else loc

    return list(dict.fromkeys(f"{_path(location(e))} : {_reason(e)}" for e in exc.errors()))


def parse_profile(data: Any) -> Profil:
    try:
        return Profil.model_validate(data)
    except ValidationError as exc:
        raise ProfileError(problems_of(exc)) from None


def read_yaml(raw: str) -> Any:
    """The YAML of a profile; a syntax error names its line only, never the text there."""
    try:
        return yaml.safe_load(raw)
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        line = f" (ligne {mark.line + 1})" if mark is not None else ""
        raise ProfileError([f"YAML invalide{line}"]) from None
    except yaml.YAMLError:
        raise ProfileError(["YAML invalide"]) from None


def load_profile(path: Path) -> Profil:
    """The profile at ``path``, checked; a ``ProfileError`` that names no value otherwise."""
    try:
        size = path.stat().st_size
        if size > MAX_PROFILE_BYTES:
            raise ProfileError([f"profil trop gros (plus de {MAX_PROFILE_BYTES} octets)"])
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ProfileError(["profil absent : lancer `cerveau emploi profil init`"]) from None
    except UnicodeDecodeError:
        raise ProfileError(["profil illisible : UTF-8 attendu"]) from None
    except OSError as exc:
        raise ProfileError([f"profil illisible ({type(exc).__name__})"]) from None
    profil = parse_profile(read_yaml(raw))
    values = {name: profil.identite.value(name) for name in IDENTITY_FIELDS}
    problems = identity_glyph_problems(values)  # by field name only: never a character
    if problems:
        raise ProfileError(problems)
    return profil


def profile_location(home: Path) -> Path:
    return home / PROFILE_PATH


def outputs_location(home: Path) -> Path:
    return home / OUTPUT_DIR


__all__ = [
    "IDENTITY_FIELDS",
    "OUTPUT_DIR",
    "PLACEHOLDER",
    "PROFILE_PATH",
    "Competence",
    "Experience",
    "Formation",
    "Identite",
    "Langue",
    "Profil",
    "ProfileError",
    "Resultat",
    "load_profile",
    "month_words",
    "outputs_location",
    "parse_profile",
    "problems_of",
    "profile_location",
    "read_yaml",
]
