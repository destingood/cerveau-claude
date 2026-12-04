"""Sources d'une skill à acquérir (étape 40 du plan, Bloc I) : GitHub, prompts.chat, un dossier local.

On lit des octets, jamais on ne lance quoi que ce soit : ils vont en quarantaine (acquerir.py), puis à l'audit.

Forme d'une source :
- `github:<propriétaire>/<dépôt>[/<chemin du dossier>][@<branche, tag ou commit>]`, ou l'adresse
  `https://github.com/<propriétaire>/<dépôt>[/tree/<ref>/<chemin>]` (aussi `/blob/<ref>/<chemin>/SKILL.md`) ;
- `prompts.chat:<id>` (la bibliothèque déjà branchée sur le cerveau, promptlib.py) ;
- un dossier local qui contient un SKILL.md.

Version épinglée : pour GitHub, la branche est résolue UNE fois en commit, puis tout est lu à ce commit (l'arbre et
chaque fichier : `raw.githubusercontent.com/<p>/<d>/<commit>/…`, adresse construite ici, jamais reprise d'une
réponse) ; pour les autres, l'empreinte du contenu. Bornes : nombre de fichiers, taille de chacun et du tout.
Ce qui ne peut pas être copié tel quel devient un constat de l'audit : lien symbolique ou sous-module (refusée),
nom de fichier impossible sous Windows (à vérifier, fichier non copié). BRAIN_OFFLINE=1 : aucun appel réseau."""
from __future__ import annotations

import json
import os
import re
from urllib.parse import quote

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
MAX_FILES, MAX_FILE, MAX_TOTAL = 200, 1_000_000, 10_000_000  # une skill : quelques dizaines de fichiers texte
MAX_TREE = 30_000_000  # arbre d'un dépôt (JSON) : au-delà, donner le chemin d'un dépôt plus petit
TIMEOUT = 20.0
REFUS, VERIF = "refus", "verif"  # = skills_audit.REFUS, VERIF (constats au même format)

OWNER = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
REPO = r"[A-Za-z0-9._-]{1,100}"
REF = r"[A-Za-z0-9._/-]{1,120}"
_GH = re.compile(rf"(?:github:)?({OWNER})/({REPO}?)(?:\.git)?((?:/[^@\s]+)?)(?:@({REF}))?")
_URL = re.compile(rf"(?:https?://)?(?:www\.)?github\.com/({OWNER})/({REPO}?)(?:\.git)?"
                  rf"(?:/(?:tree|blob)/([A-Za-z0-9._-]{{1,120}})((?:/[^?#\s]*)?))?/?(?:[?#].*)?")
_PC = re.compile(r"prompts\.chat:([A-Za-z0-9_-]{1,40})")
_SHA = re.compile(r"[0-9a-f]{40}")
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f​-‏‪-‮⁦-⁩﻿]")
_WIN_BAD = re.compile(r'[<>:"|?*]|[. ]$')
_WIN_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class Choice(Exception):
    """La source désigne un dépôt, pas une skill : `paths` liste les dossiers qui contiennent un SKILL.md."""

    def __init__(self, message, paths):
        super().__init__(message)
        self.paths = paths


def clean(text, n) -> str:
    """Texte d'un site, qui entre dans le contexte de Claude : sans caractère de contrôle ni d'inversion, borné."""
    return " ".join(_CTRL.sub(" ", str(text or "")).split())[:n]


def _finding(level, rel, reason) -> dict:
    return {"niveau": level, "fichier": rel, "ligne": 0, "raison": reason}


def _rel_problem(rel) -> str:
    """Chemin relatif d'un fichier reçu → "" s'il est sain, "danger" s'il sort du dossier, sinon la raison (Windows)."""
    if not rel or len(rel) > 400 or "\\" in rel or rel.startswith("/") or re.match(r"[A-Za-z]:", rel) or _CTRL.search(rel):
        return "danger"
    parts = rel.split("/")
    if len(parts) > 10 or any(p in ("", ".", "..") for p in parts):
        return "danger"
    for p in parts:
        if len(p) > 128 or _WIN_BAD.search(p) or p.split(".")[0].lower() in _WIN_NAMES:
            return "nom de fichier impossible sous Windows (non copié)"
    return ""


def _add(files, findings, rel, data) -> None:
    why = _rel_problem(rel)
    if why == "danger":
        findings.append(_finding(REFUS, clean(rel, 120), "chemin de fichier qui sort du dossier de la skill (non copié)"))
    elif why:
        findings.append(_finding(VERIF, clean(rel, 120), why))
    else:
        files[rel] = data


# ------------------------------------------------------------------------------------------ forme d'une source
def parse(src) -> dict:
    """Texte d'une source → {"kind": "github"|"prompts"|"local", …}. ValueError si elle n'est pas reconnue."""
    src = str(src or "").strip()
    m = _PC.fullmatch(src)
    if m:
        return {"kind": "prompts", "id": m.group(1), "source": f"prompts.chat:{m.group(1)}"}
    m = _URL.fullmatch(src)
    if m:
        owner, repo, ref, path = m.group(1), m.group(2), m.group(3) or "", (m.group(4) or "").strip("/")
        if path.endswith("SKILL.md"):  # adresse d'un SKILL.md (/blob/…) : son dossier
            path = path[: -len("SKILL.md")].strip("/")
        return _github(owner, repo, path, ref)
    if os.path.isdir(src):
        return {"kind": "local", "dir": os.path.abspath(src), "source": os.path.abspath(src)}
    m = _GH.fullmatch(src)
    if m and (src.startswith("github:") or src.count("/") >= 1 and not os.path.exists(src)):
        return _github(m.group(1), m.group(2), (m.group(3) or "").strip("/"), m.group(4) or "")
    raise ValueError(f"source non reconnue : « {clean(src, 120)} » (github:<propriétaire>/<dépôt>[/<chemin>][@<ref>], "
                     "adresse github.com, prompts.chat:<id> ou dossier local)")


def _github(owner, repo, path, ref) -> dict:
    if repo in (".", "..") or (path and _rel_problem(path) == "danger") or ".." in ref.split("/"):
        raise ValueError("source GitHub invalide (chemin ou ref)")
    return {"kind": "github", "owner": owner, "repo": repo, "path": path, "ref": ref,
            "source": f"github:{owner}/{repo}" + (f"/{path}" if path else "") + (f"@{ref}" if ref else "")}


# ------------------------------------------------------------------------------------------ réseau
def _http(url, accept="application/vnd.github+json", limit=MAX_FILE) -> bytes:
    """GET borné (taille, délai) → octets. RuntimeError avec la raison en français sinon."""
    if os.environ.get("BRAIN_OFFLINE"):
        raise RuntimeError("réseau désactivé (BRAIN_OFFLINE)")
    import urllib.request
    from . import __version__
    from .common import network_reason
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"cerveau-claude/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = r.read(limit + 1)
    except OSError as exc:
        raise RuntimeError(f"{url.split('?')[0]} : {network_reason(exc) or exc}") from None
    if len(data) > limit:
        raise RuntimeError(f"{url.split('?')[0]} : plus de {limit // 1_000_000 or 1} Mo, trop gros pour une skill")
    return data


def _json(url, limit=MAX_FILE):
    try:
        return json.loads(_http(url, limit=limit).decode("utf-8", "replace"))
    except ValueError:
        raise RuntimeError(f"{url.split('?')[0]} : réponse illisible") from None


def resolve(owner, repo, ref) -> str:
    """Branche, tag ou commit → le commit exact (40 caractères hexadécimaux)."""
    sha = _http(f"{API}/repos/{owner}/{repo}/commits/{quote(ref or 'HEAD', safe='')}",
                accept="application/vnd.github.sha", limit=200).decode("ascii", "replace").strip()
    if not _SHA.fullmatch(sha):
        raise RuntimeError(f"github:{owner}/{repo} : « {clean(ref or 'HEAD', 60)} » ne donne pas de commit")
    return sha


def tree(owner, repo, sha) -> list:
    """Arbre complet du dépôt à ce commit → [{"path", "mode", "type", "size"}] (une seule demande)."""
    data = _json(f"{API}/repos/{owner}/{repo}/git/trees/{sha}?recursive=1", limit=MAX_TREE)
    if not isinstance(data, dict) or not isinstance(data.get("tree"), list):
        raise RuntimeError(f"github:{owner}/{repo} : arbre du dépôt illisible")
    if data.get("truncated"):
        raise RuntimeError(f"github:{owner}/{repo} : dépôt trop grand pour être lu d'un coup")
    return [e for e in data["tree"] if isinstance(e, dict) and isinstance(e.get("path"), str)]


def skill_dirs(entries, under="") -> list:
    """Dossiers (sous `under`) qui contiennent un SKILL.md, du moins profond au plus profond."""
    pre = f"{under}/" if under else ""
    found = {e["path"][: -len("SKILL.md")].rstrip("/") for e in entries
             if e.get("type") == "blob" and e["path"].startswith(pre)
             and (e["path"] == f"{pre}SKILL.md" or e["path"].endswith("/SKILL.md"))}
    return sorted(found, key=lambda p: (p.count("/"), p))


def _from_github(s) -> dict:
    sha = resolve(s["owner"], s["repo"], s["ref"])
    entries = tree(s["owner"], s["repo"], sha)
    base = f"github:{s['owner']}/{s['repo']}"
    path = s["path"]
    if not any(e["path"] == (f"{path}/SKILL.md" if path else "SKILL.md") for e in entries):
        dirs = skill_dirs(entries, path)
        where = f"{base}/{path}" if path else base
        raise Choice(f"{where} n'est pas le dossier d'une skill" + (f" : {len(dirs)} skill(s) dedans" if dirs
                                                                     else " et n'en contient aucune"),
                     [f"{base}/{d}" + (f"@{s['ref']}" if s["ref"] else "") for d in dirs[:30] if d])
    pre = f"{path}/" if path else ""
    files, findings, total = {}, [], 0
    mine = [e for e in entries if e["path"].startswith(pre) and e.get("type") in ("blob", "commit")]
    if len([e for e in mine if e.get("type") == "blob"]) > MAX_FILES:
        raise RuntimeError(f"{base}/{path} : plus de {MAX_FILES} fichiers, ce n'est pas une skill ordinaire")
    for e in mine:
        rel = e["path"][len(pre):]
        if e.get("type") == "commit":
            findings.append(_finding(VERIF, clean(rel, 120), "sous-module git (autre dépôt, non copié)"))
        elif str(e.get("mode")) == "120000":
            findings.append(_finding(REFUS, clean(rel, 120), "lien symbolique dans le dépôt (non copié)"))
        elif int(e.get("size") or 0) > MAX_FILE:
            findings.append(_finding(VERIF, clean(rel, 120), f"fichier de plus de {MAX_FILE // 1_000_000} Mo (non copié)"))
        elif not _rel_problem(rel):
            total += int(e.get("size") or 0)
            if total > MAX_TOTAL:
                raise RuntimeError(f"{base}/{path} : plus de {MAX_TOTAL // 1_000_000} Mo en tout, trop gros pour une skill")
            _add(files, findings, rel, _http(f"{RAW}/{s['owner']}/{s['repo']}/{sha}/{quote(e['path'])}",
                                             accept="*/*"))
        else:
            _add(files, findings, rel, b"")
    return {"files": files, "findings": findings, "commit": sha, "hint": path.rsplit("/", 1)[-1] or s["repo"],
            "source": f"{base}" + (f"/{path}" if path else "") + (f"@{s['ref']}" if s["ref"] else ""),
            "ref": s["ref"]}


def _from_prompts(s) -> dict:
    from .promptlib import call
    try:
        data = call("get_skill", {"id": s["id"]}, timeout=TIMEOUT)
    except (RuntimeError, OSError, ValueError) as exc:
        raise RuntimeError(f"prompts.chat:{s['id']} : {clean(exc, 160)}") from None
    got = data.get("files") if isinstance(data, dict) else None
    if not isinstance(got, list) or not got:
        raise RuntimeError(f"prompts.chat:{s['id']} : pas une skill (aucun fichier)")
    if len(got) > MAX_FILES:
        raise RuntimeError(f"prompts.chat:{s['id']} : plus de {MAX_FILES} fichiers")
    files, findings, total = {}, [], 0
    for f in got:
        if not isinstance(f, dict):
            continue
        rel = str(f.get("filename") or f.get("path") or f.get("name") or "")
        data_ = str(f.get("content") or "").encode("utf-8")
        total += len(data_)
        if len(data_) > MAX_FILE or total > MAX_TOTAL:
            raise RuntimeError(f"prompts.chat:{s['id']} : trop gros pour une skill")
        _add(files, findings, rel, data_)
    return {"files": files, "findings": findings, "commit": "", "source": s["source"], "ref": "",
            "hint": clean(data.get("title") or s["id"], 60)}


def _from_local(s) -> dict:
    root = s["dir"]
    files, findings, total = {}, [], 0
    for cur, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "__pycache__", "node_modules"))
        for d in list(dirs):
            if os.path.islink(os.path.join(cur, d)):
                dirs.remove(d)
                findings.append(_finding(REFUS, os.path.relpath(os.path.join(cur, d), root).replace(os.sep, "/"),
                                         "lien symbolique (non copié)"))
        for n in sorted(names):
            p = os.path.join(cur, n)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if os.path.islink(p):
                findings.append(_finding(REFUS, rel, "lien symbolique (non copié)"))
                continue
            if not os.path.isfile(p):
                continue
            if len(files) >= MAX_FILES:
                raise RuntimeError(f"{root} : plus de {MAX_FILES} fichiers, ce n'est pas une skill ordinaire")
            size = os.path.getsize(p)
            if size > MAX_FILE:
                findings.append(_finding(VERIF, rel, f"fichier de plus de {MAX_FILE // 1_000_000} Mo (non copié)"))
                continue
            total += size
            if total > MAX_TOTAL:
                raise RuntimeError(f"{root} : plus de {MAX_TOTAL // 1_000_000} Mo en tout, trop gros pour une skill")
            with open(p, "rb") as fh:
                _add(files, findings, rel, fh.read(MAX_FILE + 1))
    return {"files": files, "findings": findings, "commit": "", "source": s["source"], "ref": "",
            "hint": os.path.basename(root.rstrip("/\\"))}


def fetch(src) -> dict:
    """Source → {"files": {chemin: octets}, "findings": constats d'avant l'audit, "commit", "source", "ref", "hint"}.
    RuntimeError (réseau, taille), ValueError (forme), Choice (un dépôt, pas une skill)."""
    s = parse(src) if isinstance(src, str) else src
    return {"github": _from_github, "prompts": _from_prompts, "local": _from_local}[s["kind"]](s)


# ------------------------------------------------------------------------------------------ recherche
def search_github(words, n=5) -> list:
    """Dépôts GitHub de skills pour ces mots (anglais de préférence), les plus étoilés d'abord."""
    q = " ".join(words[:5]) + " claude skill in:name,description,readme"
    data = _json(f"{API}/search/repositories?q={quote(q)}&sort=stars&order=desc&per_page={max(1, min(n, 10))}")
    out = []
    for it in (data.get("items") if isinstance(data, dict) else None) or []:
        if not isinstance(it, dict) or not re.fullmatch(rf"{OWNER}/{REPO}", str(it.get("full_name") or "")):
            continue
        lic = it.get("license") if isinstance(it.get("license"), dict) else {}
        out.append({"ref": f"github:{it['full_name']}", "titre": clean(it.get("description"), 160),
                    "etoiles": it.get("stargazers_count") if isinstance(it.get("stargazers_count"), int) else 0,
                    "maj": clean(it.get("pushed_at"), 10), "licence": clean(lic.get("spdx_id"), 20)})
    return out
