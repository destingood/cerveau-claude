"""Filtres écrits dans une question (plan, étape 24 ; idée de `search_filter/` de khoj, réécrite) : `brain q`,
`memory_search`.

    +mot  +"mot de passe"     le souvenir doit le contenir (accents, casse et pluriels neutralisés)
    -mot  -"…"                il ne doit pas le contenir (en tête de question, `-mot` reste un mot : `-"mot"`)
    depuis:01/09  apres:…  avant:"la semaine dernière"  jusqu:…  le:15/12  pendant:octobre      période
    dt>=…  dt>…  dt<…  dt<=…  dt=…  dt:…                 les mêmes, à la manière de khoj
    projet:boutique   type:decision,fact   page:"Sources/*"   (page : chemin d'une page du wiki, motif * ?)

Une date garde sa granularité naturelle : « octobre » est tout le mois, « 2025 » toute l'année, « la semaine
dernière » ses sept jours ; `depuis:octobre` commence le 1er octobre, `avant:octobre` finit le 30 septembre. Plusieurs
périodes se croisent ; un croisement vide ne garde aucun souvenir, jamais tout le cerveau.

Un souvenir est dans la période s'il cite une date de la période (texte, échéance, fin de validité) ; s'il n'en cite
aucune, d'après le jour où il a été écrit : la règle du rappel des questions datées (`search._periods`).

Un filtre mal écrit (date illisible, type inconnu, guillemet ouvert) est dit, jamais ignoré."""
from __future__ import annotations

import datetime as _dt
import fnmatch
import re

from .common import fold, tokenize

SYNTAXE = ("filtres : +mot, -mot, +\"phrase\", depuis:01/09, apres:…, avant:\"la semaine dernière\", jusqu:…, "
           "le:15/12, pendant:octobre (ou dt>=…, dt<…), projet:…, type:…, page:\"Sources/*\"")

_DAY = _dt.timedelta(days=1)
_MIN, _MAX = _dt.date(1, 1, 1), _dt.date(9999, 12, 31)
# clé → (borne basse, borne haute) prise dans la plage (début, fin) de la valeur : "s" début, "e" fin, None ouvert ;
# « après » et « avant » excluent la plage elle-même.
_BOUNDS = {"depuis": ("s", None), "apres": ("e+", None), "avant": (None, "s-"), "jusqu": (None, "e"),
           "le": ("s", "e"), "pendant": ("s", "e"),
           "dt>=": ("s", None), "dt>": ("e+", None), "dt<": (None, "s-"), "dt<=": (None, "e"),
           "dt=": ("s", "e"), "dt:": ("s", "e")}
_VALUE = r"(?:\"([^\"]*)\"|'([^']*)'|(\S+))"
_KEYED = re.compile(r"(?<!\S)(?:(depuis|apres|après|avant|jusqu|jusqua|jusqu'a|jusqu'à|le|pendant|projet|type|page):"
                    r"|dt(>=|<=|>|<|=|:))" + _VALUE, re.I)
_SIGNED = re.compile(r"(?<!\S)([+-])(?:\"([^\"]+)\"|'([^']+)'|([^\W\d_][^\s\"']*))")
_OPEN_QUOTE = re.compile(r"(?<!\S)(?:[+-]|(?:depuis|apres|après|avant|jusqu|le|pendant|projet|type|page):|"
                         r"dt(?:>=|<=|>|<|=|:))[\"']", re.I)
# Repérage bon marché : la question a-t-elle au moins un filtre ? (sinon, rien n'est analysé)
_ANY = re.compile(r"(?<!\S)(?:[+-][\"'A-Za-zÀ-ÿ]|(?:depuis|apres|après|avant|jusqu|le|pendant|projet|type|page):\S"
                  r"|dt(?:>=|<=|>|<|=|:)\S)", re.I)
_YEAR = re.compile(r"^(?:en\s+|l'annee\s+|annee\s+)?((?:19|20)\d\d)$")
_MONTH_YEAR = None  # construit à la demande (dates.MONTHS)


class Filtres:
    def __init__(self):
        self.must, self.must_not = [], []  # [(texte lu, [jetons])]
        self.lo, self.hi = None, None  # période croisée (dates), None : pas de filtre de date
        self.dates = []  # [(clé, valeur, début, fin)] : pour dire comment la question a été lue
        self.project = None  # valeur brute de projet: (résolue par la commande)
        self.types = None  # valeur brute de type:
        self.pages = []  # motifs de page:
        self.errors = []

    def __bool__(self):
        return bool(self.must or self.must_not or self.lo or self.hi or self.project or self.types or self.pages)

    @property
    def dated(self) -> bool:
        return self.lo is not None or self.hi is not None

    @property
    def empty_period(self) -> bool:
        return self.dated and (self.lo or _MIN) > (self.hi or _MAX)

    def describe(self) -> str:
        """Comment la question a été lue, en une ligne (montrée avant les résultats)."""
        from .common import fmt_date
        parts = [f"+{t}" for t, _ in self.must] + [f"-{t}" for t, _ in self.must_not]
        if self.dated:
            lo = fmt_date((self.lo or _MIN).isoformat()) if self.lo and self.lo > _MIN else None
            hi = fmt_date((self.hi or _MAX).isoformat()) if self.hi and self.hi < _MAX else None
            if self.empty_period:
                parts.append("période vide")
            elif lo and hi:
                parts.append(f"du {lo} au {hi}" if lo != hi else f"le {lo}")
            elif lo:
                parts.append(f"depuis le {lo}")
            elif hi:
                parts.append(f"jusqu'au {hi}")
        if self.project:
            parts.append(f"projet {self.project}")
        if self.types:
            parts.append(f"type {self.types}")
        parts += [f"page {p}" for p in self.pages]
        return " · ".join(parts)


def has_filters(text) -> bool:
    return bool(_ANY.search(text or ""))


def _year_month(v):
    """« octobre », « oct. 2025 », « 2025 », « 10/2025 », « 2025-10 » → plage d'un mois ou d'une année, sinon None."""
    from . import dates
    global _MONTH_YEAR
    if _MONTH_YEAR is None:
        _MONTH_YEAR = re.compile(r"^(?:en\s+|mois\s+d['e]\s*)?(" + "|".join(sorted(dates.MONTHS, key=len, reverse=True))
                                 + r")\.?(?:\s+((?:19|20)\d\d))?$")
    m = _YEAR.match(v)
    if m:
        y = int(m.group(1))
        return _dt.date(y, 1, 1), _dt.date(y, 12, 31)
    m = re.match(r"^(\d{1,2})/((?:19|20)\d\d)$", v) or re.match(r"^((?:19|20)\d\d)-(\d{1,2})$", v)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        y, mo = (b, a) if a <= 12 else (a, b)
        if 1 <= mo <= 12:
            return _month(y, mo)
        return None
    m = _MONTH_YEAR.match(v)
    if m:
        return None if m.group(2) is None else _month(int(m.group(2)), dates.MONTHS[m.group(1)])
    return None


def _month(y, mo):
    first = _dt.date(y, mo, 1)
    nxt = _dt.date(y + (mo == 12), mo % 12 + 1, 1)
    return first, nxt - _DAY


def date_range(value, today=None):
    """Valeur d'un filtre de date → (début, fin) à sa granularité naturelle, ou None si elle est illisible."""
    from . import dates
    today = today or _dt.date.today()
    v = fold(value or "").strip().replace("’", "'").rstrip(".")
    if not v:
        return None
    got = _year_month(v)
    if got:
        return got
    if re.fullmatch(r"(?:cette annee|l'annee en cours|cette an)", v):
        return _dt.date(today.year, 1, 1), _dt.date(today.year, 12, 31)
    if re.fullmatch(r"(?:l'annee (?:derniere|passee|precedente)|annee (?:derniere|passee)|l'an (?:dernier|passe))", v):
        return _dt.date(today.year - 1, 1, 1), _dt.date(today.year - 1, 12, 31)
    if re.fullmatch(r"(?:l'annee prochaine|annee prochaine|l'an prochain)", v):
        return _dt.date(today.year + 1, 1, 1), _dt.date(today.year + 1, 12, 31)
    rng = dates.query_range(v, today)
    if rng is None and v.split()[0] in dates.MONTHS:  # « octobre » seul : le mois le plus proche (query_range veut « en »)
        rng = dates.query_range("en " + v, today)
    if rng is None:
        iso = dates.parse(v, today, nearest=True)
        if iso:
            d = _dt.date.fromisoformat(iso)
            rng = (d, d)
    return rng


_LEAD_DASH = re.compile(r"\s*(-[^\W\d_][^\s\"']*)")


def parse(query, today=None):
    """Question → (question sans ses filtres, Filtres). Rien à analyser sans filtre (repérage par une expression).
    Un `-mot` sans guillemets en tête de question reste un mot (« -rf efface » : souvent une option de commande, et
    `brain q -rf` garde son conseil « brain q -- -rf ») ; pour exclure dès le début : `-"mot"`."""
    lead = _LEAD_DASH.match(query or "")
    if lead:
        rest, f = parse(query[lead.end():], today)
        return " ".join(f"{lead.group(1)} {rest}".split()), f
    f = Filtres()
    if not has_filters(query):
        return query, f
    today = today or _dt.date.today()
    if _OPEN_QUOTE.search(query or "") and query.count('"') % 2:
        f.errors.append("guillemet ouvert et jamais fermé")
    lo, hi = _MIN, _MAX

    def keyed(m):
        nonlocal lo, hi
        key = fold(m.group(1) or "").replace("'", "")
        key = "jusqu" if key == "jusqua" else key
        if m.group(2):
            key = "dt" + m.group(2)
        val = next((g for g in m.group(3, 4, 5) if g is not None), "").strip()
        if not val:
            f.errors.append(f"« {m.group(0)} » : valeur vide")
            return " "
        if key == "projet":
            f.project = val
        elif key == "type":
            f.types = val if not f.types else f"{f.types},{val}"
        elif key == "page":
            f.pages.append(val)
        else:
            rng = date_range(val, today)
            if rng is None:
                f.errors.append(f"date illisible : « {val} » (ex. 01/09, octobre, 2025, hier, la semaine dernière)")
                return " "
            start, end = rng
            low, high = _BOUNDS[key]
            pick = {"s": start, "e": end, "e+": end + _DAY, "s-": start - _DAY}
            if low:
                lo = max(lo, pick[low])
            if high:
                hi = min(hi, pick[high])
            f.dates.append((key, val, start, end))
        return " "

    rest = _KEYED.sub(keyed, query)

    def signed(m):
        raw = next(g for g in m.group(2, 3, 4) if g is not None)
        phrase = m.group(4) is None
        toks = tokenize(raw, keep_stop=True) if phrase else tokenize(raw)
        if not toks:  # « +le » : un mot vide, cherché tel quel
            toks = [fold(raw)]
        (f.must if m.group(1) == "+" else f.must_not).append((raw, toks))
        return " "

    rest = _SIGNED.sub(signed, rest)
    if f.dates:
        f.lo, f.hi = lo, hi
    return " ".join(rest.split()), f


def _contains(hay_set, hay_seq, toks) -> bool:
    if len(toks) == 1:
        return toks[0] in hay_set
    n = len(toks)
    return any(hay_seq[i:i + n] == toks for i in range(len(hay_seq) - n + 1))


def node_text(n) -> str:
    tags = n.get("tags") or []
    keys = (n.get("meta") or {}).get("keys") or ""
    return f"{n.get('title', '')}\n{n.get('body', '')}\n{' '.join(map(str, tags))}\n{keys}"


class Juge:
    """Applique des filtres déjà lus à des souvenirs. `brain` sert aux pages du wiki et au cache des dates citées."""

    def __init__(self, f, brain, cited=None):
        self.f = f
        self.cited = cited
        self.paths = {nid: (row or {}).get("path") or "" for nid, row in
                      ((brain.data.get("wiki") or {}).get("files") or {}).items()} if f.pages else {}

    def keep(self, n) -> bool:
        f = self.f
        if f.must or f.must_not:
            text = node_text(n)
            seq = tokenize(text, keep_stop=True)
            hay = set(seq) | set(tokenize(text))
            if any(not _contains(hay, seq, toks) for _, toks in f.must):
                return False
            if any(_contains(hay, seq, toks) for _, toks in f.must_not):
                return False
        if f.pages:
            path = self.paths.get(n["id"], "")
            if not path:
                return False
            low = path.lower()
            short = low.split("/", 1)[1] if "/" in low else low  # sans le dossier racine du wiki
            forms = {low, short, low.rsplit("/", 1)[-1]}
            forms |= {x[:-3] for x in forms if x.endswith(".md")}  # « Sources/* », « boutique », « boutique.md »
            if not any(fnmatch.fnmatchcase(p, pat) for pat in (x.lower() for x in f.pages) for p in forms):
                return False
        if f.dated:
            if f.empty_period:
                return False
            from .search import _periods
            about, written = _periods(n, self.cited)
            lo, hi = f.lo or _MIN, f.hi or _MAX
            if about:
                return any(a <= hi and b >= lo for a, b in about)
            return any(lo <= d <= hi for d in written)
        return True


def search(brain, rest, f, limit, project=None, types=None, include_archived=False, only_project=False, today=None):
    """Souvenirs qui passent les filtres `f` : classés par la question restante (`rest`) s'il en reste des mots, sinon
    les plus récents d'abord (à égalité, les plus importants). Même forme que `search.search_memories`."""
    from . import search as S
    from .common import days_since
    idx = S.memory_index(brain, include_archived)
    cited = S._cited(idx) if f.dated else None
    juge = Juge(f, brain, cited)
    if f.empty_period:
        return []
    if tokenize(rest):
        found = S.search_memories(brain, rest, limit=10 ** 6, project=project, types=types,
                                  include_archived=include_archived, expand=False, only_project=only_project,
                                  today=today, pool=max(80, idx.N))
        out = [r for r in found if juge.keep(r["node"])][:limit]
    else:
        rows = []
        for n in brain.nodes.values():
            if not include_archived and (n.get("status", "active") != "active" or not S.valid_today(n, today)):
                continue
            if types and n["type"] not in types:
                continue
            if only_project and project and n.get("project") != project and n["id"] != project:
                continue
            if juge.keep(n):
                rows.append(n)
        rows.sort(key=lambda n: (days_since(n.get("updated") or n.get("created")), -int(n.get("importance", 3) or 3),
                                 n["id"]))
        out = [{"key": n["id"], "score": 0.0, "node": n, "via": None} for n in rows[:limit]]
    if cited is not None and cited.changed:
        S._keep_cited(idx, cited)
    return out
