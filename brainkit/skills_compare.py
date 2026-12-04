"""`brain skill compare A B` (étape 41 du plan, Bloc J) : avant de fusionner deux versions d'une skill (la perso et
celle d'un plugin, par exemple), les consignes qui ne sont que d'un côté. C'est la preuve de « zéro règle perdue » :
la version gardée doit contenir toutes celles de l'autre.

A et B : un nom de skill (`ecommerce`, `cerveau:ecommerce`), un dossier ou un fichier. D'une skill, tous les `.md` de
son dossier sont lus (SKILL.md, références, fiches), sans suivre les liens symboliques, au plus MAX_FILES fichiers de
MAX_BYTES chacun. Une consigne est une phrase d'un paragraphe, d'une puce ou d'une ligne de tableau, ou la description
de l'en-tête ; les titres et les phrases de moins de MIN_WORDS mots n'en sont pas. Deux consignes sont la même si elles
sont identiques une fois normalisées (accents, casse, ponctuation, mise en forme), « reformulées » si leurs mots se
recouvrent à SIMILAR au moins (Jaccard, mots vides retirés). Lecture seule : rien n'est modifié."""
from __future__ import annotations

import os
import re
from pathlib import Path

from .common import fold, jaccard, short, tokenize

MAX_FILES, MAX_BYTES = 300, 2_000_000
MIN_WORDS = 4
SIMILAR = 0.6
SHOW = 40  # consignes montrées au plus de chaque côté

_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[«\"(`*A-ZÀ-ÖØ-Þ])")
_MARKUP = re.compile(r"\]\([^)]*\)|[`*_>#|\[\]]+")  # lien Markdown (adresse comprise), puis marques


def _units_of_text(text) -> list:
    """→ [(n° de ligne, texte d'origine)] : une entrée par consigne du texte Markdown."""
    from .skills import frontmatter
    meta, body = frontmatter(text)
    offset = text.count("\n", 0, len(text) - len(body)) if body and text.endswith(body) else 0
    units = []
    desc = " ".join(str(meta.get("description") or "").split())
    if desc:
        units.append((1, desc))
    block, start, fence = [], 0, False

    def flush():
        if block:
            units.extend((start, s) for s in _SENTENCE.split(" ".join(block)) if s.strip())
            block.clear()

    for i, raw in enumerate(body.splitlines(), offset + 1):
        line = raw.rstrip()
        if line.lstrip().startswith("```"):
            flush()
            fence = not fence
            continue
        if fence:  # une commande citée compte comme une consigne, ligne par ligne
            if line.strip():
                units.append((i, line.strip()))
            continue
        if not line.strip() or line.lstrip().startswith("#") or _TABLE_SEP.match(line):
            flush()
            continue
        if _BULLET.match(line) or line.lstrip().startswith("|"):
            flush()
            start = i
            block.append(_BULLET.sub("", line).strip())
        else:  # suite d'une puce ou d'un paragraphe
            if not block:
                start = i
            block.append(line.strip())
    flush()
    return units


def norm(text) -> str:
    """Texte d'une consigne sans mise en forme, accents ni ponctuation : la clé de l'égalité stricte."""
    return " ".join(re.findall(r"[a-z0-9]+", fold(_MARKUP.sub(" ", text))))


def files_of(ref, cat=None) -> tuple:
    """`ref` (nom de skill, dossier ou fichier) → (libellé, dossier de base, [fichiers .md]). ValueError si inconnu."""
    p = Path(str(ref)).expanduser()
    if not p.exists():
        cat = cat if cat is not None else _catalog()
        hits = [s for s in cat if s["name"] == ref] or [s for s in cat if s["name"].partition(":")[2] == ref]
        if not hits:
            raise ValueError(f"skill introuvable : {ref} (un nom de `brain skill ls`, un dossier ou un fichier)")
        if len(hits) > 1:
            raise ValueError(f"« {ref} » désigne plusieurs skills : {', '.join(s['name'] for s in hits)} — "
                             "écris le nom complet")
        p = Path(hits[0]["path"])
        if p.name.upper() == "SKILL.MD":
            p = p.parent
    if p.is_file():
        return str(p), p.parent, [p]
    found = []
    for root, dirs, names in os.walk(p, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for n in sorted(names):
            f = Path(root) / n
            if n.lower().endswith(".md") and not f.is_symlink() and len(found) < MAX_FILES:
                found.append(f)
    return str(p), p, found


def _catalog() -> list:
    from . import skills
    from .common import load_config
    return skills.index(os.getcwd(), load_config().get("skills") or {})


def units_of(base, files) -> list:
    """→ [{"where": "fichier:ligne", "text", "key", "toks"}] des consignes de ces fichiers, doublons exacts retirés."""
    out, seen = [], set()
    for f in files:
        try:
            if f.stat().st_size > MAX_BYTES:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = f.relative_to(base).as_posix() if f.is_relative_to(base) else f.name
        for line, raw in _units_of_text(text):
            key = norm(raw)
            if len(key.split()) < MIN_WORDS or key in seen:
                continue
            seen.add(key)
            out.append({"where": f"{rel}:{line}", "text": raw, "key": key, "toks": set(tokenize(raw))})
    return out


def _match(units, others) -> dict:
    """Chaque consigne de `units` → "same" (identique dans `others`), "close" (reformulée) ou "only"."""
    keys = {u["key"] for u in others}
    by_tok = {}
    for j, u in enumerate(others):
        for t in u["toks"]:
            by_tok.setdefault(t, []).append(j)
    res = {}
    for i, u in enumerate(units):
        if u["key"] in keys:
            res[i] = "same"
            continue
        cand = {j for t in u["toks"] for j in by_tok.get(t, ())}
        res[i] = "close" if any(jaccard(u["toks"], others[j]["toks"]) >= SIMILAR for j in cand) else "only"
    return res


def compare(ref_a, ref_b, cat=None) -> tuple:
    """→ (code, texte) : 0 si une version contient toutes les consignes de l'autre, 1 sinon, 2 si une est introuvable
    ou vide."""
    try:
        (la, ba, fa), (lb, bb, fb) = files_of(ref_a, cat), files_of(ref_b, cat)
    except ValueError as exc:
        return 2, f"✗ {exc}"
    ua, ub = units_of(ba, fa), units_of(bb, fb)
    if not ua or not ub:
        empty = la if not ua else lb
        return 2, f"✗ aucune consigne lue dans {empty} (fichiers .md vides, trop gros ou absents)"
    ma, mb = _match(ua, ub), _match(ub, ua)
    only_a = [u for i, u in enumerate(ua) if ma[i] == "only"]
    only_b = [u for i, u in enumerate(ub) if mb[i] == "only"]

    def line(tag, label, files, units, m):
        same = sum(1 for v in m.values() if v == "same")
        close = sum(1 for v in m.values() if v == "close")
        return (f"{tag} {label} : {len(files)} fichier(s), {len(units)} consignes · {same + close} retrouvées de "
                f"l'autre côté ({same} identiques, {close} reformulées) · {len(units) - same - close} seulement ici")

    L = [line("A", la, fa, ua, ma), line("B", lb, fb, ub, mb)]
    for tag, only in (("A", only_a), ("B", only_b)):
        if only:
            L.append(f"\nSeulement dans {tag} ({len(only)}) :")
            L += [f"  {u['where']}  « {short(u['text'], 160)} »" for u in only[:SHOW]]
            if len(only) > SHOW:
                L.append(f"  … {len(only) - SHOW} de plus")
    if not only_a and not only_b:
        L.append("\n✓ Mêmes consignes des deux côtés : garder l'une ou l'autre ne perd rien.")
        return 0, "\n".join(L)
    if not only_a:
        L.append("\n✓ B contient toutes les consignes de A : garder B ne perd rien.")
        return 0, "\n".join(L)
    if not only_b:
        L.append("\n✓ A contient toutes les consignes de B : garder A ne perd rien.")
        return 0, "\n".join(L)
    L.append("\n✗ Chacune a des consignes que l'autre n'a pas : avant de retirer une version, reporter dans celle que "
             "tu gardes les consignes listées de l'autre, puis relancer la comparaison.")
    return 1, "\n".join(L)
