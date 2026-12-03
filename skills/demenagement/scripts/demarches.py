"""Déménagement, après le plan : qui prévenir (`organismes.csv`), les lettres à trous, l'état des lieux comparé.
Appelé par demenagement.py, qui lui passe ses fonctions (`core`) : mêmes dates, même situation, même format de CSV.
Bibliothèque standard, aucun réseau. Rien n'est envoyé : le script prépare, l'utilisateur relit, complète et envoie."""
import csv
import json
import re
from datetime import timedelta
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "references"
LETTERS = Path(__file__).resolve().parent.parent / "assets" / "lettres"
ORG_COLS = ["id", "organisme", "qui", "quoi", "comment", "quand", "limite", "etat", "fait", "preuve", "source", "lu",
            "note"]
EDL_COLS = ["piece", "element", "entree_etat", "entree_note", "sortie_etat", "sortie_note"]
STATES = ("neuf", "bon", "usage", "mauvais")  # du meilleur au pire : un état de sortie plus bas est un écart
BLANK = re.compile(r"\[À COMPLÉTER : [^\]]+\]")
FIELD = re.compile(r"\{\{(\w+)\}\}")
# modèle → la condition de la situation qui le rend possible (vide : toujours)
MODELS = {"conge-bail": "depart_locataire", "conge-foyer": "depart_foyer", "resiliation-contrat": "",
          "changement-adresse": ""}


# ------------------------------------------------------------------------------------------ fichiers
def load(core, name) -> dict:
    try:
        return json.loads((REFS / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise core.Usage(f"table illisible ({name}) : {exc}") from None


def read_csv(path) -> list:
    if not path.is_file():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh, delimiter=";")]


def write_csv(path, cols, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def saved_situation(core, folder) -> dict:
    """La situation notée par « plan » ; sans elle, rien ne peut être daté."""
    if not (folder / "situation.json").is_file():
        raise core.Usage(f"pas de situation dans {folder} : commence par « python demenagement.py plan "
                         f"\"{folder}\" --date … »")
    return core.situation(folder, {}, core.date.today())


# ------------------------------------------------------------------------------------------ organismes
def org_table(core) -> dict:
    t = load(core, "organismes.json")
    return {"sources": t.get("sources", {}), "taches": t.get("organismes", [])}


def base_id(rid) -> str:
    return re.sub(r"-\d+$", "", rid)


def org_build(core, sit, today, table) -> list:
    """Les organismes à prévenir pour cette situation ; à plusieurs, une ligne par adulte pour ce qui est personnel."""
    extra = {t["id"]: t for t in table["taches"]}
    people = int(sit.get("personnes") or 1)
    rows = []
    for r in core.build(sit, today, table):
        t = extra[r["id"]]
        row = dict(r, organisme=t["organisme"], quoi=r["tache"], comment=t.get("comment", ""), qui=r["pour"])
        if t["pour"] == "chacun" and people > 1:
            rows += [dict(row, id=f"{r['id']}-{k}", qui=f"adulte {k}") for k in range(1, people + 1)]
        else:
            rows.append(row)
    return rows


def org_read(core, path) -> list:
    rows = read_csv(path)
    for r in rows:
        r["conseille"], r["limite"] = core.read_date(r.get("quand", "")), core.read_date(r.get("limite", ""))
    return rows


def org_settle(core, row, today) -> dict:
    """Même règle que le plan ; une ligne ajoutée à la main sans date reste « sans date » tant qu'elle n'est pas faite."""
    if row.get("conseille"):
        return core.settle(dict(row, etat=""), today)
    return dict(row, etat="fait" if row.get("fait") else "sans date", echeance=None)


def org_merge(core, new, old, known, today) -> list:
    """Le fichier refait garde ce que l'utilisateur a écrit : le nom de l'organisme, qui s'en charge, fait le, sa note,
    et toutes les lignes qu'il a ajoutées. Une ligne de la table qui ne vaut plus s'en va, sauf si elle est faite."""
    before = {r["id"]: r for r in old if r.get("id")}
    out, taken = [], set()
    for r in new:
        prev = before.get(r["id"], {})
        taken.add(r["id"])
        out.append(dict(r, organisme=prev.get("organisme") or r["organisme"], qui=prev.get("qui") or r["qui"],
                        fait=prev.get("fait", ""), note=prev.get("note", "")))
    mine = 0
    for r in old:
        rid = r.get("id", "")
        if rid in taken:
            continue
        if rid and base_id(rid) in known and not r.get("fait"):
            continue
        if not rid:
            if not (r.get("organisme") or r.get("quoi")):
                continue
            mine += 1
            while f"perso-{mine}" in before or f"perso-{mine}" in taken:
                mine += 1
            r = dict(r, id=f"perso-{mine}")
            taken.add(r["id"])
        out.append(r)
    return [org_settle(core, r, today) for r in out]


def org_rows(core, rows) -> list:
    """Les lignes prêtes à écrire : dates en JJ/MM/AAAA."""
    return [dict(r, quand=core.fr(r.get("conseille")), limite=core.fr(r.get("limite"))) for r in rows]


def org_show(core, rows, today, path, online) -> list:
    rank = {"en retard": 0, "tout de suite": 1, "aujourd'hui": 1, "à venir": 2, "sans date": 3, "fait": 4}
    far = core.date.max  # en retard et à faire maintenant : la limite la plus proche d'abord ; la suite par date

    def key(r):
        k, when = rank[r["etat"]], r.get("conseille") or far
        return (k, r.get("limite") or far, when, r["id"]) if k < 2 else (k, when, r.get("limite") or far, r["id"])
    rows = sorted(rows, key=key)
    count = {s: sum(r["etat"] == s for r in rows) for s in rank}
    now = count["tout de suite"] + count["aujourd'hui"]
    out = [f"Démarches : {len(rows)} organismes à prévenir, {count['fait']} fait" + ("s" if count["fait"] > 1 else "")
           + f", {count['en retard']} en retard, {now} à faire maintenant"]
    groups = (("⚠️ Date limite passée", ("en retard",)), ("🔥 À faire maintenant", ("tout de suite", "aujourd'hui")),
              ("📅 À venir", ("à venir",)), ("❔ Sans date (lignes ajoutées à la main)", ("sans date",)))
    for title, states in groups:
        part = [r for r in rows if r["etat"] in states]
        if not part:
            continue
        out.append(f"\n{title} ({len(part)})")
        for r in part:
            when = core.fr(r["conseille"])[:5] if r.get("conseille") else ""
            if r.get("limite"):
                when += f" · limite {core.fr(r['limite'])[:5]}"
            who = "" if r["qui"] in ("le foyer", "") else f" ({r['qui']})"
            out.append(f"- [{when}] {r['organisme']}{who} : {r['quoi']} `{r['id']}`".replace("[] ", ""))
    todo = [r["organisme"] for r in rows if base_id(r["id"]) in online and r["etat"] != "fait"]
    if todo:
        names = sorted(set(todo))
        out.append(f"\n💡 En une seule démarche en ligne ({len(names)}) : " + ", ".join(names)
                   + " — voir la ligne `changement-en-ligne`.")
    out.append(f"\nFichier : {path} — une ligne par organisme ; ajoute les tiens, note « fait » avec "
               f"« python demenagement.py fait \"{path.parent}\" <id> ».")
    return out


def cmd_organismes(core, folder, opts, today, as_json, refresh) -> int:
    path = folder / "organismes.csv"
    table = org_table(core)
    online = {t["id"] for t in table["taches"] if t.get("en_ligne")}
    old = org_read(core, path)
    if refresh:
        sit = saved_situation(core, folder)
        known = {t["id"] for t in table["taches"]}
        rows = org_merge(core, org_build(core, sit, today, table), old, known, today)
        write_csv(path, ORG_COLS, org_rows(core, rows))
    else:
        if not old:
            raise core.Usage(f"pas de liste dans {folder} : commence par « python demenagement.py organismes "
                             f"\"{folder}\" »")
        rows = [org_settle(core, r, today) for r in old]
    count = {s: sum(r["etat"] == s for r in rows) for s in ("en retard", "tout de suite", "aujourd'hui", "fait")}
    core.emit(as_json, {"fichier": str(path), "organismes": org_rows(core, rows), "en_retard": count["en retard"],
                        "maintenant": count["tout de suite"] + count["aujourd'hui"], "faits": count["fait"],
                        "en_ligne": sorted(r["id"] for r in rows if base_id(r["id"]) in online)},
              org_show(core, rows, today, path, online))
    return 0


def org_mark(core, folder, ids, when, today) -> list:
    """Note « fait » (ou rouvre) les lignes d'organismes.csv parmi ces identifiants ; rend celles qu'il a trouvées."""
    path = folder / "organismes.csv"
    rows = org_read(core, path)
    found = [r for r in rows if r.get("id") in ids]
    if found:
        for r in found:
            r["fait"] = when
        write_csv(path, ORG_COLS, org_rows(core, [org_settle(core, r, today) for r in rows]))
    return found


# ------------------------------------------------------------------------------------------ lettres
def notice(core, sit, model) -> tuple:
    """(durée du préavis en clair, date à laquelle la lettre doit être reçue pour finir le jour de la remise des clés)."""
    out = sit["cles_sortie"]
    if model == "conge-foyer":
        return "8 jours", out - timedelta(days=8)
    if model == "conge-bail":
        on = core.flags(sit)
        months = 1 if sit.get("meuble") or "preavis_1_mois" in on else 3
        return f"{months} mois", core.shift(out, {"mois": -months})
    return "", None


def reason(sit) -> str:
    """Le paragraphe du préavis, d'après la situation ; le justificatif reste à joindre par l'utilisateur."""
    if sit.get("meuble"):
        return "Le logement étant loué meublé, le délai de préavis est d'un mois."
    if sit.get("social"):
        return ("Un logement social m'a été attribué : le délai de préavis est donc d'un mois. Vous trouverez ci-joint "
                "le justificatif : [À COMPLÉTER : nom du justificatif joint, par exemple le courrier d'attribution].")
    if sit.get("zone_tendue"):
        return ("Le logement est situé en zone tendue : le délai de préavis est donc d'un mois. Vous trouverez "
                "ci-joint le justificatif : [À COMPLÉTER : nom du justificatif joint].")
    return "Le délai de préavis est de trois mois."


def cmd_lettre(core, folder, pos, opts, today, as_json) -> int:
    sit = saved_situation(core, folder)
    on = core.flags(sit)
    fit = [m for m, cond in MODELS.items() if not cond or cond in on]
    if len(pos) < 2:
        core.emit(as_json, {"modeles": fit}, ["Lettres possibles pour cette situation : " + ", ".join(fit),
                                               f"python demenagement.py lettre \"{folder}\" <modèle> [--pour \"nom "
                                               "de l'organisme\"]"])
        return 0
    model = pos[1]
    if model not in MODELS:
        raise core.Usage(f"modèle inconnu : « {model} » ({', '.join(MODELS)})")
    if model not in fit:
        raise core.Usage(f"« {model} » ne correspond pas à la situation notée ({core.describe(sit)}) : "
                         + ", ".join(fit))
    try:
        text = (LETTERS / f"{model}.txt").read_text(encoding="utf-8")
    except OSError as exc:
        raise core.Usage(f"modèle illisible ({model}.txt) : {exc}") from None
    who = str(opts.get("pour") or "").strip()
    if core.UNSAFE.search(who):
        raise core.Usage("--pour : un nom simple, sans guillemet ni retour à la ligne")
    length, latest = notice(core, sit, model)
    values = {"aujourdhui": core.fr(today), "sortie": core.fr(sit["cles_sortie"]), "date": core.fr(sit["date"]),
              "entree": core.fr(sit["cles_entree"]), "preavis": length, "motif": reason(sit),
              "destinataire": who or "[À COMPLÉTER : nom et adresse du destinataire]"}
    text = FIELD.sub(lambda m: values[m.group(1)], text)
    name = model + ("-" + core.slug(who) if who else "")
    path = folder / "lettres" / f"{name}.txt"
    if path.exists() and not opts.get("refaire"):
        raise core.Usage(f"{path} existe déjà : ouvre-le, ou ajoute --refaire pour le remplacer")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    blanks = sorted(set(BLANK.findall(text)))
    lines = [f"Lettre préparée : {path}", f"À compléter avant l'envoi ({len(blanks)}) :"] + [f"- {b}" for b in blanks]
    late = bool(latest and latest < today)
    if latest:
        lines.append(f"Préavis de {length}, compté à partir du jour où la lettre est reçue : pour finir le "
                     f"{core.fr(sit['cles_sortie'])}, elle doit être reçue le {core.fr(latest)} au plus tard.")
        if late:
            end = today + timedelta(days=8) if model == "conge-foyer" else core.shift(today, {
                "mois": 1 if length.startswith("1") else 3})
            lines.append(f"⚠️ Cette date est passée : reçue aujourd'hui, la lettre fait finir le préavis le "
                         f"{core.fr(end)} ; ce qui est dû court jusque-là.")
    lines.append("Rien n'est envoyé : relis, complète, signe et envoie toi-même.")
    core.emit(as_json, {"fichier": str(path), "a_completer": blanks, "preavis": length, "recue_avant": latest,
                        "en_retard": late}, lines)
    return 0


# ------------------------------------------------------------------------------------------ état des lieux
def norm(core, text) -> str:
    return core.slug(text).replace("-", " ")


def edl_rows(core, rooms) -> list:
    """Les lignes vides de l'état des lieux : chaque pièce avec ses éléments, puis les compteurs et les clés."""
    table = load(core, "etat-des-lieux.json")
    kinds = {norm(core, k): v for k, v in table["pieces"].items()}
    rows = []
    for room in rooms:
        key = next((k for k in kinds if k != "defaut" and norm(core, room).startswith(k)), "defaut")
        rows += [{"piece": room, "element": e} for e in table["pieces"]["defaut"] + (kinds[key] if key != "defaut"
                                                                                     else [])]
    return rows + [{"piece": "Logement", "element": e} for e in table["logement"]]


def gaps(rows) -> dict:
    """Ce qui diffère entre l'entrée et la sortie, et ce qui n'est pas encore rempli."""
    worse, unseen, odd, empty_in, empty_out = [], [], [], 0, 0
    for r in rows:
        a, b = r.get("entree_etat", "").lower(), r.get("sortie_etat", "").lower()
        empty_in += not a
        empty_out += not b
        for v in (a, b):
            if v and v not in STATES:
                odd.append(f"{r['piece']} — {r['element']} : « {v} »")
        if a in STATES and b in STATES and STATES.index(b) > STATES.index(a):
            worse.append(r)
        elif b in STATES and STATES.index(b) >= 2 and not a:
            unseen.append(r)
    return {"ecarts": worse, "non_notes_a_l_entree": unseen, "etats_inconnus": odd, "vides_entree": empty_in,
            "vides_sortie": empty_out}


def cmd_edl(core, folder, opts, today, as_json) -> int:
    which = str(opts.get("logement") or "nouveau")
    if which not in ("ancien", "nouveau"):
        raise core.Usage(f"--logement : ancien ou nouveau (reçu : « {which} »)")
    path = folder / f"etat-des-lieux-{which}.csv"  # un fichier par logement : on ne compare qu'un logement à lui-même
    old = read_csv(path)
    if opts.get("ecarts"):
        if not old:
            raise core.Usage(f"pas d'état des lieux du logement {which} dans {folder} : « python demenagement.py "
                             f"etat-des-lieux \"{folder}\" --logement {which} --pieces \"séjour, cuisine\" »")
        g = gaps(old)
        lines = [f"État des lieux : {len(old)} lignes, {g['vides_entree']} sans état d'entrée, {g['vides_sortie']} "
                 f"sans état de sortie."]
        for title, key in (("Plus abîmé à la sortie qu'à l'entrée", "ecarts"),
                           ("Abîmé à la sortie, rien de noté à l'entrée", "non_notes_a_l_entree")):
            if g[key]:
                lines.append(f"\n{title} ({len(g[key])})")
                lines += [f"- {r['piece']} — {r['element']} : {r.get('entree_etat') or '?'} → {r['sortie_etat']}"
                          + (f" ({r['sortie_note']})" if r.get("sortie_note") else "") for r in g[key]]
        if g["etats_inconnus"]:
            lines.append(f"\nÉtats non reconnus (attendu : {', '.join(STATES)}) : " + " ; ".join(g["etats_inconnus"]))
        if not (g["ecarts"] or g["non_notes_a_l_entree"]):
            lines.append("Aucun écart entre l'entrée et la sortie dans ce qui est rempli.")
        lines.append("Un écart n'est pas une retenue : l'usure normale reste à la charge du bailleur.")
        core.emit(as_json, dict(g, lignes=len(old)), lines)
        return 0
    rooms = [x.strip() for x in str(opts.get("pieces") or "").split(",") if x.strip()]
    if not rooms and not old:
        raise core.Usage("il manque les pièces : --pieces \"entrée, séjour, cuisine, chambre, salle d'eau, WC\"")
    have = {(norm(core, r.get("piece", "")), norm(core, r.get("element", ""))) for r in old}
    added = [dict({c: "" for c in EDL_COLS}, **r) for r in edl_rows(core, rooms)
             if (norm(core, r["piece"]), norm(core, r["element"])) not in have] if rooms else []
    rows = old + added
    write_csv(path, EDL_COLS, rows)
    core.emit(as_json, {"fichier": str(path), "lignes": len(rows), "ajoutees": len(added)},
              [f"État des lieux : {path} ({len(rows)} lignes, {len(added)} ajoutée" + ("s" if len(added) > 1 else "")
               + ").", f"Une ligne par élément ; état : {', '.join(STATES)} ; la note dit ce qu'on voit, la photo "
               "datée le prouve. Les colonnes d'entrée se remplissent à l'arrivée, celles de sortie au départ.",
               f"Pour comparer : python demenagement.py etat-des-lieux \"{folder}\" --logement {which} --ecarts"])
    return 0


def control_all(core, today) -> tuple:
    """Contrôle des tables de ce module : organismes, modèles de lettres, état des lieux."""
    errors, stale = core.control(org_table(core), today)
    for t in org_table(core)["taches"]:
        if not t.get("organisme"):
            errors.append(f"{t.get('id', '?')} : organisme absent")
    for model in MODELS:
        try:
            text = (LETTERS / f"{model}.txt").read_text(encoding="utf-8")
        except OSError:
            errors.append(f"lettre {model} : modèle absent")
            continue
        unknown = set(FIELD.findall(text)) - {"aujourdhui", "sortie", "date", "entree", "preavis", "motif",
                                              "destinataire"}
        if unknown:
            errors.append(f"lettre {model} : champ inconnu {sorted(unknown)}")
    edl = load(core, "etat-des-lieux.json")
    if not edl.get("pieces", {}).get("defaut") or not edl.get("logement"):
        errors.append("etat-des-lieux.json : il faut « pieces.defaut » et « logement »")
    return errors, stale
