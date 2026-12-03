"""Déménagement : le rétroplanning. D'une date et d'une situation, la liste des tâches datées (`plan.csv`), puis les
commandes qui les posent en à-faire du cerveau ; ensuite qui prévenir, les lettres à trous et l'état des lieux
(demarches.py). Bibliothèque standard, aucun réseau ; les dates sont calculées ici, jamais devinées. Les tâches
viennent de `references/demarches.json` (délais légaux avec leur source officielle).

Usage :
  python demenagement.py plan <dossier> --date JJ/MM/AAAA [--cles-entree DATE] [--cles-sortie DATE]
        [--depart locataire|foyer|proprietaire|premier] [--arrivee locataire|proprietaire] [--meuble] [--zone-tendue]
        [--social] [--loin] [--vehicule] [--pro] [--enfants N] [--animaux] [--personnes N]
        [--moins-30] [--salarie] [--alternant] [--sans-emploi-stable] [--difficultes] [--cheque-energie]
        (pour les aides ; --non-moins-30 etc. pour dire non ; sans réponse, l'aide reste une question)
        [--transport demenageur|utilitaire|indecis] [--json]
      écrit <dossier>/plan.csv et <dossier>/situation.json, et montre le plan : ce qui est en retard, ce qui est à
      faire tout de suite, puis la suite par date. Relancé avec une seule option (une nouvelle date, par exemple), il
      reprend la situation gardée et ne perd ni les tâches faites ni les à-faire déjà posés.
      --depart foyer : on quitte un logement-foyer (foyer de jeunes travailleurs, résidence sociale) ; --social : le
      nouveau logement est un logement social ; --loin : autre région ; --pro : activité domiciliée chez soi ;
      --personnes : adultes du foyer ; --non-<option> (ex. --non-vehicule) retire une option gardée.
  python demenagement.py fait <dossier> <id> [<id>…] [--le DATE] [--annuler]
      note une tâche du plan ou une ligne d'organismes.csv faite (ou la rouvre)
  python demenagement.py a-faire <dossier> [--projet ID] [--poses] [--json]
      les commandes `brain` qui posent, déplacent, terminent ou retirent les à-faire, sans rien lancer ; après les
      avoir lancées, --poses le note dans plan.csv, pour qu'une relance ne crée aucun doublon
  python demenagement.py organismes <dossier> [--json]
      écrit ou met à jour <dossier>/organismes.csv : qui prévenir, de quoi, comment, pour quand. Le nom de chaque
      organisme, les lignes ajoutées à la main et ce qui est noté fait sont gardés d'une fois sur l'autre.
  python demenagement.py demarches <dossier> [--json]
      ce qui reste à faire dans organismes.csv, les retards d'abord, sans rien réécrire
  python demenagement.py lettre <dossier> [<modèle>] [--pour "organisme"] [--refaire]
      sans modèle : les lettres possibles ; avec : <dossier>/lettres/<modèle>.txt, dates calculées, le reste à
      compléter entre crochets. Rien n'est envoyé.
  python demenagement.py etat-des-lieux <dossier> [--logement ancien|nouveau] [--pieces "séjour, cuisine"] [--ecarts]
      écrit <dossier>/etat-des-lieux-nouveau.csv (ou -ancien) : entrée et sortie côte à côte, un fichier par logement ;
      --ecarts : ce qui s'est abîmé entre l'entrée et la sortie
  python demenagement.py inventaire <dossier> [--pieces "chambre, cuisine, box"] [--json]
      écrit ou complète <dossier>/inventaire.csv (pièce, objet, nombre, sort, lieu, volume) : le volume à déménager,
      marge comprise, la taille d'utilitaire et le nombre de trajets ; ce qui se vend, se donne, se jette, s'achète
  python demenagement.py carton <dossier> --piece cuisine [--contenu "…"] [--fragile] [--pro]
      ajoute un carton numéroté à <dossier>/cartons.csv et dit quoi écrire dessus au marqueur
  python demenagement.py cartons <dossier>      la liste des cartons, par pièce, et ce qui s'écrit sur chacun
  python demenagement.py ou <dossier> <mot>     dans quel carton est un objet (sans accents ni pluriels)
  python demenagement.py devis <dossier>        <dossier>/devis.csv comparé à volume égal ; un prix vient d'un devis
  python demenagement.py jour-j <dossier> [--debut 8:00] [--aides N] [--trajet MINUTES]
      le déroulé du jour J heure par heure, qui fait quoi, écrit dans <dossier>/jour-j.txt
  python demenagement.py budget <dossier> [--parts "Prénom 50, Prénom 50"] [--json]
      écrit ou complète <dossier>/budget.csv (prévu, réel, qui a payé, pro) : écarts, reste à payer, qui doit quoi
  python demenagement.py aides <dossier> [--json]
      écrit <dossier>/aides.csv : les aides possibles avec leur date, celles à vérifier avec leurs questions
  python demenagement.py controle [--json]
      contrôle les tables (démarches, organismes, lettres, état des lieux) : sources, dates de lecture, délais

Plan (CSV, point-virgule, s'ouvre dans Excel) : id;tache;categorie;pour;conseille;limite;echeance;etat;preuve;source;
lu;fait;pose. Dates en JJ/MM/AAAA (AAAA-MM-JJ accepté). Code de sortie : 0 bon, 1 à corriger, 3 erreur d'utilisation."""
import calendar
import csv
import importlib
import json
import re
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

TABLE = Path(__file__).resolve().parent.parent / "references" / "demarches.json"
COLS = ["id", "tache", "categorie", "pour", "conseille", "limite", "echeance", "etat", "preuve", "source", "lu", "fait",
        "pose"]
DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
CHOICES = {"depart": ("locataire", "foyer", "proprietaire", "premier"), "arrivee": ("locataire", "proprietaire"),
           "transport": ("demenageur", "utilitaire", "indecis")}
ELIGIBILITY = ("moins_30", "salarie", "alternant", "sans_emploi_stable", "difficultes", "cheque_energie")
# ↑ pour les aides : oui, non (--non-…), ou pas encore dit (une question, jamais un oui supposé)
FLAGS = ("meuble", "zone_tendue", "social", "loin", "vehicule", "pro", "animaux") + ELIGIBILITY
CONDITIONS = set(FLAGS) | {"depart_locataire", "depart_foyer", "depart_proprietaire", "premier_logement", "depart_loue",
                           "arrivee_locataire", "arrivee_proprietaire", "arrivee_prive", "preavis_1_mois",
                           "preavis_3_mois", "enfants", "enfants3", "plusieurs", "demenageur", "utilitaire"}
NUMBERS = ("enfants", "personnes")
DATES = ("date", "cles_entree", "cles_sortie")
DEFAULT = {"depart": "locataire", "arrivee": "locataire", "transport": "indecis", "personnes": 1, "enfants": 0}
POUR = {"foyer": "le foyer", "chacun": "chacun", "pro": "l'activité"}
STALE_DAYS = 365
UNSAFE = re.compile(r'["$`\\\r\n]')


class Usage(Exception):
    """Erreur d'utilisation : dite en une ligne, code 3."""


# ------------------------------------------------------------------------------------------ dates
def parse_date(raw, today) -> date:
    """« 15/03/2027 », « 15/03 » (la prochaine), « 2027-03-15 » → date ; sinon Usage."""
    s = str(raw or "").strip()
    try:
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            return date(*(int(x) for x in m.groups()))
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?", s)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
            if y:
                return date(int(y) + (2000 if len(y) == 2 else 0), mo, d)
            day = date(today.year, mo, d)
            return day if day >= today - timedelta(days=60) else date(today.year + 1, mo, d)
    except ValueError:
        pass
    raise Usage(f"date illisible : « {s} » (attendu : 15/03/2027, 15/03 ou 2027-03-15)")


def fr(d) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def read_date(text):
    """Une date du plan (JJ/MM/AAAA ou AAAA-MM-JJ) → date, ou None si la case est vide ou illisible."""
    s = (text or "").strip()
    for rx, order in ((r"(\d{1,2})/(\d{1,2})/(\d{4})", (2, 1, 0)), (r"(\d{4})-(\d{1,2})-(\d{1,2})", (0, 1, 2))):
        m = re.fullmatch(rx, s)
        if m:
            try:
                return date(*(int(m.groups()[i]) for i in order))
            except ValueError:
                return None
    return None


def shift(day, off) -> date:
    """Décalage de la table : {"jours": n} ou {"mois": n} (même jour du mois, ramené à la fin du mois s'il manque)."""
    if "mois" in off:
        k = day.year * 12 + day.month - 1 + int(off["mois"])
        y, mo = divmod(k, 12)
        return date(y, mo + 1, min(day.day, calendar.monthrange(y, mo + 1)[1]))
    return day + timedelta(days=int(off.get("jours", 0)))


def in_days(day, today) -> str:
    k = (day - today).days
    if k == 0:
        return "aujourd'hui"
    return (f"dans {k} jour" if k > 0 else f"il y a {-k} jour") + ("s" if abs(k) > 1 else "")


# ------------------------------------------------------------------------------------------ situation
def flags(sit) -> set:
    """Les conditions de la table (`si`, `sauf`) vraies pour cette situation."""
    out = {f for f in FLAGS if sit.get(f)}
    dep, arr, tr = sit.get("depart"), sit.get("arrivee"), sit.get("transport")
    out.add({"locataire": "depart_locataire", "foyer": "depart_foyer", "proprietaire": "depart_proprietaire",
             "premier": "premier_logement"}[dep])
    if dep in ("locataire", "foyer"):
        out.add("depart_loue")  # un état des lieux, des clés et un dépôt de garantie à récupérer
    out.add("arrivee_" + arr)
    if arr == "locataire" and not sit.get("social"):
        out.add("arrivee_prive")  # un logement loué du secteur privé
    if dep == "locataire" and not sit.get("meuble"):
        out.add("preavis_1_mois" if sit.get("zone_tendue") or sit.get("social") else "preavis_3_mois")
    if int(sit.get("enfants") or 0) > 0:
        out.add("enfants")
    if int(sit.get("enfants") or 0) >= 3:
        out.add("enfants3")
    if int(sit.get("personnes") or 1) > 1:
        out.add("plusieurs")
    if tr in ("demenageur", "indecis"):
        out.add("demenageur")
    if tr in ("utilitaire", "indecis"):
        out.add("utilitaire")
    return out


def describe(sit) -> str:
    dep = {"locataire": "locataire", "foyer": "résident d'un foyer", "proprietaire": "propriétaire",
           "premier": "premier logement"}[sit["depart"]]
    arr = {"locataire": "locataire", "proprietaire": "propriétaire"}[sit["arrivee"]]
    parts = [f"{dep} → {arr}"]
    if sit["depart"] == "locataire":
        parts.append("logement quitté " + ("meublé" if sit.get("meuble") else "vide")
                     + (" en zone tendue" if sit.get("zone_tendue") else ""))
    parts += [label for key, label in (("social", "logement social à l'arrivée"), ("loin", "autre région"),
                                       ("vehicule", "véhicule"), ("pro", "activité à domicile"),
                                       ("animaux", "animaux")) if sit.get(key)]
    n, p = int(sit.get("enfants") or 0), int(sit.get("personnes") or 1)
    if n:
        parts.append(f"{n} enfant" + ("s" if n > 1 else ""))
    if p > 1:
        parts.append(f"{p} adultes")
    parts.append({"demenageur": "déménageurs", "utilitaire": "utilitaire", "indecis": "déménageurs ou utilitaire : "
                  "pas encore choisi"}[sit["transport"]])
    return ", ".join(parts)


def load_table() -> dict:
    try:
        return json.loads(TABLE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Usage(f"table des démarches illisible ({TABLE.name}) : {exc}") from None


def groups(t) -> list:
    """`un_de` : l'une au moins de ces conditions ; une entrée en liste demande toutes les siennes."""
    return [[g] if isinstance(g, str) else list(g) for g in t.get("un_de", [])]


def control(table, today) -> tuple:
    """(erreurs, à relire) de la table : un délai légal sans source lue est une erreur."""
    errors, stale, seen = [], [], set()
    for t in table.get("taches", []):
        tid = t.get("id", "?")
        if tid in seen or not re.fullmatch(r"[a-z0-9-]+", tid):
            errors.append(f"{tid} : identifiant en double ou mal formé")
        seen.add(tid)
        if t.get("repere") not in ("J", "entree", "sortie") or not isinstance(t.get("conseille"), dict):
            errors.append(f"{tid} : repère ou date conseillée absents")
        if not t.get("titre") or UNSAFE.search(t.get("titre", "")):
            errors.append(f"{tid} : titre absent, ou avec un caractère interdit dans une commande")
        if t.get("pour") not in POUR:
            errors.append(f"{tid} : « pour » doit être foyer, chacun ou pro")
        src, lu = t.get("source", ""), read_date(t.get("lu", ""))
        if src and src not in table.get("sources", {}):
            errors.append(f"{tid} : source {src} sans adresse")
        if t.get("limite") and not (src and lu):
            errors.append(f"{tid} : un délai légal demande une source officielle et sa date de lecture")
        if not (src and lu) and t.get("usage") is not True:
            errors.append(f"{tid} : ni source officielle lue ni « usage » : dire d'où vient la tâche")
        unknown = (set(t.get("si", ())) | set(t.get("sauf", ())) | {f for g in groups(t) for f in g}) - CONDITIONS
        if unknown:
            errors.append(f"{tid} : condition inconnue ({', '.join(sorted(unknown))}) : la ligne ne sortirait jamais")
        if t.get("categorie") == "aides" and not (src and lu and t.get("organisme")):
            errors.append(f"{tid} : une aide demande sa fiche officielle lue et son organisme, jamais un « usage »")
        if lu and (today - lu).days > STALE_DAYS:
            stale.append(tid)
    return errors, stale


# ------------------------------------------------------------------------------------------ plan
def build(sit, today, table) -> list:
    """Les lignes du plan pour cette situation, sans les cases que l'utilisateur remplit (fait, pose)."""
    on = flags(sit)
    anchors = {"J": sit["date"], "entree": sit["cles_entree"], "sortie": sit["cles_sortie"]}
    rows = []
    for t in table["taches"]:
        if not set(t.get("si", ())) <= on or set(t.get("sauf", ())) & on:
            continue
        if t.get("un_de") and not any(set(g) <= on for g in groups(t)):
            continue
        base = anchors[t["repere"]]
        limit = shift(base, t["limite"]) if t.get("limite") else None
        advised = shift(base, t["conseille"])
        if limit and advised > limit:
            advised = limit
        rows.append({"id": t["id"], "tache": t["titre"], "categorie": t["categorie"],
                     "pour": POUR[t["pour"]] if t["pour"] != "chacun" or "plusieurs" in on else "le foyer",
                     "conseille": advised, "limite": limit, "preuve": t.get("preuve", ""),
                     "source": table["sources"].get(t.get("source", ""), ""), "lu": fr(read_date(t.get("lu", ""))),
                     "note": t.get("note", ""), "fait": "", "pose": ""})
    return rows


def settle(row, today) -> dict:
    """État et échéance d'une ligne : l'échéance posée dans le cerveau n'est jamais avant aujourd'hui, jamais après la
    date limite ; une date limite passée reste telle quelle (elle se voit en retard)."""
    advised, limit = row["conseille"], row["limite"]
    if row.get("fait"):
        state = "fait"
    elif row.get("etat") == "retirée":
        state = "retirée"
    elif limit and limit < today:
        state = "en retard"
    elif advised < today:
        state = "tout de suite"
    elif advised == today:
        state = "aujourd'hui"
    else:
        state = "à venir"
    due = max(advised, today)
    if limit:
        due = limit if limit < today else min(due, limit)
    return dict(row, etat=state, echeance=due)


def read_plan(path) -> list:
    if not path.is_file():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh, delimiter=";")]
    for r in rows:
        for k in ("conseille", "limite", "echeance"):
            r[k] = read_date(r.get(k, ""))
    return [r for r in rows if r.get("id")]


def write_plan(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(dict(r, **{k: fr(r.get(k)) for k in ("conseille", "limite", "echeance")}))
    tmp.replace(path)


def merge(new, old, today) -> list:
    """Le plan refait garde ce que l'utilisateur a noté (fait) et ce qui est déjà posé dans le cerveau (pose) ; une
    tâche qui ne vaut plus mais dont l'à-faire est posé reste, « retirée », jusqu'à ce que l'à-faire soit retiré."""
    before = {r["id"]: r for r in old}
    out = []
    for r in new:
        prev = before.pop(r["id"], {})
        out.append(settle(dict(r, fait=prev.get("fait", ""), pose=prev.get("pose", "")), today))
    for r in before.values():
        if r.get("pose") and r["pose"] != "fait" and r.get("conseille"):
            out.append(settle(dict(r, etat="retirée", note=""), today))
    return out


def order(rows) -> list:
    """En retard et « tout de suite » : la date limite la plus proche d'abord ; la suite dans l'ordre des dates."""
    rank = {"en retard": 0, "tout de suite": 1, "aujourd'hui": 2, "à venir": 3, "fait": 4, "retirée": 5}

    def key(r):
        k = rank[r["etat"]]
        limit = r["limite"] or date.max
        return (k, limit, r["conseille"], r["id"]) if k < 2 else (k, r["echeance"], limit, r["id"])
    return sorted(rows, key=key)


def show(sit, rows, today, path, stale) -> list:
    d = sit["date"]
    out = [f"Déménagement le {DAYS[d.weekday()]} {fr(d)} ({in_days(d, today)}) — clés du nouveau logement le "
           f"{fr(sit['cles_entree'])}, anciennes clés rendues le {fr(sit['cles_sortie'])}",
           f"Situation : {describe(sit)}"]
    groups = (("en retard", "⚠️ Date limite passée"), ("tout de suite", "🔥 À faire tout de suite"),
              ("aujourd'hui", "📌 Aujourd'hui"), ("à venir", "📅 À venir"))
    for state, title in groups:
        part = [r for r in rows if r["etat"] == state]
        if not part:
            continue
        out.append(f"\n{title} ({len(part)})")
        for r in part:
            when = fr(r["echeance"])[:5] if state == "à venir" else f"prévu le {fr(r['conseille'])[:5]}"
            if r["limite"]:
                when += f" · limite {fr(r['limite'])[:5]}"
            who = "" if r["pour"] == "le foyer" else f" ({r['pour']})"
            out.append(f"- [{when}] {r['tache']}{who} `{r['id']}`")
            if state == "en retard" and r.get("note"):
                out.append(f"  ↳ {r['note']}")
    done = sum(r["etat"] == "fait" for r in rows)
    unread = [r["id"] for r in rows if not r["lu"] and r["etat"] not in ("fait", "retirée")]
    out.append(f"\nPlan écrit : {path} ({len(rows)} tâches, {done} faite" + ("s" if done > 1 else "") + ").")
    if unread:
        out.append(f"Sans source officielle lue ({len(unread)}) : usage ou démarche à vérifier avant de s'y fier.")
    if stale:
        out.append("Sources lues il y a plus de 12 mois, à relire : " + ", ".join(stale))
    out.append(f"Ensuite : python demenagement.py a-faire \"{path.parent}\"")
    return out


# ------------------------------------------------------------------------------------------ à-faire du cerveau
def slug(text) -> str:
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "demenagement"


def short(title) -> str:
    """Titre court de l'à-faire : ce qui précède « : », « ( » ou « ; » ; le reste va dans le corps."""
    return re.split(r"\s[:;(]|\s:\s", title, maxsplit=1)[0].strip().rstrip(",")


def commands(rows, project) -> dict:
    """Les commandes `brain` à lancer, par sorte. Rien n'est lancé ici."""
    out = {"ajouts": [], "deplacements": [], "termines": [], "retraits": []}
    for r in rows:
        tid, due, posed = f"demenagement-{r['id']}", fr(r["echeance"]), r.get("pose", "")
        if r["etat"] == "retirée":
            out["retraits"].append(f"brain rm {tid}")
        elif r["etat"] == "fait":
            if posed and posed != "fait":
                out["termines"].append(f"brain done {tid}")
        elif not posed:
            body = " · ".join(x for x in (r["tache"], f"preuve à garder : {r['preuve']}" if r["preuve"] else "",
                                          f"source : {r['source']}" if r["source"] else "") if x)
            out["ajouts"].append(f'brain add -t todo -T "Déménagement : {short(r["tache"])}" -b "{body}" --due {due} '
                                 f'--id {tid} -p {project} --domaine perso --commun non')
        elif posed != due:
            out["deplacements"].append(f"brain edit {tid} --due {due}")
    return out


def mark_posed(rows) -> list:
    """Après le lancement des commandes : chaque ligne retient l'échéance posée ; les retirées sortent du plan."""
    kept = []
    for r in rows:
        if r["etat"] == "retirée":
            continue
        if r["etat"] == "fait":
            r["pose"] = "fait" if r.get("pose") else ""
        else:
            r["pose"] = fr(r["echeance"])
        kept.append(r)
    return kept


# ------------------------------------------------------------------------------------------ commandes
def options(args) -> tuple:
    """(positions, options) : --clé valeur pour les options à valeur, --clé seule pour les autres."""
    valued = {"date", "cles-entree", "cles-sortie", "depart", "arrivee", "enfants", "personnes", "transport", "projet",
              "le", "aujourdhui", "pour", "pieces", "logement", "piece", "contenu", "debut", "aides", "trajet", "parts"}
    pos, opts, i = [], {}, 0
    while i < len(args):
        a = args[i]
        if a.startswith("--"):
            key = a[2:]
            if key in valued:
                if i + 1 >= len(args):
                    raise Usage(f"--{key} attend une valeur")
                opts[key.replace("-", "_")] = args[i + 1]
                i += 1
            else:
                opts[key.replace("-", "_")] = True
        else:
            pos.append(a)
        i += 1
    return pos, opts


def situation(folder, opts, today) -> dict:
    """La situation gardée dans le dossier, mise à jour par les options données."""
    saved, path = {}, folder / "situation.json"
    if path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Usage(f"{path} est illisible : corrige-le ou efface-le, puis redonne la situation") from None
    sit = dict(DEFAULT, **saved)
    known = set(DATES) | set(CHOICES) | set(FLAGS) | set(NUMBERS) | {"json", "aujourdhui"}
    for key, val in opts.items():
        if key.startswith("non_") and key[4:] in FLAGS:
            sit[key[4:]] = False
        elif key in CHOICES:
            if val not in CHOICES[key]:
                raise Usage(f"--{key} : {' ou '.join(CHOICES[key])} (reçu : « {val} »)")
            sit[key] = val
        elif key in NUMBERS:
            if not str(val).isdigit() or (key == "personnes" and int(val) < 1):
                raise Usage(f"--{key} attend un nombre (reçu : « {val} »)")
            sit[key] = int(val)
        elif key in FLAGS:
            sit[key] = True
        elif key in DATES:
            sit[key] = fr(parse_date(val, today))
        elif key not in known:
            raise Usage(f"option inconnue : --{key.replace('_', '-')}")
    if not sit.get("date"):
        raise Usage("il manque la date du déménagement : --date 15/03/2027")
    out = dict(sit)
    out["date"] = read_date(sit["date"])
    for key in ("cles_entree", "cles_sortie"):
        out[key] = read_date(sit.get(key, "")) or out["date"]
    if not out["date"]:
        raise Usage(f"date gardée illisible dans {path} : redonne --date")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sit, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return out


def more_commands(name="demarches"):
    """Un module voisin (demarches : organismes, lettres, état des lieux ; logistique : inventaire, cartons, devis,
    jour J), chargé seulement quand une commande s'en sert."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module(name)


def emit(as_json, payload, lines) -> None:
    print(json.dumps(payload, ensure_ascii=False, default=fr) if as_json else "\n".join(lines))


def main(argv) -> int:
    if not argv or argv[0] in ("-h", "--help", "aide"):
        print(__doc__)
        return 0
    cmd, (pos, opts) = argv[0], options(argv[1:])
    today = parse_date(opts["aujourdhui"], date.today()) if opts.get("aujourdhui") else date.today()
    as_json = bool(opts.pop("json", False))
    table = load_table()
    if cmd == "controle":
        errors, stale = control(table, today)
        more = more_commands().control_all(sys.modules[__name__], today)
        errors, stale = errors + more[0] + more_commands("logistique").control(sys.modules[__name__]), stale + more[1]
        lines = [f"✗ {e}" for e in errors] + [f"à relire (lue il y a plus de 12 mois) : {s}" for s in stale]
        n = len(table.get("taches", []))
        lines.append(f"{n} tâches, {len(errors)} erreur" + ("s" if len(errors) > 1 else "") + f", {len(stale)} à relire")
        emit(as_json, {"taches": n, "erreurs": errors, "a_relire": stale}, lines)
        return 1 if errors else 0
    known = ("plan", "fait", "a-faire", "organismes", "demarches", "lettre", "etat-des-lieux", "inventaire", "carton",
             "cartons", "ou", "devis", "jour-j", "budget", "aides")
    if cmd not in known:
        raise Usage(f"commande inconnue : « {cmd} » ({', '.join(known)}, controle)")
    if not pos:
        raise Usage(f"il manque le dossier du déménagement : python demenagement.py {cmd} <dossier>")
    folder = Path(pos[0]).expanduser()
    path = folder / "plan.csv"
    core = sys.modules[__name__]
    if cmd in ("organismes", "demarches"):
        return more_commands().cmd_organismes(core, folder, opts, today, as_json, refresh=cmd == "organismes")
    if cmd == "lettre":
        return more_commands().cmd_lettre(core, folder, pos, opts, today, as_json)
    if cmd == "etat-des-lieux":
        return more_commands().cmd_edl(core, folder, opts, today, as_json)
    if cmd == "budget":
        return more_commands("budget").cmd_budget(core, folder, opts, today, as_json)
    if cmd == "aides":
        return more_commands("budget").cmd_aides(core, folder, opts, today, as_json)
    logistics = more_commands("logistique") if cmd in known[7:] else None
    if cmd == "inventaire":
        return logistics.cmd_inventaire(core, folder, opts, today, as_json)
    if cmd in ("carton", "cartons"):
        return logistics.cmd_cartons(core, folder, pos, opts, today, as_json, add=cmd == "carton")
    if cmd == "ou":
        return logistics.cmd_ou(core, folder, pos, as_json)
    if cmd == "devis":
        return logistics.cmd_devis(core, folder, opts, today, as_json)
    if cmd == "jour-j":
        return logistics.cmd_jourj(core, folder, opts, today, as_json)
    if cmd == "plan":
        sit = situation(folder, opts, today)
        rows = order(merge(build(sit, today, table), read_plan(path), today))
        write_plan(path, rows)
        stale = control(table, today)[1]
        count = {s: sum(r["etat"] == s for r in rows) for s in ("en retard", "tout de suite", "aujourd'hui", "fait")}
        emit(as_json, {"date": sit["date"], "situation": describe(sit), "fichier": str(path), "taches": rows,
                       "en_retard": count["en retard"], "tout_de_suite": count["tout de suite"],
                       "faites": count["fait"], "a_relire": stale,
                       "sans_source": [r["id"] for r in rows if not r["lu"]]},
             show(sit, rows, today, path, stale))
        return 0
    rows = [settle(r, today) for r in read_plan(path)]
    if not rows:
        raise Usage(f"pas de plan dans {folder} : commence par « python demenagement.py plan \"{folder}\" --date … »")
    if any(not r["conseille"] for r in rows):
        raise Usage(f"{path} : une date conseillée est illisible ; relance « plan » pour le refaire")
    if cmd == "fait":
        ids = {r["id"] for r in rows}
        elsewhere = {r["id"] for r in more_commands().read_csv(folder / "organismes.csv")}
        unknown = [p for p in pos[1:] if p not in ids and p not in elsewhere]
        if unknown or len(pos) < 2:
            raise Usage("tâche inconnue : " + ", ".join(unknown) if unknown else "il manque l'identifiant de la tâche")
        when = "" if opts.get("annuler") else fr(parse_date(opts["le"], today) if opts.get("le") else today)
        mark = ("✓ fait le " + when) if when else "rouverte"
        lines = []
        if ids & set(pos[1:]):  # le plan n'est réécrit que si une de ses tâches change
            rows = order([settle(dict(r, fait=when, etat="") if r["id"] in pos[1:] else r, today) for r in rows])
            write_plan(path, rows)
            lines += [f"{mark} : {r['tache']} `{r['id']}`" for r in rows if r["id"] in pos[1:]]
        others = [p for p in pos[1:] if p in elsewhere]  # même identifiant aux deux : noté aux deux
        lines += [f"{mark} : {r['organisme']} — {r['quoi']} `{r['id']}`"
                  for r in more_commands().org_mark(core, folder, others, when, today)]
        emit(as_json, {"taches": pos[1:], "fait": when}, lines)
        return 0
    project = opts.get("projet") or slug(folder.resolve().name)
    cmds = commands(rows, project)
    flat = [c for part in cmds.values() for c in part]
    if opts.get("poses"):
        write_plan(path, order(mark_posed(rows)))
        emit(as_json, {"notes": len(flat)}, [f"{len(flat)} commande" + ("s" if len(flat) > 1 else "")
                                             + " notée" + ("s" if len(flat) > 1 else "") + " comme lancée"
                                             + ("s" if len(flat) > 1 else "") + " dans plan.csv."])
        return 0
    lines = [f"# {len(cmds['ajouts'])} à poser, {len(cmds['deplacements'])} à déplacer, {len(cmds['termines'])} à "
             f"terminer, {len(cmds['retraits'])} à retirer — projet « {project} »"] + flat
    lines.append(f"# Une fois lancées : python demenagement.py a-faire \"{folder}\" --poses" if flat
                 else "# Rien à poser : le cerveau est à jour.")
    emit(as_json, dict(cmds, projet=project, commandes=flat), lines)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        sys.exit(main(sys.argv[1:]))
    except Usage as exc:
        print(f"✗ {exc}", file=sys.stderr)
        sys.exit(3)
    except OSError as exc:
        print(f"✗ fichier inaccessible : {exc}", file=sys.stderr)
        sys.exit(3)
