"""What the emploi tests share: the fictional example profile and its identity (ADR-078)."""

from __future__ import annotations

import copy
from functools import cache
from typing import Any

import yaml

from core.emploi.lexicon import Lexicon, load_lexicon
from core.emploi.profile import Profil, parse_profile
from tests.conftest import REPO_ROOT

EXAMPLE = REPO_ROOT / "domain_packs" / "emploi" / "exemples" / "profil.exemple.yaml"
TEMPLATE = REPO_ROOT / "domain_packs" / "emploi" / "exemples" / "profil.modele.yaml"


@cache
def _example() -> dict[str, Any]:
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def example_data() -> dict[str, Any]:
    """A fresh copy of the fictional profile, for a test to change."""
    return copy.deepcopy(_example())


def example() -> Profil:
    return parse_profile(example_data())


@cache
def lexicon() -> Lexicon:
    return load_lexicon()


def identity_values() -> list[str]:
    """Every identity value as written in the profile and as the renderer writes it."""
    identity = example().identite
    shown = [identity.value(name) for name in type(identity).model_fields]
    return [value for value in shown if value]
