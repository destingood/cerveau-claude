"""Le déménagement, suite (Bloc G du plan, étape 24) : démarches et contrats, lancés comme l'utilisateur les lance.

- les tables : chaque ligne des démarches et des organismes a sa source officielle lue et datée, ou se dit « usage » ;
- quitter un logement-foyer (foyer de jeunes travailleurs) : préavis de 8 jours, pas celui d'un bail ;
- organismes.csv : une ligne par organisme et par adulte, ce que l'utilisateur écrit est gardé d'une fois sur l'autre,
  « fait » se note, « demarches » lit sans rien réécrire, un retard se dit ;
- les lettres : dates calculées, tout le reste entre crochets, aucune donnée d'exemple, rien n'est écrasé ;
- l'état des lieux : un fichier par logement, l'entrée et la sortie côte à côte, les écarts trouvés par le script.

Lancement : python tests/test_demarches.py   (sortie : « N vérifications OK, M échec(s) »)"""
import copy
import csv
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-demarches-test-"))
CODE = Path(__file__).resolve().parent.parent
SKILL = CODE / "skills" / "demenagement"
SCRIPT = SKILL / "scripts" / "demenagement.py"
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


def run(*args, today="04/03/2027"):
    """Le script lancé dans le dossier de travail, à une date fixée → (code, sortie standard + erreurs)."""
    extra = ["--aujourdhui", today] if today else []
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args), *extra], capture_output=True, cwd=str(WORK),
                       timeout=120, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def data(*args, today="04/03/2027"):
    code, out = run(*args, "--json", today=today)
    try:
        return code, json.loads(out), out
    except ValueError:
        return code, None, out


def table_of(folder, name) -> list:
    with open(WORK / folder / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def rewrite(folder, name, rows) -> None:
    """Ce que fait l'utilisateur dans son tableur : il change des cases, ajoute des lignes, enregistre."""
    cols = list(rows[0])
    with open(WORK / folder / name, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        w.writeheader()
        w.writerows({c: r.get(c, "") for c in cols} for r in rows)


spec = importlib.util.spec_from_file_location("demenagement_script", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
more = mod.more_commands()

# ================================================================== 1. les tables : une source, ou un usage dit
plan_table = mod.load_table()
org_table = more.org_table(mod)
for name, table in (("démarches", plan_table), ("organismes", org_table)):
    errors, stale = mod.control(table, date(2026, 12, 3))
    check(not errors and not stale, f"table des {name} : aucune erreur, aucune source à relire", (errors, stale))
    bare = [t["id"] for t in table["taches"] if not (t.get("source") and mod.read_date(t.get("lu"))) and not t.get("usage")]
    check(not bare, f"table des {name} : chaque ligne a sa source officielle lue et datée, ou se dit « usage »", bare)
    both = [t["id"] for t in table["taches"] if t.get("usage") and t.get("source")]
    check(not both, f"table des {name} : une ligne sourcée n'est pas un usage", both)
    check(all(url.startswith("https://") and ".gouv.fr/" in url for url in table["sources"].values()),
          f"table des {name} : les sources sont des sites officiels (.gouv.fr)", table["sources"])
    check({t["source"] for t in table["taches"] if t.get("source")} == set(table["sources"]),
          f"table des {name} : chaque source citée a son adresse, aucune adresse sans ligne")
sourced = [t["id"] for t in plan_table["taches"] if t.get("source")]
check(len(sourced) >= 20, f"table des démarches : {len(sourced)} lignes sourcées (9 avant l'étape 24)", sourced)
broken = copy.deepcopy(plan_table)
row = next(t for t in broken["taches"] if t.get("usage"))
del row["usage"]
e2, _ = mod.control(broken, date(2026, 12, 3))
check(len(e2) == 1 and row["id"] in e2[0] and "usage" in e2[0],
      "contrôle : une ligne sans source ni « usage » est refusée", e2)
check(len(org_table["taches"]) >= 30 and all(t.get("organisme") and t.get("comment") for t in org_table["taches"]),
      f"table des organismes : {len(org_table['taches'])} organismes, chacun avec son canal")
errors, stale = more.control_all(mod, date(2026, 12, 3))
check(not errors and not stale, "contrôle des organismes, des lettres et de l'état des lieux : aucune erreur", errors)
code, out = run("controle")
check(code == 0 and "0 erreur" in out, "controle : les tables livrées passent", out)

# ================================================================== 2. quitter un logement-foyer
FOYER = ["plan", "fjt", "--date", "15/03/2027", "--cles-entree", "12/03/2027", "--depart", "foyer", "--social",
         "--vehicule", "--pro", "--personnes", 2, "--transport", "utilitaire"]
code, d, out = data(*FOYER)
r = {t["id"]: t for t in (d or {}).get("taches", [])}
check(code == 0 and "conge-foyer" in r and r["conge-foyer"]["limite"] == "07/03/2027"
      and r["conge-foyer"]["etat"] == "tout de suite" and d["en_retard"] == 0,
      "foyer : préavis de 8 jours avant la remise des clés, pas encore en retard à 11 jours du départ",
      r.get("conge-foyer"))
check(not {"conge-1-mois", "conge-3-mois", "conge-meuble", "depot-garantie", "energie-ancien", "compteurs-sortie",
           "devis-demenageurs"} & set(r),
      "foyer : ni le congé d'un bail, ni son dépôt de garantie, ni compteurs à fermer", sorted(r))
check({"edl-sortie", "edl-sortie-rdv", "cles-ancien", "reparations", "depot-garantie-foyer", "assurance-habitation",
       "edl-entree", "bail", "caf", "utilitaire"} <= set(r)
      and r["depot-garantie-foyer"]["conseille"] == "30/03/2027",
      "foyer : état des lieux, clés, et dépôt de garantie à vérifier 15 jours après la remise des clés", sorted(r))
check("résident d'un foyer → locataire" in d["situation"], "foyer : la situation le dit", d["situation"])
code, d2, out = data("plan", "fjt-tard", "--date", "15/03/2027", "--depart", "foyer", today="10/03/2027")
r2 = {t["id"]: t for t in d2["taches"]}
check(r2["conge-foyer"]["etat"] == "en retard" and "frais d'hébergement" in run("plan", "fjt-tard", today="10/03/2027")[1],
      "foyer : à 5 jours du départ, le préavis pas encore donné est en retard, et ce que ça coûte est dit", r2["conge-foyer"])

# ================================================================== 3. organismes.csv
code, out = run("organismes", "vide")
check(code == 3 and "commence par" in out and not (WORK / "vide").exists(),
      "organismes sans plan : refusé en une ligne, rien n'est écrit", out)
code, d, out = data("organismes", "fjt")
o = {x["id"]: x for x in (d or {}).get("organismes", [])}
check(code == 0 and {"foyer-gestionnaire", "assurance-habitation-ancien", "assurance-habitation-nouveau", "internet", "la-poste", "caf", "carte-grise",
                     "assurance-auto", "pro-formalites", "pro-plateformes", "banque-1", "banque-2", "impots-1",
                     "impots-2"} <= set(o),
      "organismes : ceux de la situation (foyer, logement, véhicule, activité), une ligne par adulte", sorted(o))
check(not {"bailleur-ancien", "energie-ancien", "ecole", "animal-fichier", "medecin",
           "banque"} & set(o),
      "organismes : rien hors sujet (ni bailleur d'un bail, ni école, ni animal)", sorted(o))
check(o["banque-1"]["qui"] == "adulte 1" and o["banque-2"]["qui"] == "adulte 2" and o["pro-formalites"]["qui"] == "l'activité"
      and o["caf"]["qui"] == "le foyer",
      "organismes : qui s'en charge (chaque adulte, le foyer, l'activité)")
check(o["foyer-gestionnaire"]["limite"] == "07/03/2027" and o["foyer-gestionnaire"]["etat"] == "tout de suite"
      and o["carte-grise"]["limite"] == "15/04/2027" and o["assurance-habitation-nouveau"]["limite"] == "12/03/2027"
      and d["en_retard"] == 0 and d["maintenant"] >= 3,
      "organismes : mêmes dates que le plan (préavis du foyer, assurance aux clés, carte grise à 1 mois)", d["maintenant"])
raw = (WORK / "fjt" / "organismes.csv").read_bytes()
check(raw.startswith(b"\xef\xbb\xbf") and raw.decode("utf-8-sig").splitlines()[0] == ";".join(more.ORG_COLS),
      "organismes.csv s'ouvre dans Excel (BOM, point-virgule)")
code, out = run("organismes", "fjt")
check("Gestionnaire du foyer quitté" in out and "À faire maintenant" in out and "(adulte 2)" in out
      and "En une seule démarche en ligne" in out, "organismes à l'écran : maintenant, à venir, et ce qui se fait en une fois",
      out[:500])
# l'utilisateur écrit dans son fichier : un vrai nom, un prénom, une note, une ligne à lui
rows = table_of("fjt", "organismes.csv")
for x in rows:
    if x["id"] == "banque-1":
        x.update(organisme="Banque du Test", qui="Camille", note="conseillère prévenue par téléphone")
rows.append({"id": "", "organisme": "Salle de sport", "quoi": "Résilier l'abonnement", "quand": "20/03/2027"})
rows.append({"id": "", "organisme": "Club de lecture", "quoi": "Donner la nouvelle adresse"})
rewrite("fjt", "organismes.csv", rows)
code, out = run("fait", "fjt", "banque-1", "foyer-gestionnaire", "conge-foyer", "--le", "05/03/2027")
check(code == 0 and out.count("✓ fait le 05/03/2027") == 3 and "Banque du Test" in out,
      "fait : une tâche du plan et deux lignes d'organismes, d'un seul geste", out)
code, d, out = data("organismes", "fjt")
o = {x["id"]: x for x in d["organismes"]}
check(o["banque-1"]["organisme"] == "Banque du Test" and o["banque-1"]["qui"] == "Camille"
      and o["banque-1"]["note"] == "conseillère prévenue par téléphone" and o["banque-1"]["fait"] == "05/03/2027"
      and o["banque-1"]["etat"] == "fait" and o["banque-2"]["organisme"] == "Banque",
      "organismes refait : le nom, le prénom, la note et « fait » écrits par l'utilisateur sont gardés", o["banque-1"])
mine = [x for x in d["organismes"] if x["id"].startswith("perso-")]
check(sorted(x["organisme"] for x in mine) == ["Club de lecture", "Salle de sport"]
      and {x["etat"] for x in mine} == {"à venir", "sans date"} and d["faits"] == 2,
      "organismes refait : les lignes ajoutées à la main restent, avec un identifiant ; sans date, c'est dit", mine)
code, out = run("fait", "fjt", "perso-1", "piscine")
check(code == 3 and "tâche inconnue : piscine" in out and table_of("fjt", "organismes.csv")[-1]["fait"] == "",
      "fait : un identifiant inconnu refuse tout, rien n'est noté à moitié", out)
code, out = run("fait", "fjt", "assurance-habitation-nouveau", "--le", "11/03/2027")
check(code == 0 and "fait le 11/03/2027" in out, "fait : une ligne d'organismes seule, sans toucher au plan", out)
before = (WORK / "fjt" / "organismes.csv").read_bytes()
code, d, out = data("demarches", "fjt", today="20/04/2027")
late = [x["id"] for x in d["organismes"] if x["etat"] == "en retard"]
check(code == 0 and late == ["carte-grise"] and (WORK / "fjt" / "organismes.csv").read_bytes() == before,
      "demarches : un mois après, la carte grise pas faite est en retard ; le fichier n'est pas réécrit", late)
check("Date limite passée (1)" in run("demarches", "fjt", today="20/04/2027")[1], "demarches à l'écran : le retard en tête")
code, out = run("fait", "fjt", "carte-grise")
check(code == 0 and out.count("✓ fait") == 2 and table_of("fjt", "plan.csv")
      and [x["fait"] for x in table_of("fjt", "plan.csv") if x["id"] == "carte-grise"][0],
      "fait : un identifiant présent dans le plan et dans organismes.csv est noté aux deux", out)
run("plan", "fjt", "--non-vehicule")
code, d, out = data("organismes", "fjt")
o = {x["id"]: x for x in d["organismes"]}
check("assurance-auto" not in o and o.get("carte-grise", {}).get("fait") and len([x for x in o if x.startswith("perso-")]) == 2,
      "situation changée (plus de véhicule) : la ligne pas faite s'en va, la ligne faite reste, les lignes à soi aussi", sorted(o))
code, out = run("demarches", "vide")
check(code == 3 and "pas de" in out, "demarches sans liste : refusé en une ligne", out)

# ================================================================== 4. les lettres
MODELS = sorted(p.stem for p in (SKILL / "assets" / "lettres").glob("*.txt"))
check(MODELS == sorted(more.MODELS) and len(MODELS) == 4, "4 modèles de lettres, ceux que le script connaît", MODELS)
SAMPLE = re.compile(r"\d{5}|\d{2}[ .]\d{2}[ .]\d{2}|@|\b(?:rue|avenue|boulevard|impasse)\s+\w|\b(?:M\.|Mme|Monsieur|Madame)\s+[A-Z]"
                    r"|Dupont|Martin|Durand|Paris|Lyon|\d{1,2}/\d{1,2}/\d{4}|\beuros?\b|€")
for name in MODELS:
    text = (SKILL / "assets" / "lettres" / f"{name}.txt").read_text(encoding="utf-8")
    plain = more.BLANK.sub("", more.FIELD.sub("", text))
    check(not SAMPLE.search(plain) and "[" not in plain and "{" not in plain,
          f"lettre {name} : aucune donnée d'exemple laissée (ni nom, ni adresse, ni date, ni montant)",
          SAMPLE.findall(plain) or plain[:200])
    check(len(more.BLANK.findall(text)) >= 4 and "signature" in text and "Rien" not in text,
          f"lettre {name} : ce qui est à l'utilisateur est entre crochets « À COMPLÉTER »")
code, d, out = data("lettre", "fjt")
check(code == 0 and d["modeles"] == ["conge-foyer", "resiliation-contrat", "changement-adresse"],
      "lettre sans modèle : celles de la situation (le congé d'un bail n'est pas proposé à un résident de foyer)", out)
code, out = run("lettre", "fjt", "conge-bail")
check(code == 3 and "ne correspond pas" in out and not (WORK / "fjt" / "lettres").exists(),
      "lettre : un modèle qui ne va pas avec la situation est refusé, rien n'est écrit", out)
code, d, out = data("lettre", "fjt", "conge-foyer")
letter = (WORK / "fjt" / "lettres" / "conge-foyer.txt").read_text(encoding="utf-8")
check(code == 0 and d["preavis"] == "8 jours" and d["recue_avant"] == "07/03/2027" and not d["en_retard"]
      and "le 04/03/2027" in letter and "les clés le 15/03/2027" in letter and "R. 633-3" in letter
      and "{{" not in letter and len(d["a_completer"]) >= 5 and all(b in letter for b in d["a_completer"]),
      "lettre du foyer : dates calculées, article cité, tout le reste entre crochets et listé", (d, letter[:300]))
(WORK / "fjt" / "lettres" / "conge-foyer.txt").write_text("ma lettre relue", encoding="utf-8")
code, out = run("lettre", "fjt", "conge-foyer")
check(code == 3 and "existe déjà" in out
      and (WORK / "fjt" / "lettres" / "conge-foyer.txt").read_text(encoding="utf-8") == "ma lettre relue",
      "lettre : une lettre déjà là n'est jamais écrasée sans --refaire", out)
code, d, out = data("lettre", "fjt", "conge-foyer", "--refaire", today="10/03/2027")
check(code == 0 and d["en_retard"] and "18/03/2027" in run("lettre", "fjt", "conge-foyer", "--refaire", today="10/03/2027")[1],
      "lettre trop tardive : dit quand le préavis finira vraiment (reçue le 10/03 → le 18/03)", out)
code, d, out = data("lettre", "fjt", "resiliation-contrat", "--pour", "Assureur du Test")
letter = (WORK / "fjt" / "lettres" / "resiliation-contrat-assureur-du-test.txt").read_text(encoding="utf-8")
check(code == 0 and "Assureur du Test" in letter and "à la date du 15/03/2027" in letter,
      "lettre de résiliation : une par organisme (--pour), à la date de remise des clés", out)
code, out = run("lettre", "fjt", "changement-adresse", "--pour", 'Un "nom" piégé')
check(code == 3 and "--pour" in out, "lettre : un nom d'organisme avec un guillemet est refusé", out)
code, out = run("lettre", "fjt", "divorce")
check(code == 3 and "modèle inconnu" in out, "lettre : modèle inconnu refusé", out)
# le congé d'un bail : le préavis et son motif viennent de la situation
for folder, opts, length, latest, words in (
        ("bail-social", ["--social"], "1 mois", "15/02/2027", "logement social m'a été attribué"),
        ("bail-tendu", ["--zone-tendue"], "1 mois", "15/02/2027", "zone tendue"),
        ("bail-meuble", ["--meuble"], "1 mois", "15/02/2027", "loué meublé"),
        ("bail-vide", [], "3 mois", "15/12/2026", "trois mois")):
    run("plan", folder, "--date", "15/03/2027", *opts, today="01/12/2026")
    code, d, out = data("lettre", folder, "conge-bail", today="01/12/2026")
    letter = (WORK / folder / "lettres" / "conge-bail.txt").read_text(encoding="utf-8")
    check(code == 0 and d["preavis"] == length and d["recue_avant"] == latest and words in letter
          and f"préavis de {length}" in letter and "{{" not in letter,
          f"congé d'un bail ({folder}) : préavis de {length}, à recevoir le {latest} au plus tard, motif écrit", (d, out))

# ================================================================== 5. l'état des lieux
code, out = run("etat-des-lieux", "fjt")
check(code == 3 and "--pieces" in out, "état des lieux sans pièces : refusé en une ligne", out)
code, d, out = data("etat-des-lieux", "fjt", "--pieces", "Séjour, Cuisine, Salle d'eau, WC")
edl = table_of("fjt", "etat-des-lieux-nouveau.csv")
pairs = {(x["piece"], x["element"]) for x in edl}
check(code == 0 and d["lignes"] == len(edl) == d["ajoutees"] and ("Séjour", "Murs") in pairs
      and ("Cuisine", "Évier et robinetterie") in pairs and ("Salle d'eau", "Douche") in pairs
      and ("WC", "Chasse d'eau") in pairs and ("Séjour", "Évier et robinetterie") not in pairs
      and ("Logement", "Compteur d'électricité (index)") in pairs
      and ("Logement", "Clés, badges et télécommandes remis (nombre)") in pairs,
      "état des lieux : chaque pièce avec ses éléments, puis les compteurs et les clés", sorted(pairs)[:5])
check(list(edl[0]) == more.EDL_COLS and all(not x["entree_etat"] and not x["sortie_etat"] for x in edl),
      "état des lieux : entrée et sortie côte à côte, cases vides à remplir")
for x in edl:
    if x["piece"] == "Séjour":
        x["entree_etat"], x["sortie_etat"] = "bon", "bon"
    if (x["piece"], x["element"]) == ("Séjour", "Murs"):
        x.update(sortie_etat="mauvais", sortie_note="trou près de la fenêtre")
    if (x["piece"], x["element"]) == ("Cuisine", "Plan de travail"):
        x.update(sortie_etat="usage")
    if (x["piece"], x["element"]) == ("Cuisine", "Murs"):
        x.update(entree_etat="usage", sortie_etat="bon")
    if (x["piece"], x["element"]) == ("WC", "Sol"):
        x.update(entree_etat="correct")
rewrite("fjt", "etat-des-lieux-nouveau.csv", edl)
code, d, out = data("etat-des-lieux", "fjt", "--pieces", "Séjour, Chambre")
again = table_of("fjt", "etat-des-lieux-nouveau.csv")
check(code == 0 and d["ajoutees"] == 9 and len(again) == len(edl) + 9
      and [x for x in again if (x["piece"], x["element"]) == ("Séjour", "Murs")][0]["sortie_note"] == "trou près de la fenêtre",
      "état des lieux refait : seule la pièce nouvelle s'ajoute, ce qui est rempli reste", d)
code, d, out = data("etat-des-lieux", "fjt", "--ecarts")
check(code == 0 and [(x["piece"], x["element"]) for x in d["ecarts"]] == [("Séjour", "Murs")]
      and [(x["piece"], x["element"]) for x in d["non_notes_a_l_entree"]] == [("Cuisine", "Plan de travail")]
      and len(d["etats_inconnus"]) == 1 and "correct" in d["etats_inconnus"][0],
      "écarts : ce qui s'est abîmé, ce qui n'était pas noté à l'entrée, un état mal écrit ; un mieux n'est pas un écart", d)
out = run("etat-des-lieux", "fjt", "--ecarts")[1]
check("Séjour — Murs : bon → mauvais (trou près de la fenêtre)" in out and "usure normale" in out,
      "écarts à l'écran : la ligne, les deux états, la note ; et le rappel sur l'usure normale", out)
code, d, out = data("etat-des-lieux", "fjt", "--logement", "ancien", "--pieces", "Chambre")
check(code == 0 and (WORK / "fjt" / "etat-des-lieux-ancien.csv").is_file() and d["lignes"] == 9 + 9
      and len(table_of("fjt", "etat-des-lieux-nouveau.csv")) == len(again),
      "état des lieux : un fichier par logement, l'ancien ne touche pas au nouveau", d)
code, out = run("etat-des-lieux", "fjt", "--logement", "voisin")
check(code == 3 and "ancien ou nouveau" in out, "état des lieux : --logement inconnu refusé", out)
check(not [p for p in (WORK / "fjt").rglob("*.tmp")], "aucun fichier temporaire laissé dans le dossier")

remove_tree(TMP)
print(f"{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
