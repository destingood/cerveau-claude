"""What a rewording or a letter may claim beyond the lexicon (ADR-078, review of PR1).

Each function reads a text the model wrote, already NFKC-normalised by ``normalise``, and the
texts it may draw on (its source item, or the whole profile), and says whether it claims more
than they hold. The checks are deliberately narrow and deterministic; what they cannot see is
written in ADR-078 and in the ``cv`` tool's description.

- **Script** (``alphabet``): a letter outside the Latin script (a Cyrillic « о » in « Pythоn »),
  an invisible or formatting character (zero-width space, soft hyphen, bidi mark), a combining
  mark left after NFKC or a digit of another script hides a word or a number from the checks.
- **Numbers in words** (``nombre``): every number written in words (« dix ans », « quatre cents
  clients », « deux mille dix-huit »), bare ones included, the articles « un » and « une » aside;
  a multiplier (« x3 », « ×3 », « doublé », « multiplié par ») and a Roman numeral (« CXII »).
- **Proper names** (``nom propre``): a capitalised word that does not open a sentence, and any
  acronym, must be in the texts drawn on, in the lexicon terms the profile holds, or in a short
  list of common words (« Madame », « CDI »…): a new employer, school or place is refused.
- **Job titles** (``poste``): a job noun after « comme », « en tant que » or « au poste de »
  must be in a job title of the profile (or the summary or title it may draw on).
- **Levels** (``niveau de langue``, ``niveau de compétence``): a CECRL level, « bilingue »,
  « courant », « natif »… above the profile's level for the languages of the sentence; « expert »,
  « avancé », « confirmé » above the profile's mastery of the skills of the sentence.
- **Driving licences** (``permis``): a licence the profile does not hold.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from decimal import Decimal
from itertools import pairwise

from core.emploi.lexicon import Lexicon, Term, normalise
from core.emploi.profile import Profil
from core.verification.numbers import extract_numbers
from core.verification.words import word_numbers

ARTICLES = frozenset({"un", "une", "one"})  # « un client » is an article, not a claim of one
COMMON_WORDS = frozenset(
    {
        "madame",
        "monsieur",
        "mesdames",
        "messieurs",
        "cordialement",
        "objet",
        "je",
        "j",
        "nb",
        "cv",
        "cdi",
        "cdd",
        "pme",
        "tpe",
        "eti",
        "rh",
        "ht",
        "ttc",
        "tva",
        "kpi",
        "b2b",
        "b2c",
        "t1",
        "t2",
        "t3",
        "t4",
        "s1",
        "s2",
    }
)
JOB_NOUNS = frozenset(
    normalise(word)
    for word in [
        "directeur",
        "directrice",
        "responsable",
        "chef",
        "cheffe",
        "manager",
        "ingénieur",
        "ingénieure",
        "consultant",
        "consultante",
        "commercial",
        "commerciale",
        "vendeur",
        "vendeuse",
        "conseiller",
        "conseillère",
        "assistant",
        "assistante",
        "technicien",
        "technicienne",
        "gérant",
        "gérante",
        "analyste",
        "chargé",
        "chargée",
        "adjoint",
        "adjointe",
        "stagiaire",
        "apprenti",
        "apprentie",
        "développeur",
        "développeuse",
        "comptable",
        "auditeur",
        "auditrice",
        "coordinateur",
        "coordinatrice",
        "superviseur",
        "superviseuse",
        "président",
        "présidente",
        "fondateur",
        "fondatrice",
        "associé",
        "associée",
        "cadre",
        "agent",
        "agente",
        "employé",
        "employée",
    ]
)
_JOB_CUE = re.compile(
    r"(?i)\b(?:comme|en\s+tant\s+que|au\s+poste\s+d[e'’]|poste\s+d[e'’]|devenue?|promue?)\s*"
    r"([^\W\d_][\w'’-]*)"
)
_WORD = re.compile(r"[^\W\d_][\w'’.-]*[\w]|[^\W\d_]")
_OPENING = frozenset('.!?:;«»"(—–-•\n')
_ROMAN = re.compile(r"^(?=[MDCLXVI]{2,}$)M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_MULTIPLIER = re.compile(r"(?i)(?<![\w.,])(?:[x×]\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?[x×])(?!\w)")
_MULTIPLIER_WORD = re.compile(
    r"(?i)\b(doubl|tripl|quadrupl|quintupl|d[ée]cupl|centupl|multipli)[\wéèê]*"
)
_SENTENCE = re.compile(r"[.!?;\n]+")
_CECRL = re.compile(r"\b(A1|A2|B1|B2|C1|C2)\b")
CECRL_RANK = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "maternelle": 7}
LEVEL_WORDS = {
    "bilingue": 6,
    "natif": 7,
    "native": 7,
    "maternelle": 7,
    "courant": 5,
    "couramment": 5,
    "fluent": 5,
    "fluently": 5,
}
MASTERY_RANK = {"notions": 1, "intermediaire": 2, "avance": 3, "expert": 4}
MASTERY_WORDS = {
    "expert": 4,
    "experte": 4,
    "expertise": 4,
    "avance": 3,
    "avancee": 3,
    "confirme": 3,
    "confirmee": 3,
}
LICENCE_WORDS = {
    "poids lourd": ("C", "CE"),
    "poids lourds": ("C", "CE"),
    "pl": ("C", "CE"),
    "moto": ("AM", "A1", "A2", "A"),
    "bus": ("D", "DE", "D1", "D1E"),
    "autocar": ("D", "DE", "D1", "D1E"),
    "transport en commun": ("D", "DE", "D1", "D1E"),
    "remorque": ("BE", "C1E", "CE", "D1E", "DE"),
}
_LICENCE = re.compile(r"(?i)\bpermis\b((?:\s+[\w-]+){0,4})")
_SPACE_KEPT = "  "
_PHRASE_WORD = re.compile(r"[^\W_]+")  # letters and digits: the words ``normalise`` keeps
NEUTRAL_WORD = "entreprise"  # what a whole company name reads as, for the proper-name check


def normalised(text: str) -> str:
    """The text the checks read and the renderer writes: NFKC, so that a full-width « Ｐｙ » or a
    superscript « ¹³⁰ » becomes the ASCII it shows."""
    return unicodedata.normalize("NFKC", text)


def script_problem(text: str) -> bool:
    """A character that hides a word or a number from the checks (see the module docstring)."""
    for ch in text:
        category = unicodedata.category(ch)
        if category[0] == "L" and ch != "ʼ":
            if not unicodedata.name(ch, "").startswith("LATIN"):
                return True
        elif (
            category in ("Cf", "Mn", "Me", "Co", "Cn", "Cs")
            or (category == "Cc" and ch not in "\n\t")
            or (category == "Nd" and not ch.isascii())
        ):
            return True
    return False


def _values(texts: Iterable[str]) -> set[Decimal]:
    found: set[Decimal] = set()
    for text in texts:
        for mention in extract_numbers(text):
            found |= {reading.value for reading in mention.readings}
        for words in word_numbers(text):
            found |= {value for value, _tolerance in words.readings}
    return found


def number_words_problem(text: str, sources: Sequence[str]) -> bool:
    """A number in words, a multiplier or a Roman numeral that the sources do not hold."""
    known = _values(sources)
    for words in word_numbers(text):
        written = text[words.start : words.end].casefold()
        if words.single and written in ARTICLES:
            continue
        if not {value for value, _tolerance in words.readings} & known:
            return True
    flat = normalise(" ".join(sources)).replace(" ", "")
    for found in _MULTIPLIER.finditer(text):
        if normalise(found.group(0)).replace(" ", "") not in flat:
            return True
    plain = normalise(" ".join(sources))
    for found in _MULTIPLIER_WORD.finditer(text):
        if normalise(found.group(1)) not in plain:
            return True
    vocabulary = _words(sources)
    return any(
        _ROMAN.match(token) and token.casefold() not in vocabulary | COMMON_WORDS
        for token in re.findall(r"\b[A-Z]+\b", text)
    )


def _words(texts: Iterable[str]) -> set[str]:
    return {word for text in texts for word in normalise(text).split()}


def _opens_a_sentence(text: str, start: int) -> bool:
    before = text[:start].rstrip(" \t" + _SPACE_KEPT)
    return not before or before[-1] in _OPENING


def _join(separator: str) -> str:
    """A separator as compared: each run of white space one space, « ’ » read as « ' »."""
    return re.sub(r"\s+", " ", separator.replace("’", "'"))


def without_phrases(text: str, phrases: Sequence[str]) -> str:
    """``text`` with each whole occurrence of a phrase replaced by a lower-case neutral word.

    A phrase matches as a run of words whose normalised forms are its own, in order (« Société
    Fictive SA », « societe fictive sa »…), never part of a longer word. Its words are not
    vocabulary: one used outside the whole phrase stays a proper name to check (ADR-080, review
    of PR2: « Entreprise : Harvard Google MIT Stanford » does not let a letter name Harvard).

    Between two of its words, the text may hold white space only, or the very separator the
    phrase holds there (« & », « ' », « - », « . »): « Harvard/MIT » or « Harvard, Google, MIT »
    is no occurrence of « Harvard MIT » (second review of PR2)."""
    for phrase in phrases:
        parts = list(_PHRASE_WORD.finditer(phrase))
        wanted = [normalise(part.group(0)) for part in parts]
        if not wanted or not all(wanted):  # a word normalise cannot read: never set aside
            continue
        joins = [_join(phrase[a.end() : b.start()]) for a, b in pairwise(parts)]
        words = list(_PHRASE_WORD.finditer(text))
        spans: list[tuple[int, int]] = []
        index = 0
        while index + len(wanted) <= len(words):
            run = words[index : index + len(wanted)]
            between = [_join(text[a.end() : b.start()]) for a, b in pairwise(run)]
            same_words = [normalise(word.group(0)) for word in run] == wanted
            if same_words and all(t in (" ", p) for t, p in zip(between, joins, strict=True)):
                spans.append((run[0].start(), run[-1].end()))
                index += len(wanted)
            else:
                index += 1
        for start, end in reversed(spans):
            text = text[:start] + NEUTRAL_WORD + text[end:]
    return text


def proper_name_problem(
    text: str, sources: Sequence[str], lexicon: Lexicon, known: set[Term]
) -> bool:
    """A capitalised word (not opening a sentence) or an acronym that nothing drawn on holds."""
    vocabulary = f" {normalise(' '.join(sources))} "
    for found in _WORD.finditer(text):
        token = found.group(0)
        for index, part in enumerate(re.split(r"['’]", token)):
            if not any(ch.isupper() for ch in part):
                continue
            acronym = sum(ch.isupper() for ch in part) >= 2
            if not acronym and index == 0 and _opens_a_sentence(text, found.start()):
                continue
            key = normalise(part)
            if not key or key in COMMON_WORDS or f" {key} " in vocabulary:
                continue
            if _CECRL.fullmatch(part) or part in lexicon.permis:  # levels and licences: below
                continue
            if lexicon.terms(part) and lexicon.terms(part) <= known:
                continue
            return True
    return False


def job_title_problem(text: str, titles: Sequence[str]) -> bool:
    """A job noun after « comme », « en tant que »… that no allowed title holds."""
    allowed = _words(titles)
    return any(
        normalise(found.group(1)) in JOB_NOUNS and normalise(found.group(1)) not in allowed
        for found in _JOB_CUE.finditer(text)
    )


def _sentences(text: str) -> list[str]:
    return [part for part in _SENTENCE.split(text) if part.strip()]


def language_level_problem(text: str, profil: Profil, lexicon: Lexicon) -> bool:
    """A language level above the profile's for the languages the sentence names."""
    levels: dict[str, int] = {}
    for langue in profil.langues:
        rank = CECRL_RANK.get(langue.cecrl or "", 0)
        for term in lexicon.terms(langue.langue):
            levels[term.label] = max(levels.get(term.label, 0), rank)
    for sentence in _sentences(text):
        words = set(normalise(sentence).split())
        claims = [CECRL_RANK[level] for level in _CECRL.findall(sentence)]
        claims += [rank for word, rank in LEVEL_WORDS.items() if word in words]
        if not claims:
            continue
        named = {t.label for t in lexicon.terms(sentence) if t.category == "langue"}
        allowed = max((levels.get(label, 0) for label in named or levels), default=0)
        if max(claims) > allowed:
            return True
    return False


def mastery_problem(text: str, profil: Profil, lexicon: Lexicon) -> bool:
    """A mastery word above the profile's for the skills the sentence names."""
    levels: dict[str, int] = {}
    for competence in profil.competences:
        rank = MASTERY_RANK.get(competence.niveau or "", 0)
        for key in {normalise(competence.libelle)} | {
            t.label for t in lexicon.terms(competence.libelle)
        }:
            levels[key] = max(levels.get(key, 0), rank)
    for sentence in _sentences(text):
        words = set(normalise(sentence).split())
        claims = [rank for word, rank in MASTERY_WORDS.items() if word in words]
        if not claims:
            continue
        flat = f" {normalise(sentence)} "
        named = {t.label for t in lexicon.terms(sentence) if t.category == "competence"}
        named |= {key for key in levels if f" {key} " in flat}
        allowed = max((levels.get(key, 0) for key in named or levels), default=0)
        if max(claims) > allowed:
            return True
    return False


def licence_problem(text: str, profil: Profil, categories: frozenset[str]) -> bool:
    """A driving licence the profile does not hold."""
    held = set(profil.permis)
    for found in _LICENCE.finditer(text):
        window = found.group(1)
        named = {token for token in re.findall(r"\b[A-Z][A-Z0-9]{0,2}\b", window)} & categories
        flat = f" {normalise(window)} "
        for words, family in LICENCE_WORDS.items():
            if f" {words} " in flat:
                named.add(min(held & set(family), default=f"?{words}"))
        if named and not named <= held:
            return True
        if not named and not held:
            return True
    return False


__all__ = [
    "COMMON_WORDS",
    "JOB_NOUNS",
    "job_title_problem",
    "language_level_problem",
    "licence_problem",
    "mastery_problem",
    "normalised",
    "number_words_problem",
    "proper_name_problem",
    "script_problem",
    "without_phrases",
]
