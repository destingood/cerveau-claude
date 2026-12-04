"""`brain skill compare A B` (étape 38 du plan, Bloc I) : avant de fusionner deux versions d'une skill, les consignes qui
ne sont que d'un côté. Découpage en consignes, égalité malgré la mise en forme, reformulation proche, version qui
contient l'autre, recherche par nom (skill perso), dossiers cachés et liens symboliques ignorés, codes de sortie 0/1/2.

Lancement : python tests/test_skills_compare.py   (sortie : « N vérifications OK, M échec(s) »)"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-compare-test-"))
CODE = Path(__file__).resolve().parent.parent
os.environ["CLAUDE_CONFIG_DIR"] = str(TMP / "claude")  # jamais le vrai PC
os.environ["BRAIN_HOME"] = str(TMP / "brain")
os.environ.pop("BRAIN_WIKI", None)
sys.path.insert(0, str(CODE))
OK, FAIL = [], []


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-700:]}" if detail else ""))


def skill(folder, text, **more):
    d = TMP / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(text, encoding="utf-8")
    for rel, body in more.items():
        f = d / rel.replace("__", "/")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body, encoding="utf-8")
    return d


def brain(*args):
    r = subprocess.run([sys.executable, str(CODE / "brain.py"), *map(str, args)], capture_output=True,
                       env=os.environ.copy(), cwd=str(TMP), timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


from brainkit import skills_compare as sc  # noqa: E402

BASE = """---
name: boutique
description: Quand il faut monter une boutique en ligne, choisir les produits et écrire les fiches produit.
---
# Boutique

Avant de choisir un produit, vérifier la marge nette sur trois fournisseurs. Ne jamais promettre un délai de livraison
qu'on ne tient pas.

## Fiches

- Écrire le titre avec le mot-clé principal en tête de phrase.
- Mettre **trois** photos au moins, dont une [en situation](https://exemple.fr/guide).
- Ok.

| Étape | Consigne |
|---|---|
| Prix | Afficher le prix TTC avec les frais de port compris |

```bash
python outils/marge.py --fournisseurs 3
```
"""

# ------------------------------------------------------------------ 1. découpage en consignes
units = sc._units_of_text(BASE)
texts = [t for _, t in units]
check(texts and texts[0].startswith("Quand il faut monter une boutique") and units[0][0] == 1,
      "la description de l'en-tête est une consigne (ligne 1)", units[:2])
check(any(t.startswith("Avant de choisir un produit") for t in texts)
      and any(t.startswith("Ne jamais promettre un délai de livraison qu'on ne tient pas") for t in texts),
      "un paragraphe sur deux lignes est coupé en phrases, la suite de ligne recollée", texts)
check(not any(t.startswith(("Boutique", "Fiches", "#")) for t in texts), "les titres ne sont pas des consignes", texts)
check(any("Afficher le prix TTC" in t for t in texts) and not any(set(t) <= set("|-: ") for t in texts),
      "une ligne de tableau est une consigne, la ligne de séparation non", texts)
check("python outils/marge.py --fournisseurs 3" in texts, "une commande citée compte, ligne par ligne", texts)
where = {t: n for n, t in units}
check(where.get("Écrire le titre avec le mot-clé principal en tête de phrase.") == 12,
      "chaque consigne garde son n° de ligne dans le fichier, en-tête compris", where)
check(sc.norm("Mettre **trois** photos, dont une [en situation](https://x.fr/a).") ==
      sc.norm("mettre trois photos dont une en situation"),
      "normalisation : gras, lien (adresse comprise), casse et ponctuation n'y changent rien")
check(sc.norm("Écrire à l'été") == sc.norm("ecrire a l ete"), "normalisation : accents retirés")

# ------------------------------------------------------------------ 2. deux versions identiques à la mise en forme près
same = BASE.replace("**trois**", "trois").replace("Écrire le titre", "écrire le titre")
a, b = skill("perso/boutique", BASE), skill("plugin/boutique", same)
code, out = sc.compare(a, b, [])
check(code == 0 and "Mêmes consignes des deux côtés" in out and "Seulement dans" not in out,
      "mêmes consignes, mise en forme différente : code 0, rien de perdu", out)

# ------------------------------------------------------------------ 3. B contient A et une consigne de plus
plus = BASE + "\nToujours relire la fiche sur téléphone avant de la publier.\n"
b2 = skill("plugin2/boutique", plus)
code, out = sc.compare(a, b2, [])
check(code == 0 and "B contient toutes les consignes de A : garder B ne perd rien" in out
      and "Seulement dans B (1)" in out and "SKILL.md:24" in out and "relire la fiche sur téléphone" in out,
      "B contient A plus une consigne : code 0, la consigne propre à B montrée avec fichier:ligne", out)
code, out = sc.compare(b2, a, [])
check(code == 0 and "A contient toutes les consignes de B : garder A ne perd rien" in out,
      "dans l'autre sens : A contient B", out)

# ------------------------------------------------------------------ 4. chacune a ses consignes, reformulation proche
mine = BASE.replace("Ne jamais promettre un délai de livraison\nqu'on ne tient pas.",
                    "Ne jamais promettre un délai de livraison que l'on ne tient pas.")
mine += "\nGarder une copie des factures fournisseurs pendant dix ans.\n"
theirs = BASE.replace("- Ok.\n", "") + "\nRépondre aux avis négatifs sous vingt-quatre heures, sans copier-coller.\n"
c, d = skill("v1/boutique", mine), skill("v2/boutique", theirs)
code, out = sc.compare(c, d, [])
check(code == 1 and "Seulement dans A (1)" in out and "factures fournisseurs" in out
      and "Seulement dans B (1)" in out and "avis négatifs" in out and "Chacune a des consignes" in out,
      "chacune a sa consigne : code 1, les deux listées, conseil de reporter avant de retirer", out)
check("délai de livraison" not in out.split("Seulement dans", 1)[-1] and "1 reformulées" in out,
      "une phrase reformulée (« qu'on » / « que l'on ») est retrouvée, pas listée comme perdue", out)
check("« Ok. »" not in out and "Ok." not in out.split("Seulement dans", 1)[-1],
      f"une phrase de moins de {sc.MIN_WORDS} mots n'est pas une consigne", out)

# ------------------------------------------------------------------ 5. tous les .md du dossier, sauf cachés et liens
e = skill("dossier/boutique", BASE, references__prix_md="")
(e / "references" / "prix_md").unlink()
(e / "references" / "prix.md").write_text("Arrondir les prix à 9 centimes près pour les produits phares.\n",
                                          encoding="utf-8")
(e / ".brouillon").mkdir()
(e / ".brouillon" / "vieux.md").write_text("Une vieille consigne oubliée dans un dossier caché du tout.\n",
                                           encoding="utf-8")
outside = TMP / "ailleurs.md"
outside.write_text("Consigne venue d'ailleurs par un lien symbolique vers le disque.\n", encoding="utf-8")
try:
    os.symlink(outside, e / "lien.md")
    linked = True
except (OSError, NotImplementedError):  # Windows sans le droit de créer un lien : la vérification est sautée
    linked = False
code, out = sc.compare(e, a, [])
check(code == 0 and "2 fichier(s)" in out.splitlines()[0] and "references/prix.md:1" in out
      and "Arrondir les prix" in out,
      "les .md d'un sous-dossier (références) sont lus, chemin relatif montré", out)
check("vieille consigne" not in out, "un dossier caché n'est pas lu", out)
if linked:
    check("venue d'ailleurs" not in out, "un lien symbolique n'est pas suivi", out)
code, out = sc.compare(a / "SKILL.md", b2 / "SKILL.md", [])
check(code == 0 and "1 fichier(s)" in out, "A et B peuvent être des fichiers", out)

# ------------------------------------------------------------------ 6. noms, erreurs
cat = [{"name": "boutique", "path": str(a / "SKILL.md")}, {"name": "cerveau:boutique", "path": str(b2 / "SKILL.md")},
       {"name": "autre:boutique", "path": str(b / "SKILL.md")}]
code, out = sc.compare("cerveau:boutique", "boutique", cat)
check(code == 0 and "A contient toutes les consignes de B" in out and str(b2) in out,
      "un nom complet (plugin:skill) et un nom perso sont retrouvés dans le catalogue", out)
code, out = sc.compare("boutique", "introuvable", cat)
check(code == 2 and "skill introuvable : introuvable" in out, "skill inconnue : code 2, message clair", out)
code, out = sc.compare("boutique", "boutique", cat[1:])
check(code == 2 and "désigne plusieurs skills" in out and "cerveau:boutique" in out and "autre:boutique" in out,
      "nom court qui désigne deux skills de plugins : code 2, les noms complets proposés", out)
vide = TMP / "vide"
vide.mkdir()
code, out = sc.compare(vide, a, [])
check(code == 2 and "aucune consigne lue" in out, "dossier sans consigne : code 2", out)

# ------------------------------------------------------------------ 7. la commande : skill perso par son nom, codes 0/1/2
perso = TMP / "claude" / "skills" / "boutique"
shutil.copytree(c, perso)
code, out = brain("skill", "compare", "boutique", d)
check(code == 1 and "Seulement dans A (1)" in out and "factures fournisseurs" in out,
      "`brain skill compare boutique <dossier>` : la skill perso trouvée par son nom, code 1", out)
code, out = brain("skill", "compare", "boutique", perso)
check(code == 0 and "Mêmes consignes" in out, "`brain skill compare` : même skill des deux côtés, code 0", out)
code, out = brain("skill", "compare", "boutique", "nulle-part")
check(code == 2 and "skill introuvable" in out, "`brain skill compare` : skill inconnue, code 2", out)
code, out = brain("skill", "compare", "boutique")
check(code == 2 and "usage : brain skill compare <A> <B>" in out,
      "`brain skill compare` avec un seul nom : usage, code 2 (pas 1, réservé aux différences)", out)
code, out = brain("--help")
check(code == 0 and "compare <A> <B>" in " ".join(out.split()), "`brain -h` cite `skill compare <A> <B>`", out[-3000:])

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
