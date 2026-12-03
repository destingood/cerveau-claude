"""Le déménagement (Bloc G du plan, étape 23) : le rétroplanning de skills/demenagement, lancé comme l'utilisateur
le lance, puis ses à-faire posés dans un vrai cerveau de test.

- la table des démarches : identifiants, repères, un délai légal a toujours une source officielle lue et datée ;
- 8 situations types écrites à la main : les tâches attendues y sont, les tâches hors sujet n'y sont pas ;
- les dates : mois entiers (fin de mois comprise), date conseillée jamais après la date limite, formats de date ;
- à moins d'un mois du départ : date limite passée dite en retard, le reste « tout de suite », la limite la plus
  proche d'abord, échéance jamais avant aujourd'hui ni après la limite ;
- relance : une tâche faite reste faite, un à-faire posé n'est jamais reposé (déplacé, terminé ou retiré seulement) ;
- dans le cerveau : à-faire datés, privés (domaine perso, jamais dans le cerveau commun), `brain todo -p`, et au
  démarrage « … +N échéances » au-delà de 6, sans une ligne de plus sinon.

Lancement : python tests/test_demenagement.py   (sortie : « N vérifications OK, M échec(s) »)"""
import copy
import csv
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-demenagement-test-"))
CODE = Path(__file__).resolve().parent.parent
SCRIPT = CODE / "skills" / "demenagement" / "scripts" / "demenagement.py"
OK, FAIL = [], []
for k in ("BRAIN_WIKI", "CLAUDE_CODE_REMOTE", "CERVEAU_CLOUD", "BRAIN_IMPL", "BRAIN_PLUS", "BRAIN_BG", "BRAIN_TASK",
          "CLAUDE_CODE_SESSION_ID"):
    os.environ.pop(k, None)
os.environ.update(BRAIN_HOME=str(TMP / "brain"), CLAUDE_CONFIG_DIR=str(TMP / "claude"), HOME=str(TMP / "home"),
                  USERPROFILE=str(TMP / "home"), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
                  PYTHONIOENCODING="utf-8")
for d in ("brain", "claude", "home", "travail"):
    (TMP / d).mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(CODE))
WORK = TMP / "travail"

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


def brain(*args):
    r = subprocess.run([sys.executable, str(CODE / "brain.py"), *map(str, args)], capture_output=True, cwd=str(WORK),
                       timeout=120, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def rows_of(folder) -> dict:
    with open(WORK / folder / "plan.csv", encoding="utf-8-sig", newline="") as fh:
        return {r["id"]: r for r in csv.DictReader(fh, delimiter=";")}


def day(text) -> date:
    d, m, y = (int(x) for x in text.split("/"))
    return date(y, m, d)


spec = importlib.util.spec_from_file_location("demenagement_script", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

# ================================================================== 1. la table des démarches
table = mod.load_table()
tasks = {t["id"]: t for t in table["taches"]}
errors, stale = mod.control(table, date(2026, 12, 3))
check(not errors and not stale and len(tasks) == len(table["taches"]) >= 50,
      f"table : {len(tasks)} tâches, identifiants uniques, aucune erreur, aucune source à relire", (errors, stale))
legal = [t for t in table["taches"] if t.get("limite")]
check(len(legal) >= 5 and all(t.get("source") in table["sources"] and mod.read_date(t.get("lu")) for t in legal),
      f"table : chaque délai légal ({len(legal)}) a une source officielle et sa date de lecture",
      [t["id"] for t in legal if not t.get("lu")])
check(all(".gouv.fr/" in url and url.startswith("https://") for url in table["sources"].values()),
      "table : les sources sont des fiches de sites officiels (.gouv.fr)", table["sources"])
check({t["source"] for t in table["taches"] if t.get("source")} == set(table["sources"]),
      "table : chaque source citée a son adresse, aucune adresse sans tâche")
broken = copy.deepcopy(table)
broken["taches"][0]["limite"] = {"jours": 3}
broken["taches"][1]["titre"] = 'Un titre avec un "guillemet droit"'
broken["taches"].append(dict(broken["taches"][2]))
e2, _ = mod.control(broken, date(2026, 12, 3))
check(len(e2) == 3 and "délai légal" in e2[0] and "caractère interdit" in e2[1] and "en double" in e2[2],
      "contrôle : un délai sans source, un titre qui casserait une commande et un identifiant en double sont refusés", e2)
_, old = mod.control(table, date(2028, 1, 15))
check("conge-1-mois" in old and "tri" not in old,
      "contrôle : une source lue il y a plus de 12 mois est à relire (une tâche sans source ne l'est pas)", old)
code, out = run("controle")
check(code == 0 and "0 erreur" in out, "controle : la table livrée passe", out)

# ================================================================== 2. huit situations types
SITUATIONS = {
    "locataire, vide en zone tendue, logement social, véhicule, activité à domicile, à deux (même ville)": (
        ["--zone-tendue", "--social", "--vehicule", "--pro", "--personnes", 2],
        "conge-1-mois edl-sortie depot-garantie energie-ancien assurance-habitation bail edl-entree internet "
        "carte-grise assurance-auto pro-formalite pro-bail pro-adresses repartition changement-coordonnees caf "
        "devis-demenageurs utilitaire reexpedition",
        "conge-3-mois conge-meuble ecole garde-enfants prime-demenagement animal-fichier animal-jour-j trajet medecin "
        "liberation-proprietaire assurance-proprietaire"),
    "locataire seul, vide hors zone tendue, sans véhicule": (
        [], "conge-3-mois edl-sortie depot-garantie bail assurance-habitation",
        "conge-1-mois conge-meuble carte-grise assurance-auto repartition pro-formalite pro-bail ecole trajet"),
    "locataire d'un meublé": (
        ["--meuble", "--zone-tendue"], "conge-meuble edl-sortie depot-garantie", "conge-1-mois conge-3-mois"),
    "premier logement (départ de chez les parents)": (
        ["--depart", "premier"], "bail assurance-habitation edl-entree energie-nouveau internet caf",
        "conge-1-mois conge-3-mois conge-meuble edl-sortie edl-sortie-rdv depot-garantie energie-ancien "
        "compteurs-sortie reparations cles-ancien"),
    "famille de 3 enfants avec un animal, autre région": (
        ["--enfants", 3, "--animaux", "--loin", "--personnes", 2, "--vehicule"],
        "ecole garde-enfants prime-demenagement animal-fichier animal-jour-j trajet medecin carte-grise", "pro-formalite"),
    "famille de 2 enfants": (["--enfants", 2], "ecole garde-enfants", "prime-demenagement animal-fichier trajet"),
    "propriétaire vers propriétaire": (
        ["--depart", "proprietaire", "--arrivee", "proprietaire"],
        "liberation-proprietaire assurance-proprietaire energie-ancien compteurs-sortie internet changement-coordonnees",
        "conge-1-mois conge-3-mois bail assurance-habitation edl-entree edl-sortie depot-garantie depot-entree caf"),
    "locataire vers propriétaire, avec des déménageurs": (
        ["--arrivee", "proprietaire", "--transport", "demenageur"],
        "conge-3-mois edl-sortie depot-garantie assurance-proprietaire devis-demenageurs reserver-demenageur",
        "utilitaire bail assurance-habitation edl-entree"),
}
check(len(SITUATIONS) == 8, "8 situations types")
for i, (label, (opts, present, absent)) in enumerate(SITUATIONS.items()):
    code, d, out = data("plan", f"s{i}", "--date", "31/03/2027", *opts, today="01/12/2026")
    ids = {r["id"] for r in (d or {}).get("taches", [])}
    check(code == 0 and set(present.split()) <= ids and not set(absent.split()) & ids,
          f"situation « {label} » : les tâches attendues, aucune hors sujet",
          (sorted(set(present.split()) - ids), sorted(set(absent.split()) & ids), out[-300:]))
    known = set(present.split()) | set(absent.split())
    check(known <= set(tasks), f"situation « {label} » : le test ne cite que des tâches de la table", known - set(tasks))
    who = {r["pour"] for r in (d or {}).get("taches", [])}
    check(("chacun" in who) == ("--personnes" in opts),
          f"situation « {label} » : « chacun » seulement quand on est plusieurs", who)
code, d, out = data("plan", "s-util", "--date", "31/03/2027", "--transport", "utilitaire", today="01/12/2026")
ids = {r["id"] for r in d["taches"]}
check("utilitaire" in ids and not {"devis-demenageurs", "reserver-demenageur"} & ids,
      "transport choisi : l'utilitaire seul, plus de devis de déménageurs", sorted(ids))

# ================================================================== 3. les dates
code, d, out = data("plan", "dates", "--date", "31/03/2027", "--cles-entree", "20/03/2027", "--enfants", 3,
                    "--vehicule", "--zone-tendue", today="01/12/2026")
r = {t["id"]: t for t in d["taches"]}
check((r["conge-1-mois"]["limite"], r["depot-garantie"]["conseille"], r["carte-grise"]["limite"],
       r["prime-demenagement"]["limite"]) == ("28/02/2027", "30/04/2027", "30/04/2027", "30/09/2027"),
      "mois entiers : 31/03 moins 1 mois = 28/02, plus 1 mois = 30/04, plus 6 mois = 30/09",
      [r[k] for k in ("conge-1-mois", "depot-garantie", "carte-grise", "prime-demenagement")])
check(r["assurance-habitation"]["limite"] == "20/03/2027" and r["edl-entree"]["conseille"] == "20/03/2027"
      and r["edl-sortie"]["conseille"] == "31/03/2027" and r["internet"]["conseille"] == "27/02/2027",
      "repères : les clés du nouveau logement pour l'arrivée, la remise des anciennes pour le départ", r["internet"])
check(all(not t["limite"] or day(t["conseille"]) <= day(t["limite"]) for t in d["taches"])
      and all(day(t["echeance"]) >= date(2026, 12, 1) for t in d["taches"]),
      "aucune date conseillée après sa date limite, aucune échéance avant aujourd'hui")
code, d2, out = data("plan", "dates3", "--date", "2027-03-31", today="01/12/2026")
code3, d3, out3 = data("plan", "dates4", "--date", "31/03", today="01/12/2026")
check(d2 and d3 and d2["date"] == d3["date"] == "31/03/2027",
      "date donnée en AAAA-MM-JJ ou sans année (la prochaine) : la même", (out, out3))
for bad, why in ((["plan", "x", "--date", "31/02/2027"], "date illisible"), (["plan", "x"], "il manque la date"),
                 (["plan", "x", "--date", "31/03/2027", "--depart", "squat"], "--depart"),
                 (["plan", "x", "--date", "31/03/2027", "--piscine"], "option inconnue"),
                 (["plan"], "il manque le dossier"), (["a-faire", "vide"], "pas de plan"),
                 (["valise"], "commande inconnue")):
    code, out = run(*bad)
    check(code == 3 and why in out and "Traceback" not in out, f"erreur d'utilisation dite en français : {why}", out)
check(not (WORK / "x" / "plan.csv").exists(), "une commande refusée n'écrit aucun plan")
code, out = run(today=None)
check(code == 0 and "a-faire" in out and "controle" in out, "sans argument : le mode d'emploi", out[:200])

# ================================================================== 4. à moins d'un mois du départ
URGENT = ["plan", "dm", "--date", "15/03/2027", "--cles-entree", "12/03/2027", "--zone-tendue", "--social",
          "--vehicule", "--pro", "--personnes", 2]
code, d, out = data(*URGENT)
r = {t["id"]: t for t in d["taches"]}
states = [t["etat"] for t in d["taches"]]
check(r["conge-1-mois"]["etat"] == "en retard" and r["conge-1-mois"]["limite"] == "15/02/2027"
      and r["conge-1-mois"]["echeance"] == "15/02/2027" and d["en_retard"] == 1,
      "à 11 jours du départ : le congé pas encore donné est en retard, à sa vraie date limite", r["conge-1-mois"])
check(r["internet"]["etat"] == "tout de suite" and r["internet"]["echeance"] == "04/03/2027"
      and r["assurance-habitation"]["etat"] == "à venir" and day(r["assurance-habitation"]["echeance"]) <= date(2027, 3, 12)
      and r["carte-grise"]["limite"] == "15/04/2027" and d["tout_de_suite"] >= 10,
      "ce qui aurait dû être fait sort « tout de suite », à la date du jour ; le reste garde sa date", r["internet"])
order = [s for s in ("en retard", "tout de suite", "aujourd'hui", "à venir", "fait") if s in states]
check(states == sorted(states, key=order.index) and states[0] == "en retard",
      "ordre : la date limite passée, puis tout de suite, puis la suite", states)
later = [day(t["echeance"]) for t in d["taches"] if t["etat"] == "à venir"]
check(later == sorted(later) and len(later) > 15, "la suite est dans l'ordre des dates", later[:6])
code, out = run(*URGENT)
check("Date limite passée (1)" in out and "À faire tout de suite" in out and "le loyer reste dû" in out
      and "lundi 15/03/2027 (dans 11 jours)" in out and "Sans source officielle lue" in out,
      "à l'écran : le retard et ce qu'il coûte, le jour du départ, les tâches sans source signalées", out[:600])
raw = (WORK / "dm" / "plan.csv").read_bytes()
check(raw.startswith(b"\xef\xbb\xbf") and raw.decode("utf-8-sig").splitlines()[0] == ";".join(mod.COLS)
      and json.loads((WORK / "dm" / "situation.json").read_text(encoding="utf-8"))["date"] == "15/03/2027",
      "plan.csv s'ouvre dans Excel (BOM, point-virgule) ; la situation est gardée dans le dossier")

# ================================================================== 5. fait, relance, à-faire sans doublon
code, out = run("fait", "dm", "conge-1-mois", "bail", "--le", "10/02/2027")
code2, d, out2 = data(*URGENT[:2])
r = {t["id"]: t for t in d["taches"]}
check(code == 0 and "✓ fait le 10/02/2027" in out and r["conge-1-mois"]["etat"] == "fait" and r["bail"]["fait"] == "10/02/2027"
      and d["en_retard"] == 0 and d["faites"] == 2 and d["date"] == "15/03/2027",
      "une tâche notée faite n'est plus en retard, et le reste après une relance sans option", (out, r["bail"]))
code, out = run("fait", "dm", "piscine")
check(code == 3 and "tâche inconnue" in out, "fait : tâche inconnue refusée", out)
before = (WORK / "dm" / "plan.csv").read_bytes()
code, a, out = data("a-faire", "dm", "--projet", "demenagement-2026")
todo = len(d["taches"]) - 2
check(code == 0 and len(a["ajouts"]) == todo and not a["deplacements"] and not a["termines"] and not a["retraits"]
      and (WORK / "dm" / "plan.csv").read_bytes() == before,
      f"a-faire : {todo} à-faire à poser (les 2 tâches faites n'en sont pas), et rien n'est écrit", out[-300:])
check(all(c.startswith('brain add -t todo -T "Déménagement : ') and " --due " in c and " --id demenagement-" in c
          and c.endswith(" -p demenagement-2026 --domaine perso --commun non") for c in a["ajouts"])
      and all(len(shlex.split(c)) == 18 for c in a["ajouts"]),
      "chaque à-faire : daté, identifiant fixe, projet, domaine perso, jamais dans le cerveau commun", a["ajouts"][:1])
run("a-faire", "dm", "--poses")
code, a, out = data("a-faire", "dm", "--projet", "demenagement-2026")
check(not a["commandes"] and "Rien à poser" in run("a-faire", "dm")[1], "après --poses : plus rien à poser", a)
# la date recule de 2 jours : seuls les à-faire dont l'échéance bouge sont déplacés, aucun n'est reposé
old_due = {k: v["echeance"] for k, v in rows_of("dm").items()}
run("plan", "dm", "--date", "17/03/2027")
new_due = {k: v["echeance"] for k, v in rows_of("dm").items()}
moved = sorted(k for k in new_due if new_due[k] != old_due[k] and k not in ("conge-1-mois", "bail"))
code, a, out = data("a-faire", "dm")
check(len(moved) > 10 and not a["ajouts"] and not a["termines"] and not a["retraits"] and a["projet"] == "dm"
      and sorted(c.split()[2] for c in a["deplacements"]) == sorted(f"demenagement-{k}" for k in moved)
      and all(c.startswith("brain edit demenagement-") and " --due " in c for c in a["deplacements"]),
      "date changée : des `brain edit --due` pour les à-faire qui bougent, aucun doublon", (len(moved), a["ajouts"][:1]))
check(rows_of("dm")["bail"]["fait"] == "10/02/2027" and rows_of("dm")["internet"]["pose"] == old_due["internet"],
      "le plan refait garde les tâches faites et ce qui est déjà posé")
run("a-faire", "dm", "--poses")
run("fait", "dm", "internet")
run("plan", "dm", "--non-vehicule")
code, a, out = data("a-faire", "dm")
check(a["termines"] == ["brain done demenagement-internet"]
      and sorted(a["retraits"]) == ["brain rm demenagement-assurance-auto", "brain rm demenagement-carte-grise",
                                    "brain rm demenagement-stationnement-resident"]
      and not a["ajouts"] and rows_of("dm")["carte-grise"]["etat"] == "retirée",
      "tâche faite → `brain done` ; situation changée (plus de véhicule) → `brain rm` des à-faire qui ne valent plus", a)
run("a-faire", "dm", "--poses")
code, a, out = data("a-faire", "dm")
check(not a["commandes"] and "carte-grise" not in rows_of("dm") and rows_of("dm")["internet"]["pose"] == "fait",
      "après --poses : les tâches retirées sortent du plan, plus rien à faire", a)
run("fait", "dm", "internet", "--annuler")
check(rows_of("dm")["internet"]["fait"] == "" and rows_of("dm")["internet"]["etat"] == "tout de suite",
      "fait --annuler : la tâche est rouverte")

# ================================================================== 6. dans un vrai cerveau de test
folder = WORK / "Déménagement 2026"
folder.mkdir()
code, out = brain("proj", "add", folder)
pid = out.split("`")[1] if "`" in out else ""
check(code == 0 and pid == "demenagement-2026", "le dossier devient un projet du cerveau", out)
TODAY = date.today()
jour = date.fromordinal(TODAY.toordinal() + 5)
code, d, out = data("plan", folder, "--date", jour.strftime("%d/%m/%Y"), "--depart", "premier", today=None)
code, a, out = data("a-faire", folder, today=None)
check(a and a["projet"] == pid and len(a["ajouts"]) >= 20, "le projet par défaut est le nom du dossier, sans accent", out[-200:])
fails = []
for c in a["ajouts"]:
    code, out = brain(*shlex.split(c)[1:])
    if code != 0 or "✓ mémorisé" not in out:
        fails.append(out[-200:])
check(not fails, f"les {len(a['ajouts'])} commandes posent chacune un à-faire dans le cerveau", fails[:2])
code, again = brain(*shlex.split(a["ajouts"][0])[1:])
check("déjà pris" in again, "la même commande relancée ne crée pas de doublon (identifiant fixe)", again)
graph = json.loads((TMP / "brain" / "graph.json").read_text(encoding="utf-8"))
nodes = graph["nodes"] if isinstance(graph.get("nodes"), list) else list(graph.get("nodes", {}).values())
mine = [n for n in nodes if n["id"].startswith("demenagement-") and n.get("type") == "todo"]
check(len(mine) == len(a["ajouts"]) and all(n.get("project") == pid and (n.get("meta") or {}).get("due") for n in mine),
      "chaque à-faire est daté et rangé dans le projet", len(mine))
from brainkit import commun_prive  # noqa: E402

leaks = [n["id"] for n in mine if commun_prive.verdict(n, {pid})[0]]  # même si le projet était partagé
check(mine and not leaks, "aucun à-faire du déménagement ne peut partir dans le cerveau commun (--commun non)", leaks)
check(all("perso" in str((n.get("meta") or {}).get("domaine") or n.get("domaine") or "") for n in mine),
      "chaque à-faire est en domaine « perso »", mine[:1])
code, out = brain("todo", "-p", pid)
code2, out_all = brain("todo")
brain("add", "-t", "todo", "-T", "Payer la cantine", "--due", "demain", "-p", "none")
code3, out_other = brain("todo", "-p", pid)
check(code == 0 and out.count("`demenagement-") == len(mine) and "Payer la cantine" not in out_other
      and "Payer la cantine" in brain("todo")[1],
      "brain todo -p <projet> : seulement les à-faire du déménagement", out[:200])
code, out = brain("todo", "-p", "inconnu")
check(code == 0 and "Aucune tâche" in out, "brain todo -p : projet sans à-faire, dit simplement", out)
brain("index")
text = next(iter(sorted((TMP / "brain").rglob("BRAIN.md")))).read_text(encoding="utf-8")
part = text.split("## ⏰ Échéances", 1)[-1].split("\n## ", 1)[0]
dues = [ln for ln in part.splitlines() if ln.startswith("- ") and not ln.startswith("- …")]
hidden = sum(1 for n in mine if (date.fromisoformat(n["meta"]["due"]) - TODAY).days <= 7) + 1 - 6
check(len(dues) == 6 and f"- … +{hidden} échéances : `todo`" in part and hidden > 5,
      "démarrage : 6 échéances montrées, puis « … +N échéances : `todo` » (avant : les autres passaient sous silence)",
      (hidden, len(dues), part[-200:]))
for n in mine[5:]:
    brain("done", n["id"])
brain("index")
text = next(iter(sorted((TMP / "brain").rglob("BRAIN.md")))).read_text(encoding="utf-8")
part = text.split("## ⏰ Échéances", 1)[-1].split("\n## ", 1)[0]
check("- …" not in part and 1 <= len([ln for ln in part.splitlines() if ln.startswith("- ")]) <= 6,
      "démarrage : avec 6 échéances ou moins, pas une ligne de plus qu'avant", part[-300:])

if not remove_tree(TMP, wait=60):
    print(f"(dossier pas effacé : {TMP})")
print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
