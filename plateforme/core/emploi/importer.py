"""Import of the ``cv.json`` of the ``carriere-commerciale`` skill into a profile (ADR-078).

The format is the skill's ``MODELE`` (``skills/carriere-commerciale/scripts/cv.py`` at the root of
the repository): ``nom``, ``titre``, ``contact`` (``telephone``, ``email``, ``ville``,
``linkedin``), ``accroche``, ``experiences`` (``poste``, ``entreprise``, ``lieu``, ``debut``,
``fin``, ``resultats``), ``formations`` (``diplome``, ``ecole``, ``annee``, ``detail``),
``competences``, ``langues`` and ``centres_interet``. Every item gets a stable identifier; a
language written « Anglais (B2) » keeps its CECRL level. What the format cannot say becomes
``A_DEFINIR`` (R7), so that ``cerveau emploi profil check`` points at it. Run by the user only:
no tool writes the profile.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import yaml

from core.emploi.profile import IDENTITY_FIELDS

UNKNOWN = "A_DEFINIR"
_LEVEL = re.compile(r"\b(A1|A2|B1|B2|C1|C2)\b")
_NATIVE = re.compile(r"maternelle|natif|native", re.IGNORECASE)
_YEAR = re.compile(r"^[0-9]{4}$")


class CvImportError(ValueError):
    """The file is not a ``cv.json`` object; the message names no value."""


def _text(value: Any) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _language(raw: str) -> dict[str, Any]:
    name = raw.split("(", 1)[0].strip() or UNKNOWN
    level = _LEVEL.search(raw)
    cecrl = "maternelle" if _NATIVE.search(raw) else (level.group(1) if level else None)
    return {"langue": name, "cecrl": cecrl}


def _link(raw: str | None) -> str | None:
    if raw is None:
        return None
    return raw if raw.startswith(("http://", "https://")) else f"https://{raw}"


def _identity(data: Mapping[str, Any]) -> dict[str, Any]:
    contact = data.get("contact") if isinstance(data.get("contact"), Mapping) else {}
    words = (_text(data.get("nom")) or "").split(maxsplit=1)
    identity = {
        "prenom": words[0] if words else UNKNOWN,
        "nom": words[1] if len(words) > 1 else UNKNOWN,
        "telephone": _text(contact.get("telephone")),
        "email": _text(contact.get("email")),
        "ville": _text(contact.get("ville")),
        "lien": _link(_text(contact.get("linkedin"))),
    }
    return {key: value for key, value in identity.items() if key in IDENTITY_FIELDS and value}


def from_cv_json(data: Any) -> dict[str, Any]:
    """The profile, as a mapping, that ``data`` (a parsed ``cv.json``) describes."""
    if not isinstance(data, Mapping):
        raise CvImportError("cv.json : un objet JSON est attendu")
    experiences = []
    for number, item in enumerate(_items(data, "experiences"), start=1):
        results = [
            {"id": f"exp-{number}-r{index}", "texte": text}
            for index, raw in enumerate(item.get("resultats") or [], start=1)
            if (text := _text(raw))
        ]
        experiences.append(
            {
                "id": f"exp-{number}",
                "poste": _text(item.get("poste")) or UNKNOWN,
                "entreprise": _text(item.get("entreprise")) or UNKNOWN,
                "lieu": _text(item.get("lieu")),
                "debut": _text(item.get("debut")) or UNKNOWN,
                "fin": _text(item.get("fin")),
                "resultats": results,
            }
        )
    formations = []
    for number, item in enumerate(_items(data, "formations"), start=1):
        year = _text(item.get("annee"))
        formations.append(
            {
                "id": f"form-{number}",
                "diplome": _text(item.get("diplome")) or UNKNOWN,
                "ecole": _text(item.get("ecole")) or UNKNOWN,
                "annee": int(year) if year and _YEAR.match(year) else None,
                "detail": _text(item.get("detail")),
            }
        )
    skills = _strings(data, "competences")
    languages = _strings(data, "langues")
    interests = _strings(data, "centres_interet")
    return {
        "version": 1,
        "identite": _identity(data),
        "titre": _text(data.get("titre")) or UNKNOWN,
        "accroche": _text(data.get("accroche")),
        "experiences": experiences,
        "formations": formations,
        "competences": [
            {"id": f"comp-{n}", "libelle": text} for n, text in enumerate(skills, 1) if text
        ],
        "langues": [
            {"id": f"lang-{n}", **_language(text)} for n, text in enumerate(languages, 1) if text
        ],
        "centres_interet": [text for text in interests if text],
    }


def _items(data: Mapping[str, Any], key: str) -> list[Mapping[str, Any]]:
    found = data.get(key) or []
    if not isinstance(found, list) or not all(isinstance(item, Mapping) for item in found):
        raise CvImportError(f"cv.json : « {key} » doit être une liste d'objets")
    return found


def _strings(data: Mapping[str, Any], key: str) -> list[str | None]:
    found = data.get(key) or []
    if not isinstance(found, list) or not all(isinstance(item, str) for item in found):
        raise CvImportError(f"cv.json : « {key} » doit être une liste de textes")
    return [_text(item) for item in found]


def to_yaml(profile: Mapping[str, Any]) -> str:
    """The profile as YAML, keys in the order of the format, empty optional fields left out."""

    def kept(value: Any) -> Any:
        if isinstance(value, Mapping):
            return {k: kept(v) for k, v in value.items() if v not in (None, [], {})}
        if isinstance(value, list):
            return [kept(item) for item in value]
        return value

    header = (
        "# Profil d'emploi importé d'un cv.json (cerveau emploi profil importer, ADR-078).\n"
        "# À relire : les valeurs A_DEFINIR sont à remplir ; puis `cerveau emploi profil check`.\n"
    )
    body = yaml.safe_dump(kept(profile), allow_unicode=True, sort_keys=False, width=100)
    return header + body


__all__ = ["UNKNOWN", "CvImportError", "from_cv_json", "to_yaml"]
