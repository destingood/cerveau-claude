#!/usr/bin/env python3
"""Fait le .zip d'une skill perso, prêt à importer dans claude.ai (Personnaliser → Skills → Ajouter).

Le dossier de la skill est à la racine de l'archive et porte le nom de la skill, comme claude.ai le demande.
Les fichiers de cache (__pycache__, .pyc) et les fichiers cachés ne sont pas mis.

Une skill de DEPUIS_PLUGIN n'a pas de source ici : sa version claude.ai est fabriquée à partir de la skill du plugin,
qui fait foi (audit du contexte du 09/12). Le corps est la version autonome du plugin (sans le cerveau ni ses commandes), les
modules et les outils hors ligne sont recopiés tels quels, et une table dit quand lire chacun.

    python skills-perso/emballer.py finance-micro-entreprise [dossier_de_sortie]
    python skills-perso/emballer.py cerveau-ecommerce [dossier_de_sortie]
"""
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
PLUGIN = ICI.parent

# nom de la skill claude.ai → comment la fabriquer à partir de la skill du plugin
DEPUIS_PLUGIN = {
    "cerveau-ecommerce": {
        "source": "ecommerce",
        "titre": "Cerveau e-commerce",
        "description": "Boutique en ligne qui doit vendre plus sans pub (Shopify, Etsy, Vinted…) : audit, SEO, GEO, "
                       "fiches, prix et marges, conformité. Pas pour Claude Code avec le plugin cerveau : "
                       "cerveau:ecommerce.",
        "corps": "assets/prompt-maitre.md",  # version autonome : ni le cerveau, ni ses commandes
        "dossiers": ("references", "assets"),
        # outils sans réseau ni compte : ceux qui lisent un site ou publient restent dans le plugin
        "scripts": ("unit_economics.py", "relire_texte.py", "tirage.py", "panel_clients.py"),
    },
}


def nom_de(skill: Path) -> str:
    texte = (skill / "SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"^name:\s*\"?([^\"\n]+?)\"?\s*$", texte, re.M)
    if not m:
        raise ValueError(f"{skill}/SKILL.md : pas de « name: » dans l'en-tête")
    return m.group(1)


def fichiers(skill: Path) -> list:
    return sorted(p for p in skill.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                  and p.suffix != ".pyc" and not any(x.startswith(".") for x in p.relative_to(skill).parts))


def emballer(skill: Path, sortie: Path) -> Path:
    nom = nom_de(skill)
    if nom != skill.name:
        raise ValueError(f"le dossier ({skill.name}) doit porter le nom de la skill ({nom})")
    sortie.mkdir(parents=True, exist_ok=True)
    archive = sortie / f"{nom}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for p in fichiers(skill):
            z.write(p, f"{nom}/{p.relative_to(skill).as_posix()}")
    return archive


def version_du_plugin() -> str:
    texte = (PLUGIN / "brainkit" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r"^__version__\s*=\s*\"([^\"]+)\"", texte, re.M)
    return m.group(1) if m else "?"


def titre(p: Path) -> str:
    for ligne in p.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("# "):
            return ligne[2:].strip()
        if p.suffix == ".py" and ligne.startswith('"""'):  # « Sujet : détail » → le sujet
            return ligne.strip('"').split(" : ")[0].strip()
    return p.stem


def corps_autonome(texte: str) -> str:
    """Le texte de la version à coller : ce qui suit la première ligne « --- »."""
    parties = re.split(r"^---\s*$", texte, maxsplit=1, flags=re.M)
    if len(parties) != 2 or not parties[1].strip():
        raise ValueError("version autonome : pas de ligne « --- » avant le texte à coller")
    return parties[1].strip() + "\n"


def fabriquer(nom: str, dest: Path) -> Path:
    """Écrit dans dest/<nom>/ la version claude.ai d'une skill du plugin. → le dossier."""
    regle = DEPUIS_PLUGIN[nom]
    source = PLUGIN / "skills" / regle["source"]
    dossier = dest / nom
    dossier.mkdir(parents=True)
    corps = source / regle["corps"]
    table = []
    for sous in regle["dossiers"]:
        for p in fichiers(source / sous):
            if p == corps:
                continue
            rel = p.relative_to(source).as_posix()
            (dossier / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dossier / rel)
            table.append((rel, titre(p)))
    for nom_script in regle["scripts"]:
        p = source / "scripts" / nom_script
        (dossier / "scripts").mkdir(exist_ok=True)
        shutil.copyfile(p, dossier / "scripts" / nom_script)
        table.append((f"scripts/{nom_script}", titre(p)))
    lignes = [
        "---", f"name: {nom}", f"description: \"{regle['description']}\"", "---", "",
        f"<!-- Fabriquée par skills-perso/emballer.py à partir de skills/{regle['source']} du plugin cerveau "
        f"{version_du_plugin()}, qui fait foi : la modifier dans le plugin, jamais ici. -->", "",
        f"# {regle['titre']}", "",
        corps_autonome(corps.read_text(encoding="utf-8")),
        "## Modules et outils (lire seulement celui que la demande touche)", "",
        "| Fichier | Sujet |", "|---|---|",
        *(f"| `{rel}` | {t} |" for rel, t in table), "",
        "Les modules citent parfois `brain …` : c'est la mémoire du plugin cerveau, absente ici. Garde la fiche "
        "contexte de la boutique dans la conversation ou dans un Projet. Les outils tournent en Python, sans réseau : "
        "`python scripts/<outil>.py --aide`.", "",
    ]
    # Fins de ligne Unix partout : sous Windows, write_text écrirait \r\n et l'en-tête ne se lirait plus.
    (dossier / "SKILL.md").write_text("\n".join(lignes), encoding="utf-8", newline="\n")
    return dossier


def emballer_nom(nom: str, sortie: Path) -> Path:
    if nom not in DEPUIS_PLUGIN:
        return emballer(ICI / nom, sortie)
    with tempfile.TemporaryDirectory(prefix="cerveau-emballer-") as tmp:
        return emballer(fabriquer(nom, Path(tmp)), sortie)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.cwd()
    print(f"✓ {emballer_nom(sys.argv[1], dest)}")
