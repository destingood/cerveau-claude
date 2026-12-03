"""Le déménagement, l'argent (Bloc G du plan, étape 26), lancé comme l'utilisateur le lance.

- le budget : les postes de la situation, prévu et réel, les écarts, l'activité à part, les montants illisibles dits ;
  ce que l'utilisateur écrit est gardé ;
- qui doit quoi : des parts qui font 100 %, des soldes au centime entre 2, 3 ou 4 personnes, « offert » hors calcul ;
- les aides : posées en questions, jamais proposées hors de leurs conditions ; une aide possible entre dans le plan
  avec sa date limite et sa source officielle.

Lancement : python tests/test_budget.py   (sortie : « N vérifications OK, M échec(s) »)"""
import csv
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-budget-test-"))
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


def data(*args, today="01/03/2027"):
    code, out = run(*args, "--json", today=today)
    try:
        return code, json.loads(out), out
    except ValueError:
        return code, None, out


def table_of(folder, name) -> list:
    with open(WORK / folder / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def rewrite(folder, name, rows, cols) -> None:
    with open(WORK / folder / name, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";")
        w.writeheader()
        w.writerows({c: r.get(c, "") for c in cols} for r in rows)


spec = importlib.util.spec_from_file_location("demenagement_script", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
money = mod.more_commands("budget")

# ================================================================== 1. parts et soldes, au centime
check(money.parse_parts(mod, "Camille 60, Sam 40") == {"Camille": 60.0, "Sam": 40.0}
      and money.parse_parts(mod, "A:33,33, B:33,33, C:33,34") == {"A": 33.33, "B": 33.33, "C": 33.34},
      "parts : « Prénom 60 » ou « Prénom:60 », virgule décimale comprise")
for bad in ("A 60, B 30", "A 50, a 50", "A 50, offert 50", "A cinquante"):
    try:
        money.parse_parts(mod, bad)
        check(False, f"parts refusées : {bad}")
    except mod.Usage:
        check(True, f"parts refusées : {bad}")
for total, parts in ((100, {"A": 33.33, "B": 33.33, "C": 33.34}), (1001, dict.fromkeys("ABCD", 25.0)),
                     (99999, {"A": 70.0, "B": 30.0}), (-3001, {"A": 50.0, "B": 50.0})):
    s = money.shares(total, parts)
    check(sum(s.values()) == total and max(s.values()) - min(s.values()) <= abs(total), f"répartition de {total} "
          f"centimes entre {len(parts)} : aucun centime perdu ni créé", s)
rows = [{"poste": "a", "reel": "90", "paye_par": "A"}, {"poste": "b", "reel": "30", "paye_par": "b"},
        {"poste": "c", "reel": "0", "paye_par": "C"}, {"poste": "d", "reel": "40", "paye_par": "D"}]
st = money.settle_up(rows, dict.fromkeys("ABCD", 25.0))
net = {n: st["paye"][n] - st["part"][n] for n in "ABCD"}
for m in st["virements"]:
    net[m["de"]] += m["centimes"]
    net[m["a"]] -= m["centimes"]
check(st["total"] == 16000 and all(v == 0 for v in net.values()) and len(st["virements"]) <= 3,
      "4 personnes : les virements remettent chacun à sa part, en 3 virements au plus ; « b » est bien B", st)

# ================================================================== 2. le budget d'une situation
check(run("budget", "rien")[0] == 3, "budget sans plan : on demande d'abord la situation")
run("plan", "dm", "--date", "15/03/2027", "--cles-entree", "12/03/2027", "--depart", "foyer", "--transport",
    "utilitaire", "--pro", "--personnes", "2")
code, d, out = data("budget", "dm")
ids = [r["id"] for r in table_of("dm", "budget.csv")]
check(code == 0 and {"utilitaire", "carburant", "equipement", "pro-transport", "depot-rendu", "double-loyer"} <= set(ids)
      and not {"demenageur", "garde-enfants", "garde-animal", "equipement-premier", "carte-grise"} & set(ids),
      "postes : ceux de la situation (foyer, utilitaire, activité), pas les autres", ids)
rows = {r["id"]: r for r in table_of("dm", "budget.csv")}
check(rows["pro-transport"]["pro"] == "oui" and rows["double-loyer"]["note"].startswith("3 jours")
      and all(not r["prevu"] and not r["reel"] for r in rows.values()),
      "aucun montant inventé ; l'activité marquée ; le chevauchement des deux logements compté en jours",
      rows["double-loyer"])
check("--parts" in run("budget", "dm")[1] and d["soldes"] is None, "à deux sans parts : le script demande les parts")
edit = {"utilitaire": ("95", "125,50", "Camille"), "carburant": ("30", "22", "Sam"), "materiel": ("40", "40", "offert"),
        "depot-nouveau": ("400", "400", "Camille"), "premier-loyer": ("350", "", ""),
        "pro-transport": ("50", "60", "Camille"), "depot-rendu": ("", "300", "Sam")}
table = table_of("dm", "budget.csv")
for r in table:
    if r["id"] in edit:
        r["prevu"], r["reel"], r["paye_par"] = edit[r["id"]]
table += [{"poste": "Location du box", "categorie": "logement", "prevu": "45", "reel": "45", "paye_par": "Sam",
           "note": "un mois"},
          {"poste": "Pizzas du jour J", "reel": "douze", "paye_par": "Sam"}]
rewrite("dm", "budget.csv", table, money.COLS)
code, d, out = data("budget", "dm", "--parts", "Camille 50, Sam 50")
check(code == 1 and d["perso"] == {"prevu": 96000, "reel": 33250, "reste": 35000} and d["pro"]["prevu"] == 5000
      and d["pro"]["reel"] == 6000 and d["rentrees"] == 30000,
      "totaux au centime : le prévu, le payé (dépôt rendu retiré), le reste à payer ; l'activité à part", d)
check([(e["poste"], e["ecart"]) for e in d["ecarts"]] == [("Location de l'utilitaire", 3050),
                                                         ("Activité : transport du stock et du matériel", 1000),
                                                         ("Carburant, kilomètres et péages", -800)],
      "écarts prévu-réel : le plus gros dépassement d'abord, les économies ensuite", d["ecarts"])
check(len(d["illisibles"]) == 1 and "douze" in d["illisibles"][0], "un montant illisible est dit, et le code est 1",
      d["illisibles"])
check(d["soldes"]["total"] == 29250 and d["soldes"]["virements"] == [{"de": "Sam", "a": "Camille", "centimes": 37925}],
      "moitié-moitié : Sam doit 379,25 € à Camille (offert, activité et ligne illisible hors du calcul ; le dépôt "
      "rendu reçu par Sam compte)", d["soldes"])
out = run("budget", "dm")[1]
check("Sam doit 379,25 € à Camille" in out and "Plus cher que prévu : Location de l'utilitaire +30,50 €" in out
      and "Activité, à part et jamais partagée" in out,
      "à l'écran : le virement, le dépassement, l'activité ; les parts sont gardées d'une fois sur l'autre", out)
code, d, out = data("budget", "dm", "--parts", "Camille 60, Sam 40")
check(d["soldes"]["virements"] == [{"de": "Sam", "a": "Camille", "centimes": 35000}], "parts 60/40 : 350,00 €",
      d["soldes"])
table = table_of("dm", "budget.csv")
check(any(r["poste"] == "Location du box" and r["note"] == "un mois" for r in table) and len(table) == len(ids) + 2,
      "budget refait : les lignes et les notes de l'utilisateur restent, rien ne se double")
table[0]["paye_par"] = ""
table.append({"poste": "Essence de Papa", "reel": "20", "paye_par": "Papa"})
rewrite("dm", "budget.csv", table, money.COLS)
code, d, out = data("budget", "dm")
check(d["sans_payeur"] == ["Location de l'utilitaire"] and d["hors_parts"] == ["Essence de Papa"]
      and "« offert »" in run("budget", "dm")[1],
      "une ligne sans payeur, un payeur hors des parts : dits, et sortis du calcul", d)
run("plan", "dm", "--non-pro")
run("budget", "dm")
table ={r.get("id") or r["poste"]: r for r in table_of("dm", "budget.csv")}
check("pro-transport" in table and "pro-adresse" not in table,
      "situation changée (plus d'activité) : le poste vide s'en va, celui qui porte un montant reste", sorted(table))
run("plan", "dm", "--pro")
rewrite("dm", "aides.csv", [{"id": "x", "aide": "Aide", "montant": "150,00"}], ["id", "aide", "montant"])
code, d, out = data("budget", "dm")
check(d["aides_recues"] == 15000 and "aides reçues : 150,00 €" in run("budget", "dm")[1],
      "les aides reçues (aides.csv) apparaissent dans le budget", d["aides_recues"])

# ================================================================== 3. les aides : des questions, jamais une promesse
import copy  # noqa: E402
import itertools  # noqa: E402
from datetime import date  # noqa: E402

table = mod.load_table()
aids = {t["id"]: t for t in table["taches"] if t.get("categorie") == "aides"}
check({"caf", "prime-demenagement", "fsl", "loca-pass", "visale", "cheque-energie"} <= set(aids)
      and all(t.get("source") and t.get("organisme") for t in aids.values()),
      "la table porte les aides, chacune avec sa fiche officielle et son organisme", sorted(aids))
bad = copy.deepcopy(table)
bad["taches"].append(dict(aids["visale"], id="aide-x", un_de=[["moins_30", "etudiant"]]))
bad["taches"].append({k: v for k, v in aids["fsl"].items() if k not in ("source", "lu")} | {"id": "aide-y",
                                                                                         "usage": True})
errors, _ = mod.control(bad, date(2026, 12, 3))
check(len(errors) == 2 and "condition inconnue (etudiant)" in errors[0] and "fiche officielle" in errors[1],
      "contrôle : une condition mal écrite (la ligne ne sortirait jamais) et une aide sans fiche sont refusées", errors)

day0 = {"date": date(2027, 3, 14), "cles_entree": date(2027, 3, 11), "cles_sortie": date(2027, 3, 14)}
seen, wrong = 0, []
for dep, arr, social, kids, *elig in itertools.product(
        ("locataire", "foyer"), ("locataire", "proprietaire"), (False, True), (0, 3),
        *[(None, True, False)] * len(mod.ELIGIBILITY)):
    sit = dict(day0, depart=dep, arrivee=arr, social=social, enfants=kids, personnes=1, transport="utilitaire",
               **{f: v for f, v in zip(mod.ELIGIBILITY, elig) if v is not None})
    possible, ask, out = money.sort_aids(mod, sit, table)
    planned = {r["id"] for r in mod.build(sit, date(2027, 1, 1), table) if r["categorie"] == "aides"}
    seen += 1
    if {t["id"] for t, _ in possible} != planned:
        wrong.append(("plan", sit, planned))
    if sorted(t["id"] for t in [t for t, _ in possible + ask] + out) != sorted(aids):
        wrong.append(("compte", sit))
    for t, qs in ask:
        if not qs or any(q not in mod.ELIGIBILITY or sit.get(q) is not None for q in qs):
            wrong.append(("question", t["id"], qs, sit))
    ids = {t["id"] for t, _ in possible + ask}
    if "visale" in ids and (arr != "locataire" or (social and sit.get("alternant") is False)):
        wrong.append(("visale", sit))
    if "loca-pass" in ids and sit.get("salarie") is False and sit.get("moins_30") is False:
        wrong.append(("loca-pass", sit))
    if ids & {"fsl", "cheque-energie"} and sit.get("difficultes") is False and sit.get("cheque_energie") is False:
        wrong.append(("fsl", sit))
check(seen == 2 * 2 * 2 * 2 * 3 ** len(mod.ELIGIBILITY) and not wrong,
      f"{seen} situations : une aide possible est dans le plan et rien d'autre ; une condition dite fausse l'écarte ; "
      "une question ne porte que sur ce qui n'a pas été dit", wrong[:3])

run("plan", "ai", "--date", "14/03/2027", "--cles-entree", "11/03/2027", "--depart", "foyer", "--social",
    "--zone-tendue", "--personnes", 2, "--moins-30", "--non-salarie", "--non-alternant")
code, d, out = data("aides", "ai")
check(code == 0 and d["possibles"] == ["caf"] and d["a_verifier"] == {
    "fsl": ["difficultes"], "loca-pass": ["sans_emploi_stable"], "cheque-energie": ["cheque_energie"]}
      and {"visale", "prime-demenagement"} <= set(d["ecartees"]),
      "moins de 30 ans, ni salarié ni alternant, logement social : l'aide au logement ; FSL, Loca-Pass et chèque "
      "énergie en questions ; ni Visale (pas en logement social ici) ni prime (pas 3 enfants)", d)
out = run("aides", "ai")[1]
check("--sans-emploi-stable ou --non-sans-emploi-stable" in out and "jamais acquise" in out
      and "Visale" not in out, "à l'écran : la question et l'option qui y répond ; l'aide écartée ne s'affiche pas", out)
plan_ids = {r["id"] for r in table_of("ai", "plan.csv")}
check("loca-pass" not in plan_ids and "caf" in plan_ids, "une aide à vérifier n'entre pas dans le plan", plan_ids)
run("plan", "ai", "--sans-emploi-stable", "--difficultes")
code, d, out = data("aides", "ai")
rows = {r["id"]: r for r in table_of("ai", "aides.csv")}
plan = {r["id"]: r for r in table_of("ai", "plan.csv")}
check(set(d["possibles"]) == {"caf", "fsl", "loca-pass"} and rows["loca-pass"]["limite"] == "11/05/2027"
      and plan["loca-pass"]["limite"] == "11/05/2027" and plan["loca-pass"]["source"].endswith("/F18490")
      and rows["loca-pass"]["source"].endswith("/F18490") and rows["fsl"]["limite"] == "",
      "réponses données : Loca-Pass entre dans le plan, au plus tard 2 mois après les clés, avec sa fiche ; "
      "le FSL sans date limite inventée", (d, rows.get("loca-pass")))
table = table_of("ai", "aides.csv")
for r in table:
    if r["id"] == "fsl":
        r["demande_le"], r["montant"], r["note"] = "05/03/2027", "300,00", "subvention"
rewrite("ai", "aides.csv", table, money.AID_COLS)
run("plan", "ai", "--non-difficultes")
run("aides", "ai")
rows = {r["id"]: r for r in table_of("ai", "aides.csv")}
check(rows["fsl"]["statut"] == "écartée" and rows["fsl"]["montant"] == "300,00" and rows["fsl"]["note"] == "subvention",
      "une aide déjà reçue reste dans aides.csv, même écartée ensuite ; rien de ce qu'a écrit l'utilisateur ne se perd",
      rows.get("fsl"))

remove_tree(TMP)
print(f"{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
