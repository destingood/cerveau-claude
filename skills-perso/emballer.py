#!/usr/bin/env python3
"""Fait le .zip d'une skill perso, prêt à importer dans claude.ai (Personnaliser → Skills → Ajouter).

Le dossier de la skill est à la racine de l'archive et porte le nom de la skill, comme claude.ai le demande.
Les fichiers de cache (__pycache__, .pyc) et les fichiers cachés ne sont pas mis.

    python skills-perso/emballer.py finance-micro-entreprise [dossier_de_sortie]
"""
import re
import sys
import zipfile
from pathlib import Path

ICI = Path(__file__).resolve().parent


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


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.cwd()
    print(f"✓ {emballer(ICI / sys.argv[1], dest)}")
