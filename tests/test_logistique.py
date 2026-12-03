"""Le déménagement, la logistique (Bloc G du plan, étape 25), lancée comme l'utilisateur la lance.

- la table des volumes : des volumes positifs, aucun nom qui désigne deux objets, des pièces qui ne citent que des objets
  connus ; les mots se comparent sans accents ni pluriels, le nom le plus précis gagne ;
- l'inventaire : les objets à compter par pièce, le volume exact, la marge, l'utilitaire et le nombre de trajets, le box,
  ce qui se vend, se donne, se jette, s'achète ; ce que l'utilisateur écrit est gardé ;
- les cartons : numérotés, la pièce d'arrivée au marqueur, jamais le contenu ; « où est le grille-pain ? » ;
- les devis : comparés à volume égal, un prix jamais estimé, un utilitaire comparé par sa contenance ;
- le jour J : un déroulé daté qui suit l'inventaire, le box et la situation.

Lancement : python tests/test_logistique.py   (sortie : « N vérifications OK, M échec(s) »)"""
import csv
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-logistique-test-"))
CODE = Path(__file__).resolve().parent.parent
SCRIPT = CODE / "skills" / "demenagement" / "scripts" / "demenagement.py"
OK, FAIL = [], []
os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
WORK = TMP / "travail"
WORK.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(CODE))

from brainkit.common import remove_tree  # noqa: E402


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-900:]}" if detail else ""))


def run(*args, today="01/03/2027"):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args), "--aujourdhui", today], capture_output=True,
                       cwd=str(WORK), timeout=120, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def data(*args):
    code, out = run(*args, "--json")
    try:
        return code, json.loads(out), out
    except ValueError:
        return code, None, out


def table_of(folder, name) -> list:
    with open(WORK / folder / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def rewrite(folder, name, rows, cols=None) -> None:
    cols = cols or list(rows[0])
    with open(WORK / folder / name, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        w.writeheader()
        w.writerows({c: r.get(c, "") for c in cols} for r in rows)


spec = importlib.util.spec_from_file_location("demenagement_script", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
logi = mod.more_commands("logistique")

# ================================================================== 1. la table des volumes, les mots, les calculs
check(logi.control(mod) == [], "table des volumes : rien à redire", logi.control(mod))
table, names = logi.catalogue(mod)
real_load = logi.demarches.load
broken = json.loads(json.dumps(table))
broken["objets"][0]["m3"] = 0
broken["objets"][1]["aussi"].append("lit simple")
broken["pieces"]["chambre"].append("piano à queue")
logi.demarches.load = lambda core, name: broken
errors = logi.control(mod)
logi.demarches.load = real_load
check(len(errors) == 3 and "sans volume" in errors[0] and "deux objets" in errors[1] and "piano" in errors[2],
      "contrôle : un volume nul, un nom pour deux objets et un objet inconnu dans une pièce sont refusés", errors)
check(logi.words("Grille-pains") == ["grille", "pain"] and logi.words("Vélos") == ["velo"]
      and logi.words("plaques de cuisson") == ["plaque", "cuisson"],
      "mots : sans accents, sans pluriel, sans petits mots")
found = {q: (logi.match(names, q) or {}).get("nom") for q in ("lit 2 places", "Lit", "frigo top", "carton de livres",
                                                                "Canapé 3 places", "aquarium")}
check(found == {"lit 2 places": "lit 2 places", "Lit": "lit 1 place", "frigo top": "petit réfrigérateur",
                "carton de livres": "carton livres", "Canapé 3 places": "canapé 3 places", "aquarium": None},
      "objets reconnus : le nom le plus précis gagne, un objet inconnu n'est pas deviné", found)
v = logi.vans(table, {"logement → nouveau": 5.0})
check(v["taille"] == 6 and v["trajets"] == {"logement → nouveau": 1}, "5 m³ + 20 % = 6 m³ : l'utilitaire de 6 m³, un "
      "trajet (pas de 9 m³ pour un arrondi)", v)
v = logi.vans(table, {"logement → nouveau": 25.0})
check(v["taille"] == 20 and v["trajets"]["logement → nouveau"] == 2 and v["par_taille"][12] == 3,
      "au-delà du plus grand utilitaire : plusieurs trajets, et le compte pour chaque taille", v)
check(logi.dec(0.75) == "0,75" and logi.dec(2.0) == "2" and logi.money(1234.5) == "1 234,50 €"
      and logi.num("1,5") == 1.5 and logi.num("deux") is None and logi.num("-1") is None,
      "nombres à la française, à l'écriture comme à la lecture")

# ================================================================== 2. l'inventaire
code, out = run("plan", "studio", "--date", "15/03/2027", "--cles-entree", "12/03/2027", "--depart", "foyer",
                "--transport", "utilitaire", "--pro")
check(code == 0, "plan d'un départ de foyer, pour la suite", out[-300:])
code, out = run("inventaire", "vide")
check(code == 3 and "--pieces" in out, "inventaire : sans pièces ni fichier, on demande les pièces", out)
code, d, out = data("inventaire", "studio", "--pieces", "Studio, Box")
check(code == 0 and d["lignes"] == 15 and d["a_compter"] == 15 and d["volume"] == 0,
      "inventaire neuf : les objets de chaque pièce, à compter, aucun volume encore", d)
rows = table_of("studio", "inventaire.csv")
check(rows[0]["piece"] == "Studio" and {r["lieu"] for r in rows if r["piece"] == "Box"} == {"box"},
      "les lignes du box disent qu'elles y sont déjà", rows[-1])
check("Pour le premier soir" in run("inventaire", "studio")[1],
      "départ d'un foyer vers un logement vide : ce qui manque le premier soir est rappelé")
counts = {("Studio", "lit 1 place"): ("1", "rester"), ("Studio", "matelas"): ("1", ""),
          ("Studio", "armoire 2 portes"): ("0", ""), ("Studio", "bureau"): ("1", ""), ("Studio", "chaise"): ("2", ""),
          ("Studio", "table"): ("1", "donné"), ("Studio", "petit réfrigérateur"): ("1", "Vendre"),
          ("Studio", "micro-ondes"): ("1", ""), ("Studio", "plaques de cuisson"): ("1", "jeter"),
          ("Studio", "étagère"): ("2", ""), ("Studio", "carton"): ("25", ""), ("Box", "étagère"): ("1", ""),
          ("Box", "vélo"): ("1", ""), ("Box", "caisse à outils"): ("1", "box"), ("Box", "carton"): ("12", "")}
for r in rows:
    r["nombre"], r["sort"] = counts[(r["piece"], r["objet"])]
rows += [{"piece": "Studio", "objet": "réfrigérateur", "sort": "acheter"},
         {"piece": "Studio", "objet": "aquarium", "nombre": "1"},
         {"piece": "Studio", "objet": "canapé 3 places", "nombre": "1", "volume_unite": "2,5", "note": "très lourd"},
         {"piece": "Studio", "objet": "chaise", "nombre": "1", "sort": "brûler"},
         {"piece": "Studio", "objet": "lampe", "nombre": "deux"}]
rewrite("studio", "inventaire.csv", rows, logi.INV_COLS)
code, d, out = data("inventaire", "studio")
# logement → nouveau : matelas 0,4 + bureau 0,8 + 2 chaises 0,3 + micro-ondes 0,1 + 2 étagères 0,8 + 25 cartons 1,5
# + canapé 2,5 (volume écrit par l'utilisateur) = 6,4 ; box → nouveau : étagère 0,4 + vélo 0,5 + 12 cartons 0,72 = 1,62
check(code == 0 and d["volume"] == 8.02 and d["avec_marge"] == 9.62 and d["cartons"] == 37
      and d["trajets"] == {"logement → nouveau": 6.4, "box → nouveau": 1.62},
      "volume : chaque objet gardé, du logement et du box ; ce qui reste au box, au foyer ou part ailleurs ne compte pas", d)
check(d["utilitaire"]["taille"] == 9 and d["utilitaire"]["trajets"] == {"logement → nouveau": 1, "box → nouveau": 1}
      and d["utilitaire"]["par_taille"]["3"] == 4,
      "utilitaire : 7,68 m³ marge comprise → 9 m³, un trajet par lieu ; 4 trajets avec un 3 m³", d["utilitaire"])
check(d["par_sort"]["vendre"] == ["petit réfrigérateur"] and d["par_sort"]["donner"] == ["table"]
      and d["par_sort"]["jeter"] == ["plaques de cuisson"] and d["par_sort"]["acheter"] == ["réfrigérateur"]
      and d["volume_inconnu"] == ["aquarium"] and sorted(d["sort_inconnu"]) == ["chaise", "lampe"],
      "sorts : « donné », « Vendre » compris ; un objet inconnu sans volume, un sort ou un nombre illisible sont dits", d)
out = run("inventaire", "studio")[1]
check("à faire livrer à partir du 12/03/2027" in out and "Pour le premier soir" not in out and "encombrants" in out
      and "ordres de grandeur" in out,
      "à l'écran : livraison au jour des clés, le premier soir n'est plus rappelé, la déchetterie, l'usage annoncé", out)
after = {(r["piece"], r["objet"]): r for r in table_of("studio", "inventaire.csv")}
check(after[("Studio", "matelas")]["volume_unite"] == "0,4" and after[("Studio", "canapé 3 places")]["volume_unite"]
      == "2,5" and after[("Studio", "canapé 3 places")]["note"] == "très lourd" and after[("Studio", "aquarium")][
      "volume_unite"] == "", "le volume connu s'écrit dans le fichier ; celui de l'utilisateur et sa note restent")
code, d, out = data("inventaire", "studio", "--pieces", "studio, Salle d'eau")
check(code == 0 and d["ajoutees"] == 4 and d["lignes"] == len(rows) + 4,
      "inventaire refait : une pièce déjà là ne se double pas, la nouvelle s'ajoute", d)

# ================================================================== 3. les cartons, et où est le grille-pain
code, out = run("carton", "studio", "--contenu", "rien")
check(code == 3 and "--piece" in out, "un carton sans pièce d'arrivée est refusé", out)
code, d, _ = data("carton", "studio", "--piece", "Cuisine", "--contenu", "bouilloire, grille-pains, verres", "--fragile")
code2, d2, _ = data("carton", "studio", "--piece", "Bureau", "--contenu", "colis clients", "--pro")
code3, d3, _ = data("carton", "studio", "--piece", "Chambre", "draps,", "trousse")
check((code, code2, code3) == (0, 0, 0) and [d["numero"], d2["numero"], d3["numero"]] == ["1", "2", "3"]
      and d["marqueur"] == "1 — CUISINE — FRAGILE" and d2["marqueur"] == "2 — BUREAU — PRO"
      and d3["contenu"] == "draps, trousse",
      "cartons numérotés à la suite ; au marqueur : numéro, pièce, fragile, pro", [d, d2, d3])
code, d, out = data("cartons", "studio")
check(code == 0 and d["cartons"] == 3 and d["par_piece"] == {"Cuisine": 1, "Bureau": 1, "Chambre": 1}
      and d["fragiles"] == 1 and d["pro"] == 1 and not d["premier_soir"],
      "liste des cartons : par pièce, fragiles, ceux de l'activité ; pas encore de carton du premier soir", d)
out = run("cartons", "studio")[1]
check("Pas de carton « premier soir »" in out and "bouilloire" not in out.split("À écrire au marqueur")[1]
      .split("Ajouter")[0], "à l'écran : le carton du premier soir rappelé ; le contenu ne s'écrit pas sur le carton", out)
rows = table_of("studio", "cartons.csv")
rows[2]["note"] = "Premier soir"
rows.append(dict(rows[0], contenu="assiettes"))
rewrite("studio", "cartons.csv", rows, logi.BOX_COLS)
code, d, out = data("cartons", "studio")
check(code == 1 and d["doublons"] == ["1"] and d["premier_soir"] and "en double" in run("cartons", "studio")[1],
      "deux cartons au même numéro : dit, et code 1 ; le carton du premier soir est reconnu dans la note", d)
code, out = run("ou", "studio", "GRILLE", "pain")
check(code == 0 and "Carton 1 (Cuisine)" in out and "grille-pains" in out, "ou : sans accents, majuscules ni pluriel",
      out)
code, out = run("ou", "studio", "velos")
check(code == 0 and "vélo — Box" in out and "au box" in out, "ou : un objet de l'inventaire, avec son lieu", out)
code, out = run("ou", "studio", "piano")
check(code == 1 and "Rien trouvé" in out, "ou : rien trouvé se dit, code 1", out)
run("plan", "pro-seul", "--date", "15/03/2027", "--pro")
run("carton", "pro-seul", "--piece", "Séjour", "--contenu", "livres")
check("colonne pro = oui" in run("cartons", "pro-seul")[1], "activité à domicile sans carton « pro » : c'est rappelé")

# ================================================================== 4. les devis
code, d, out = data("devis", "studio")
check(code == 0 and d["devis"] == [] and (WORK / "studio" / "devis.csv").is_file() and d["inventaire_m3"] == 9.62,
      "devis : le fichier se crée vide, rien n'est inventé", d)
rewrite("studio", "devis.csv", [
    {"prestataire": "Loueur A", "formule": "utilitaire", "volume_m3": "12", "prix": "95,00", "frais": "30"},
    {"prestataire": "Loueur B", "formule": "location utilitaire", "volume_m3": "6", "prix": "60"},
    {"prestataire": "Déménageur C", "formule": "économique", "volume_m3": "10", "prix": "640", "acompte": "30 %"},
    {"prestataire": "Déménageur D", "formule": "standard", "volume_m3": "14", "prix": "520"},
    {"prestataire": "Déménageur E", "formule": "confort"}], logi.QUOTE_COLS)
code, d, out = data("devis", "studio")
q = {x["prestataire"]: x for x in d["devis"]}
check(q["Loueur A"]["total"] == 125 and q["Loueur A"]["comparable"] and not q["Loueur A"]["remarques"]
      and "2 trajets" in q["Loueur B"]["remarques"][0] and q["Déménageur C"]["comparable"]
      and q["Déménageur C"]["par_m3"] == 64 and not q["Déménageur D"]["comparable"]
      and "pas à volume égal" in q["Déménageur D"]["remarques"][0] and q["Déménageur E"]["total"] is None
      and "prix à demander" in q["Déménageur E"]["remarques"],
      "devis : un utilitaire se compare par sa contenance, un déménageur à volume égal (±15 %), un prix manquant n'est "
      "jamais deviné", d)
check([x["prestataire"] for x in d["devis"]][-1] == "Déménageur E" and "Le moins cher à volume égal : Loueur B"
      in run("devis", "studio")[1], "devis triés par prix, le sans-prix à la fin ; le moins cher comparable nommé")

# ================================================================== 5. le jour J
code, d, out = data("jour-j", "studio", "--aides", "2")
steps = [x["quoi"] for x in d["etapes"]]
check(code == 0 and d["debut"] == "08:00" and d["personnes"] == 3 and d["utilitaire"] == 9 and d["trajets"] == 2
      and steps[0].startswith("Retirer l'utilitaire") and steps[-1].startswith("Rendre l'utilitaire")
      and "Aller au box" in steps and steps.count("Pause repas") == 1,
      "jour J : utilitaire retiré puis rendu, le logement puis le box, une pause repas", d)
check(not any("compteurs" in s for s in steps) and any("état des lieux de sortie" in s for s in steps)
      and (WORK / "studio" / "jour-j.txt").is_file(),
      "jour J d'un départ de foyer : état des lieux et clés, pas de relevé de compteurs ; déroulé écrit dans le dossier")
times = [(x["de"], x["a"]) for x in d["etapes"]]
check(all(a < b for a, b in times) and all(times[i][1] == times[i + 1][0] for i in range(len(times) - 1)),
      "jour J : des étapes qui se suivent sans trou ni chevauchement", times)
code, d, out = data("jour-j", "studio", "--debut", "7h30", "--aides", "2")
check(code == 0 and d["debut"] == "07:30", "jour J : --debut 7h30", d)
check(run("jour-j", "studio", "--aides", "beaucoup")[0] == 3 and run("jour-j", "studio", "--debut", "25:00")[0] == 3,
      "jour J : un nombre d'aides ou une heure illisibles sont refusés")
check(run("jour-j", "pro-seul")[0] == 3, "jour J sans inventaire : on demande l'inventaire d'abord")
run("plan", "studio", "--loin")
code, out = run("jour-j", "studio")
check(code == 3 and "--trajet" in out, "autre région : la durée du trajet est demandée, pas devinée", out)
run("plan", "studio", "--non-loin")
rows = table_of("studio", "inventaire.csv")
next(r for r in rows if r["objet"] == "canapé 3 places")["volume_unite"] = "30"
rewrite("studio", "inventaire.csv", rows, logi.INV_COLS)
code, d, out = data("jour-j", "studio")
steps = [x["quoi"] for x in d["etapes"]]
check(code == 0 and d["utilitaire"] == 20 and "Retour au logement quitté" in steps and "c'est tard" in run("jour-j",
      "studio")[1], "gros volume à une personne : plusieurs trajets, le retour au logement, et la journée trop longue est "
      "dite", steps)

# ================================================================== 6. contrôle d'ensemble
code, out = run("controle")
check(code == 0 and "0 erreur" in out, "controle : les tables de la logistique passent avec les autres", out)
check(not [p for p in WORK.rglob("*.tmp")], "aucun fichier temporaire laissé")

remove_tree(TMP)
print(f"{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
