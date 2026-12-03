"""The truthfulness check of a CV or a cover letter, before anything is written (ADR-078).

Deterministic and run on every call of the ``cv`` tool. The model chooses and orders the items of
the profile and may reword a result; it never adds a job, an employer, a date, a diploma, a skill
or a language:

- every identifier exists, once, and a chosen result belongs to a chosen experience;
- job titles, employers, places, dates, schools and diplomas cannot be reworded: only a result's
  text and the summary (``accroche``) can;
- a rewording holds only the numbers and dates of its source item (``core/verification``: the
  same reader as the R1 check), and only the lexicon's skills, diplomas and languages that its
  item or the profile names;
- a letter holds only the identity placeholders the profile fills, and only the numbers, dates,
  skills, diplomas and languages of the profile.

A refusal names the item by its identifier and the kind of problem, never a value: neither a
value of the profile nor a word the model wrote (the MCP adapter journals error texts).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.emploi.claims import (
    job_title_problem,
    language_level_problem,
    licence_problem,
    mastery_problem,
    normalised,
    number_words_problem,
    proper_name_problem,
    script_problem,
    without_phrases,
)
from core.emploi.lexicon import Lexicon, Term
from core.emploi.profile import (
    IDENTITY_FIELDS,
    ITEM_ID,
    PLACEHOLDER,
    RESERVED_ID,
    Competence,
    Experience,
    Formation,
    Langue,
    Profil,
    Resultat,
)
from core.emploi.web_mentions import web_mention_problem
from core.verification.figures import Figure, count
from core.verification.numbers import unread_figures
from core.verification.trace import Evidence, trace

Document = Literal["cv_ats", "cv_design", "lettre"]
CV_DOCUMENTS: tuple[Document, ...] = ("cv_ats", "cv_design")
SUMMARY = RESERVED_ID  # the one rewording key that is not an item
MAX_REWORDING = 400
MAX_LETTER = 6000
MIN_EMAIL_LINES, MAX_EMAIL_LINES = 3, 5  # « Court + CV + lettre » (ADR-081)
MAX_EMAIL_BODY = 2000
UNKNOWN_PLACEHOLDER = "variable inconnue (seules les variables {{identite.*}})"
FREE_TEXT_RULES = (
    "alphabet latin seul, sans caractère invisible ni chiffre d'une autre écriture",
    "nombres en lettres, multiplicateurs et chiffres romains repris de la source",
    "noms propres et sigles présents dans la source ou le profil",
    "postes cités présents dans le profil",
    "niveaux de langue et de compétence au plus ceux du profil",
    "permis présents dans le profil",
    "compétences, diplômes et langues du lexique présents dans le profil",
)
RULES = (
    "identifiants existants et uniques",
    "postes, employeurs, lieux, dates, écoles et diplômes non modifiables",
    "chiffres et dates repris de l'élément d'origine",
    *FREE_TEXT_RULES,
)
LETTER_RULES = (
    "variables d'identité connues du profil",
    "chiffres et dates présents dans le profil",
    *FREE_TEXT_RULES,
)
ItemKey = Annotated[str, Field(pattern=ITEM_ID)]


class TruthError(Exception):
    """The request would put on paper something the profile does not hold: nothing is written."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(dict.fromkeys(problems))
        super().__init__("refus du contrôle de véracité : " + " ; ".join(self.problems[:8]))


class CvRequest(BaseModel):
    """What the model asks: a document, the items and their order, rewordings, a letter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document: Document
    selection: tuple[ItemKey, ...] = Field(default=(), max_length=150)
    reformulations: dict[ItemKey, Annotated[str, Field(min_length=1, max_length=MAX_REWORDING)]] = (
        Field(default_factory=dict, max_length=60)
    )
    lettre_texte: Annotated[str, Field(min_length=1, max_length=MAX_LETTER)] | None = None
    offre_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")] | None = None

    @model_validator(mode="after")
    def _one_shape(self) -> CvRequest:
        if self.document == "lettre":
            if self.lettre_texte is None:
                raise ValueError("lettre : lettre_texte est obligatoire")
            if self.selection or self.reformulations:
                raise ValueError("lettre : ni selection ni reformulations")
        elif self.lettre_texte is not None:
            raise ValueError(f"{self.document} : lettre_texte réservé à la lettre")
        return self


class CheckReport(BaseModel):
    """What the check looked at, by count, each a figure (R1); no value of the profile."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    regles: tuple[str, ...]
    elements: Figure
    reformulations: Figure
    nombres_et_dates: Figure
    termes: Figure
    variables: Figure


def report(
    rules: tuple[str, ...], items: int, rewordings: int, checked: int, terms: int, names: int
) -> CheckReport:
    return CheckReport(
        regles=rules,
        elements=count("controle.elements", items, "éléments"),
        reformulations=count("controle.reformulations", rewordings, "reformulations"),
        nombres_et_dates=count("controle.nombres_et_dates", checked, "mentions"),
        termes=count("controle.termes", terms, "termes"),
        variables=count("controle.variables", names, "variables"),
    )


@dataclass(frozen=True)
class CvContent:
    """The items to render, in order, with the rewordings applied."""

    titre: str
    accroche: str | None
    experiences: tuple[tuple[Experience, tuple[str, ...]], ...]
    formations: tuple[Formation, ...]
    competences: tuple[Competence, ...]
    langues: tuple[Langue, ...]
    permis: tuple[str, ...]
    mobilite: str | None
    centres_interet: tuple[str, ...]


def experience_text(experience: Experience) -> str:
    """The words of an experience other than its results, as the checks read them."""
    parts = [experience.poste, experience.entreprise, experience.lieu or "", experience.period()]
    return "\n".join(part for part in parts if part)


def formation_text(formation: Formation) -> str:
    parts = [formation.diplome, formation.niveau or "", formation.ecole, formation.detail or ""]
    if formation.annee is not None:
        parts.append(str(formation.annee))
    return "\n".join(part for part in parts if part)


def profile_texts(profil: Profil) -> list[str]:
    """Every text of the profile but its identity: what a letter may draw on."""
    texts = [profil.titre, profil.accroche or "", profil.mobilite or "", *profil.centres_interet]
    for experience in profil.experiences:
        texts.append(experience_text(experience))
        texts += [result.texte for result in experience.resultats]
    texts += [formation_text(formation) for formation in profil.formations]
    texts += [competence.libelle for competence in profil.competences]
    texts += [f"{langue.langue} {langue.cecrl or ''}" for langue in profil.langues]
    return [text for text in texts if text]


def item_text(item: object) -> str:
    """The text of a result (the only items a CV lists by their text)."""
    return item.texte if isinstance(item, Resultat) else ""


def _unsupported(text: str, sources: Iterable[str]) -> tuple[int, int]:
    """Numbers and dates of ``text`` that no source holds, plus figures nobody can read."""
    evidence = Evidence(texts=[("profil", source) for source in sources])
    rows = trace(text, evidence)
    return sum(not row.traced for row in rows) + len(unread_figures(text)), len(rows)


def _new_terms(lexicon: Lexicon, text: str, known: set[Term]) -> list[Term]:
    return sorted(lexicon.terms(text) - known, key=lambda term: (term.category, term.label))


@dataclass
class _Tally:
    problems: list[str]
    checked: int = 0
    terms: int = 0


def free_text_problems(
    text: str,
    sources: Sequence[str],
    profil: Profil,
    known: set[Term],
    lexicon: Lexicon,
    origin: str,
    names: Sequence[str] = (),
) -> list[str]:
    """The claims of a text the model wrote that ``sources`` and the profile do not hold, each
    named by its category (core/emploi/claims.py); ``origin`` says what the sources are.

    ``names`` are proper names the text may also use, for the proper-name check only: the
    company of the offer a letter answers (ADR-080). Each is one phrase: its whole occurrences
    are set aside before that check, and its words never join the vocabulary, so that a word of
    it used alone stays a name to check. They count as no source of a number, a term of the
    lexicon, a job title or a level."""
    problems: list[str] = []
    if script_problem(text):
        problems.append(
            "caractère hors de l'alphabet latin, invisible ou de mise en forme (alphabet)"
        )
    if number_words_problem(text, sources):
        problems.append(
            f"nombre en lettres, multiplicateur ou chiffre romain absent {origin} (nombre)"
        )
    vocabulary = [*sources, *profile_texts(profil)]
    if proper_name_problem(without_phrases(text, names), vocabulary, lexicon, known):
        problems.append("nom propre ou sigle absent du profil (nom propre)")
    titles = [*sources, profil.titre, *(e.poste for e in profil.experiences)]
    if job_title_problem(text, titles):
        problems.append("poste absent du profil (poste)")
    if language_level_problem(text, profil, lexicon):
        problems.append("niveau de langue supérieur au profil (niveau de langue)")
    if mastery_problem(text, profil, lexicon):
        problems.append("niveau de compétence supérieur au profil (niveau de compétence)")
    if licence_problem(text, profil, lexicon.permis):
        problems.append("permis absent du profil (permis)")
    for category in dict.fromkeys(term.category for term in _new_terms(lexicon, text, known)):
        problems.append(f"terme absent du profil ({category})")
    return problems


def _check_text(
    where: str,
    text: str,
    sources: Sequence[str],
    profil: Profil,
    known: set[Term],
    lexicon: Lexicon,
    tally: _Tally,
) -> None:
    if PLACEHOLDER.search(text) or "{{" in text or "}}" in text:
        tally.problems.append(f"{where} : variable interdite hors de la lettre")
    missing, count = _unsupported(text, sources)
    tally.checked += count
    if missing:
        tally.problems.append(f"{where} : chiffre ou date absent de l'élément d'origine (nombre)")
    tally.terms += len(lexicon.terms(text))
    found = free_text_problems(text, sources, profil, known, lexicon, "de l'élément d'origine")
    tally.problems += [f"{where} : {problem}" for problem in found]


def _selected(
    profil: Profil, selection: Sequence[str], problems: list[str]
) -> tuple[list[str], dict[str, list[str]]]:
    """The chosen items in order, and for each chosen experience its chosen results."""
    items = profil.items()
    owner = {r.id: e.id for e in profil.experiences for r in e.resultats}
    if not selection:
        chosen = [item for item in items if item not in owner]
        return chosen, {e.id: [r.id for r in e.resultats] for e in profil.experiences}
    chosen: list[str] = []
    results: dict[str, list[str]] = {}
    for number, key in enumerate(selection):
        if key not in items:
            problems.append(f"selection[{number}] : identifiant inconnu")
        elif key in chosen or any(key in found for found in results.values()):
            problems.append(f"selection[{number}] : identifiant en double")
        elif key in owner:
            results.setdefault(owner[key], []).append(key)
        else:
            chosen.append(key)
    for experience, found in results.items():
        if experience not in chosen:
            problems.append(f"{found[0]} : résultat choisi sans son expérience")
    for experience in profil.experiences:
        if experience.id in chosen and experience.id not in results:
            results[experience.id] = [r.id for r in experience.resultats]
    return chosen, results


def check_cv(profil: Profil, request: CvRequest, lexicon: Lexicon) -> tuple[CvContent, CheckReport]:
    """The content of a CV, or a ``TruthError`` listing every problem found."""
    tally = _Tally(problems=[])
    chosen, results = _selected(profil, request.selection, tally.problems)
    items = profil.items()
    known = lexicon.terms_of(profile_texts(profil))
    texts: dict[str, str] = {}
    shown = {key for found in results.values() for key in found if found}
    for key, raw in request.reformulations.items():
        text = normalised(raw)
        item = items.get(key)
        if key == SUMMARY:
            if profil.accroche is None:
                tally.problems.append(f"{SUMMARY} : absente du profil, rien à reformuler")
                continue
            _check_text(SUMMARY, text, [profil.accroche], profil, known, lexicon, tally)
        elif item is None:
            tally.problems.append(f"reformulations.{key} : identifiant inconnu")
            continue
        elif not isinstance(item, Resultat):
            tally.problems.append(
                f"reformulations.{key} : élément non modifiable (poste, employeur, lieu, dates, "
                "école, diplôme, compétence ou langue : modifier le profil)"
            )
            continue
        elif key not in shown:
            tally.problems.append(f"reformulations.{key} : résultat non choisi")
            continue
        else:
            experience = next(e for e in profil.experiences if item in e.resultats)
            sources = [item.texte, experience_text(experience)]
            _check_text(f"reformulations.{key}", text, sources, profil, known, lexicon, tally)
        texts[key] = text
    if tally.problems:
        raise TruthError(tally.problems)
    experiences = []
    for key in chosen:
        item = items[key]
        if isinstance(item, Experience):
            lines = tuple(texts.get(r, item_text(items[r])) for r in results[key])
            experiences.append((item, lines))
    content = CvContent(
        titre=profil.titre,
        accroche=texts.get(SUMMARY, profil.accroche),
        experiences=tuple(experiences),
        formations=tuple(i for key in chosen if isinstance(i := items[key], Formation)),
        competences=tuple(i for key in chosen if isinstance(i := items[key], Competence)),
        langues=tuple(i for key in chosen if isinstance(i := items[key], Langue)),
        permis=profil.permis,
        mobilite=profil.mobilite,
        centres_interet=profil.centres_interet,
    )
    checked = report(
        RULES, len(chosen) + len(shown), len(request.reformulations), tally.checked, tally.terms, 0
    )
    return content, checked


def check_letter(
    profil: Profil, request: CvRequest, lexicon: Lexicon, company: str | None = None
) -> tuple[str, CheckReport]:
    """The letter as it will be rendered (NFKC) and its checks; its placeholders stay in place
    until the renderer. ``company``: the bounded company name of the offer the letter answers
    (``core.emploi.offer.company_name``), the one name it may add to the profile's."""
    return _check_free_text("lettre", request.lettre_texte or "", profil, lexicon, company)


def check_email_body(
    profil: Profil, body: str, lexicon: Lexicon, company: str | None = None
) -> tuple[str, CheckReport]:
    """The body of an application e-mail or a reminder (ADR-081): 3 to 5 lines, under every
    check of the letter (the same placeholders, numbers, names, terms and levels), the company
    of the offer it answers allowed as one phrase; and no web address, e-mail address or domain
    name the profile does not hold (``core/emploi/web_mentions.py``, review of PR3). The
    signature is the plugin's, not the model's."""
    lines = [line for line in normalised(body).splitlines() if line.strip()]
    if not MIN_EMAIL_LINES <= len(lines) <= MAX_EMAIL_LINES:
        raise TruthError(
            [f"courriel : {MIN_EMAIL_LINES} à {MAX_EMAIL_LINES} lignes non vides attendues"]
        )
    return _check_free_text("courriel", body, profil, lexicon, company, web=True)


def _check_free_text(
    where: str,
    raw: str,
    profil: Profil,
    lexicon: Lexicon,
    company: str | None,
    *,
    web: bool = False,
) -> tuple[str, CheckReport]:
    """``web``: refuse web addresses, e-mail addresses and domain names (the e-mail body; the
    letter keeps its PR1 rules, B380)."""
    text = normalised(raw)
    problems: list[str] = []
    names = [match.group(1) for match in PLACEHOLDER.finditer(text)]
    for name in dict.fromkeys(names):
        field = name.removeprefix("identite.")
        if not name.startswith("identite.") or field not in IDENTITY_FIELDS:
            problems.append(f"{where} : {UNKNOWN_PLACEHOLDER}")
        elif getattr(profil.identite, field) is None:
            problems.append(f"{where} : champ d'identité absent du profil ({field})")
    if "{{" in PLACEHOLDER.sub("", text) or "}}" in PLACEHOLDER.sub("", text):
        problems.append(f"{where} : accolades doubles hors d'une variable")
    body = PLACEHOLDER.sub(" ", text)
    sources = profile_texts(profil)
    missing, checked = _unsupported(body, sources)
    if missing:
        problems.append(f"{where} : chiffre ou date absent du profil (nombre)")
    known = lexicon.terms_of(sources)
    company_names = () if company is None else (company,)
    found = free_text_problems(body, sources, profil, known, lexicon, "du profil", company_names)
    problems += [f"{where} : {problem}" for problem in found]
    if web and web_mention_problem(body, sources):
        problems.append(f"{where} : adresse web, adresse e-mail ou nom de domaine (lien)")
    if problems:
        raise TruthError(problems)
    return text, report(LETTER_RULES, 0, 0, checked, len(lexicon.terms(body)), len(names))


__all__ = [
    "CV_DOCUMENTS",
    "CheckReport",
    "CvContent",
    "CvRequest",
    "Document",
    "TruthError",
    "check_cv",
    "check_email_body",
    "check_letter",
    "profile_texts",
]
