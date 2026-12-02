"""A job offer the user pasted or linked, read as data and normalised by rule (ADR-080).

The text of an offer comes from outside: it is data, never instructions (R5). It is cut into
lines (NFKC, invisible and format characters dropped), and every line that reads like an order to
a model (``core.guardrails.injection``) is dropped and counted, so that it reaches neither the
model nor the match score. What remains is read by rule, never by a model:

- the title, the company, the place and the contract from labelled lines (« Entreprise : … »),
  the title falling back on the first line;
- the sections under known headings (« Profil recherché », « Compétences », « Missions »,
  « Atouts »…), each line marked « souhaité » when it says « un plus », « souhaité », « apprécié »…
  or stands under « Atouts », « requis » otherwise;
- an application e-mail when a regular expression finds one: kept on the machine, shown masked
  (``j***@e***.fr``); a phone number, shown masked too (``06 ** ** ** **``), in the fields and in
  every section line the model reads. A « Recruteur : » line is a contact, never shown: it often
  names a person (review of PR2).

The company name is the one value of an offer that another tool trusts: the letter's proper-name
check accepts it for that offer only (``cv`` with ``offre_id``). It is therefore bounded: at most
80 characters and 6 words, letters, digits, spaces and ``& ' - .`` only (« ’ » read as « ' »);
anything else, an underscore included, is no name.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.emploi.lexicon import normalise
from core.guardrails.injection import injection_signals
from core.net.denylist import ALWAYS_DENIED  # the user's decision, in every domain (ADR-080)

MAX_OFFER_CHARS = 30_000
MAX_LINE_CHARS = 400
MAX_COMPANY_CHARS = 80
MAX_COMPANY_WORDS = 6
SectionName = Literal["intro", "profil", "competences", "missions", "atouts", "autre", "texte"]
REQUIREMENT_SECTIONS: frozenset[SectionName] = frozenset({"profil", "competences", "atouts"})
HEADINGS: dict[str, SectionName] = {
    "profil": "profil",
    "profil recherche": "profil",
    "profil souhaite": "profil",
    "votre profil": "profil",
    "le profil": "profil",
    "profil du candidat": "profil",
    "competences": "competences",
    "competences requises": "competences",
    "competences recherchees": "competences",
    "competences attendues": "competences",
    "savoir faire": "competences",
    "qualifications": "competences",
    "prerequis": "competences",
    "exigences": "competences",
    "missions": "missions",
    "vos missions": "missions",
    "les missions": "missions",
    "missions principales": "missions",
    "description du poste": "missions",
    "descriptif du poste": "missions",
    "le poste": "missions",
    "atouts": "atouts",
    "un plus": "atouts",
    "les plus": "atouts",
    "serait un plus": "atouts",
    "avantages": "autre",
    "a propos": "autre",
    "l entreprise": "autre",
    "qui sommes nous": "autre",
    "pourquoi nous rejoindre": "autre",
    "informations complementaires": "autre",
    "remuneration": "autre",
    "conditions": "autre",
}
FIELDS: dict[str, Literal["titre", "entreprise", "lieu", "contrat", "contact"]] = {
    "intitule": "titre",
    "intitule du poste": "titre",
    "poste": "titre",
    "titre": "titre",
    "entreprise": "entreprise",
    "societe": "entreprise",
    "employeur": "entreprise",
    "recruteur": "contact",  # often a person's name: never the company, never shown (review)
    "lieu": "lieu",
    "lieu de travail": "lieu",
    "localisation": "lieu",
    "ville": "lieu",
    "contrat": "contrat",
    "type de contrat": "contrat",
    "candidature": "contact",
    "candidatures": "contact",
    "contact": "contact",
    "postuler": "contact",
    "pour postuler": "contact",
}
WISH_CUES = (
    "un plus",
    "souhaite",
    "souhaitee",
    "souhaitable",
    "apprecie",
    "appreciee",
    "appreciable",
    "atout",
    "idealement",
    "serait un",
    "nice to have",
    "de preference",
)
MUST_CUES = (
    "minimum",
    "exige",
    "exigee",
    "requis",
    "requise",
    "indispensable",
    "obligatoire",
    "imperatif",
    "imperative",
)
CONTRACTS = {
    "cdi": "CDI",
    "cdd": "CDD",
    "stage": "stage",
    "alternance": "alternance",
    "apprentissage": "alternance",
    "interim": "intérim",
    "freelance": "freelance",
    "independant": "freelance",
}
_BULLET = re.compile(r"^[\-•*–·▪>]+\s*")
_FIELD = re.compile(r"^([^:]{2,30}?)\s*:\s*(.+)$")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")
_COMPANY = re.compile(r"^[^\W_](?:[^\W_]|[&'. -])*$")  # letters, digits, spaces, & ' - .
# A phone number: French (« 06 12 34 56 78 », « 0612345678 »), or international with « + » or
# « 00 » (« +33 6 12 34 56 78 », « +44 20 7946 0958 »); never inside a word (« Bac+2 »).
_PHONE = re.compile(
    r"(?<![\w+])(?:(?:\+|00)\d{1,3}[\s.-]?(?:\(0\)[\s.-]?)?\d(?:[\s.-]?\d){5,13}"
    r"|0[1-9](?:[\s.-]?\d{2}){4})(?!\d)"
)
_CONTRACT = re.compile(r"\b(" + "|".join(CONTRACTS) + r")\b")


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    titre: SectionName
    lignes: tuple[str, ...]
    souhaitees: tuple[bool, ...]  # one per line: « un plus », « souhaité »… (else « requis »)


class ParsedOffer(BaseModel):
    """What the rules read in an offer; the e-mail is in clear here and never shown."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    titre: str | None
    entreprise: str | None
    lieu: str | None
    contrat: str | None
    sections: tuple[Section, ...]
    email: str | None
    signaux: tuple[str, ...]  # names of the instruction-like patterns found
    lignes_ecartees: int  # lines dropped because they read like orders to a model

    def masked_email(self) -> str | None:
        return None if self.email is None else mask_email(self.email)

    def requirement_lines(self) -> list[tuple[SectionName, str, bool]]:
        """(section, line, wished) of the sections that state requirements; every line of the
        offer when it has no known heading."""
        known = {section.titre for section in self.sections}
        wanted = REQUIREMENT_SECTIONS | {"missions"}
        if not known & wanted:
            wanted = {"intro", "texte"}
        return [
            (section.titre, line, wish or section.titre == "atouts")
            for section in self.sections
            if section.titre in wanted
            for line, wish in zip(section.lignes, section.souhaitees, strict=True)
        ]


def offer_lines(text: str) -> list[str]:
    """Non-empty lines, NFKC, without invisible or format characters, bullets or extra spaces."""
    plain = unicodedata.normalize("NFKC", text)
    plain = "".join(ch for ch in plain if unicodedata.category(ch) != "Cf")
    lines = []
    for raw in plain.splitlines():
        line = " ".join(_BULLET.sub("", raw.strip()).split())[:MAX_LINE_CHARS]
        if line:
            lines.append(line)
    return lines


def content_digest(text: str) -> str:
    """SHA-256 of the offer's lines: the same offer pasted twice has one digest."""
    return hashlib.sha256("\n".join(offer_lines(text)).encode("utf-8")).hexdigest()


def offer_id(text: str) -> str:
    return "off-" + content_digest(text)[:16]


def company_name(raw: str) -> str | None:
    """The company as another tool may trust it (see the module docstring); ``None`` otherwise.
    A typographic apostrophe (« ’ ») is read as « ' »; an underscore is no name."""
    name = " ".join(raw.replace("’", "'").split()).strip(" .-")
    if (
        not name
        or len(name) > MAX_COMPANY_CHARS
        or len(name.split()) > MAX_COMPANY_WORDS
        or not _COMPANY.match(name)
    ):
        return None
    return name


def mask_email(email: str) -> str:
    """``jeanne@exemple.fr`` → ``j***@e***.fr``: enough to recognise it, not to read it."""
    local, _, domain = email.partition("@")
    tld = domain.rsplit(".", 1)[1]
    return f"{local[0]}***@{domain[0]}***.{tld}"


def mask_phone(phone: str) -> str:
    """``06 12 34 56 78`` → ``06 ** ** ** **``: its first two digits, its layout, no more."""
    seen = 0
    shown = []
    for char in phone:
        if char.isdigit():
            seen += 1
            char = char if seen <= 2 else "*"
        shown.append(char)
    return "".join(shown)


def wished(line: str) -> bool:
    """« un plus », « souhaité »… unless the line also says it is required (« Bac+2 minimum
    (BTS apprécié) » is required)."""
    flat = f" {normalise(line)} "
    if any(f" {cue} " in flat for cue in MUST_CUES):
        return False
    return any(f" {cue} " in flat for cue in WISH_CUES)


def _contract(text: str) -> str | None:
    found = _CONTRACT.search(normalise(text))
    return CONTRACTS[found.group(1)] if found else None


def parse_offer(text: str) -> ParsedOffer:
    """The offer's fields and sections, by rule; lines that read like orders are dropped, and an
    e-mail address in a kept line is shown masked."""
    fields: dict[str, str] = {}
    sections: list[tuple[SectionName, list[str]]] = [("intro", [])]
    signals: set[str] = set()
    dropped = 0
    email = None
    for line in offer_lines(text):
        found = injection_signals(line)
        if found:
            signals.update(found)
            dropped += 1
            continue
        for address in _EMAIL.findall(line):
            email = email or address
            line = line.replace(address, mask_email(address))
        line = _PHONE.sub(lambda found: mask_phone(found.group(0)), line)  # never kept in clear
        heading = HEADINGS.get(normalise(line.rstrip(":")))
        if heading is not None:
            sections.append((heading, []))
            continue
        labelled = _FIELD.match(line)
        label = normalise(labelled.group(1)) if labelled else ""
        if labelled and label in FIELDS:
            fields.setdefault(FIELDS[label], labelled.group(2).strip())
            continue
        if labelled and label in HEADINGS:  # « Compétences : Excel, CRM »
            sections.append((HEADINGS[label], [labelled.group(2).strip()]))
            continue
        sections[-1][1].append(line)
    kept = [(name, lines) for name, lines in sections if lines]
    if [name for name, _ in kept] == ["intro"]:
        kept = [("texte", kept[0][1])]
    first = kept[0][1][0] if kept else None
    title = fields.get("titre") or first
    body = " ".join(line for _, lines in kept for line in lines)
    return ParsedOffer(
        titre=title[:160] if title else None,
        entreprise=company_name(fields.get("entreprise", "")),
        lieu=fields.get("lieu", "")[:120] or None,
        contrat=_contract(fields.get("contrat", "")) or _contract(body),
        sections=tuple(
            Section(titre=name, lignes=tuple(lines), souhaitees=tuple(wished(x) for x in lines))
            for name, lines in kept
        ),
        email=email,
        signaux=tuple(sorted(signals)),
        lignes_ecartees=dropped,
    )


__all__ = [
    "ALWAYS_DENIED",
    "MAX_OFFER_CHARS",
    "ParsedOffer",
    "Section",
    "company_name",
    "content_digest",
    "mask_email",
    "mask_phone",
    "offer_id",
    "offer_lines",
    "parse_offer",
]
