"""Déménagement, la logistique : l'inventaire et son volume (`inventaire.csv`), la taille de l'utilitaire et le nombre de
trajets, les cartons numérotés (`cartons.csv`) et « où est le grille-pain ? », les devis comparés à volume égal
(`devis.csv`), le déroulé du jour J (`jour-j.txt`). Appelé par demenagement.py, qui lui passe ses fonctions (`core`).
Bibliothèque standard, aucun réseau. Les volumes et les rythmes sont des usages, annoncés comme tels ; un prix vient
toujours d'un devis, jamais d'une estimation."""
import math
import re
import unicodedata

import demarches

INV_COLS = ["piece", "objet", "nombre", "sort", "lieu", "volume_unite", "note"]
BOX_COLS = ["numero", "piece", "contenu", "fragile", "pro", "note"]
QUOTE_COLS = ["prestataire", "formule", "volume_m3", "prix", "frais", "acompte", "assurance", "date", "note"]
SORTS = {"garder": "va au nouveau logement", "box": "va au box, ou y reste", "vendre": "à vendre",
         "donner": "à donner", "jeter": "à jeter", "rester": "reste sur place (au foyer, au bailleur)",
         "acheter": "à trouver pour le nouveau logement"}
LEGS = ("logement → nouveau", "box → nouveau", "logement → box")
STOP = {"de", "du", "des", "la", "le", "les", "l", "d", "a", "au", "aux", "en", "et", "un", "une"}
YES = {"oui", "o", "x", "1", "vrai", "yes", "y"}
SAME_VOLUME = 0.15  # deux devis à moins de 15 % du volume de l'inventaire se comparent


# ------------------------------------------------------------------------------------------ mots et nombres
def words(text) -> list:
    """Les mots d'un texte, sans accents, sans majuscules, sans pluriel ni petits mots : « Grille-pains » → grille, pain."""
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    out = []
    for w in re.split(r"[^a-z0-9]+", s):
        if not w or w in STOP:
            continue
        out.append(w[:-1] if len(w) > 3 and w[-1] in "sx" else w)
    return out


def num(text):
    """« 1,5 », « 1.5 », « 12 » → nombre ; vide ou illisible → None."""
    s = str(text or "").strip().replace(" ", "").replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v >= 0 else None


def dec(v) -> str:
    """Nombre à la française, deux décimales au plus : 0.75 → « 0,75 », 2.0 → « 2 »."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def money(v) -> str:
    return f"{v:,.2f}".replace(",", " ").replace(".", ",") + " €"


def yes(text) -> bool:
    return str(text or "").strip().lower() in YES


def hm(minutes) -> str:
    return f"{int(minutes) // 60:02d}:{int(minutes) % 60:02d}"


def quarter(minutes) -> int:
    """Une durée arrondie au quart d'heure supérieur, un quart d'heure au moins."""
    return max(15, 15 * math.ceil(minutes / 15 - 1e-9))


# ------------------------------------------------------------------------------------------ volumes
def catalogue(core) -> tuple:
    """(table des volumes, [(mots d'un nom, objet)]) : chaque nom et chaque autre nom d'un objet."""
    table = demarches.load(core, "volumes.json")
    names = [(tuple(words(n)), o) for o in table["objets"] for n in [o["nom"]] + o.get("aussi", [])]
    return table, names


def match(names, objet):
    """L'objet de la table dont le nom tient entier dans ce qu'a écrit l'utilisateur ; le plus précis gagne
    (« lit 2 places » plutôt que « lit »). None si rien ne correspond."""
    have, best = set(words(objet)), None
    for key, o in names:
        if key and set(key) <= have and (best is None or len(key) > len(best[0])):
            best = (key, o)
    return best[1] if best else None


def sort_of(text):
    """Le sort écrit (« garder », « jeté », « Vendu ») → une clé de SORTS ; vide → garder ; illisible → None."""
    w = "".join(words(text))
    if not w:
        return "garder"
    return next((s for s in SORTS if len(w) >= 3 and s.startswith(w[:4])), None)


def room_rows(table, rooms) -> list:
    """Les objets à compter dans chaque pièce, d'après la table ; « box », « cave », « garage » sont des lieux."""
    kinds = {" ".join(words(k)): v for k, v in table["pieces"].items()}
    rows = []
    for room in rooms:
        w = " ".join(words(room))
        key = next((k for k in kinds if k != "defaut" and (w == k or w.startswith(k + " "))), "defaut")
        place = "box" if "box" in words(room) else ""
        rows += [{"piece": room, "objet": o, "lieu": place} for o in kinds[key]]
    return rows


def inventory(rows, table, names) -> dict:
    """Le bilan de l'inventaire. Complète `volume_unite` (dans `rows`) quand l'objet est connu de la table."""
    legs = dict.fromkeys(LEGS, 0.0)
    out = {"a_compter": [], "volume_inconnu": [], "sort_inconnu": [], "cartons": 0,
           "par_sort": {s: [] for s in SORTS}}
    for r in rows:
        if not r.get("objet"):
            continue
        s, n = sort_of(r.get("sort")), num(r.get("nombre"))
        if s is None or (n is None and r.get("nombre")):
            out["sort_inconnu"].append(r)
            continue
        if n is None:
            if not r.get("sort"):  # une ligne proposée par la table, pas encore comptée
                out["a_compter"].append(r)
                continue
            n = 1  # « acheter un frigo », « jeter le canapé » : un, sauf nombre écrit
        r["_n"] = n
        if n == 0:
            continue
        obj = match(names, r["objet"])
        unit = num(r.get("volume_unite"))
        if unit is None and obj:
            unit = obj["m3"]
            r["volume_unite"] = dec(unit)
        out["par_sort"][s].append(r)
        in_box = "box" in words(r.get("lieu"))
        if s not in ("garder", "box") or (s == "box" and in_box):
            continue
        if obj and words(obj["nom"])[0] == "carton":
            out["cartons"] += int(n)
        if unit is None:
            out["volume_inconnu"].append(r)
            continue
        legs["logement → box" if s == "box" else "box → nouveau" if in_box else "logement → nouveau"] += n * unit
    out["trajets"] = {k: round(v, 2) for k, v in legs.items() if v > 0}
    out["volume"] = round(sum(legs.values()), 2)
    out["avec_marge"] = round(out["volume"] * (1 + table["marge"]), 2)
    out["utilitaire"] = vans(table, out["trajets"])
    return out


def vans(table, legs) -> dict:
    """La plus petite taille d'utilitaire qui fait le plus gros trajet en une fois (au-delà de la plus grande : plusieurs
    allers-retours), et le nombre de trajets pour chaque taille."""
    if not legs:
        return {}
    sizes = sorted(table["utilitaires"])
    need = {k: v * (1 + table["marge"]) for k, v in legs.items()}
    size = next((s for s in sizes if s >= max(need.values()) - 1e-9), sizes[-1])
    count = {s: sum(math.ceil(v / s - 1e-9) for v in need.values()) for s in sizes}
    return {"taille": size, "trajets": {k: math.ceil(v / size - 1e-9) for k, v in need.items()},
            "besoin": {k: round(v, 2) for k, v in need.items()}, "par_taille": count}


def cmd_inventaire(core, folder, opts, today, as_json) -> int:
    path = folder / "inventaire.csv"
    table, names = catalogue(core)
    old = demarches.read_csv(path)
    rooms = [x.strip() for x in str(opts.get("pieces") or "").split(",") if x.strip()]
    if not rooms and not old:
        raise core.Usage("il manque les pièces : --pieces \"chambre, cuisine, salle d'eau, box\"")
    have = {(" ".join(words(r.get("piece"))), " ".join(words(r.get("objet")))) for r in old}
    added = [r for r in room_rows(table, rooms) if (" ".join(words(r["piece"])), " ".join(words(r["objet"]))) not in have]
    rows = old + added
    res = inventory(rows, table, names)
    demarches.write_csv(path, INV_COLS, rows)
    lines = [f"Inventaire : {path} ({len(rows)} lignes, {len(added)} ajoutée" + ("s" if len(added) > 1 else "")
             + f", {len(res['a_compter'])} à compter)."]
    if res["volume"]:
        lines.append(f"À déménager : {dec(res['volume'])} m³, {dec(res['avec_marge'])} m³ avec la marge de "
                     f"{round(table['marge'] * 100)} %, dont {res['cartons']} carton" + ("s" if res["cartons"] > 1 else "")
                     + ".")
        van = res["utilitaire"]
        lines.append(f"Utilitaire proposé : {van['taille']} m³ — " + " ; ".join(
            f"{k} : {dec(van['besoin'][k])} m³, {n} trajet" + ("s" if n > 1 else "") for k, n in van["trajets"].items()))
        lines.append("Autres tailles : " + " ; ".join(f"{s} m³ → {n} trajet" + ("s" if n > 1 else "")
                                                       for s, n in van["par_taille"].items() if s != van["taille"]))
    else:
        lines.append("Aucun volume encore : écris le nombre de chaque objet (0 pour ce que tu n'as pas).")
    for s in ("vendre", "donner", "jeter", "acheter"):
        got = res["par_sort"][s]
        if got:
            lines.append(f"{SORTS[s][0].upper() + SORTS[s][1:]} ({len(got)}) : "
                         + ", ".join(r["objet"] + (f" ×{dec(r['_n'])}" if r["_n"] != 1 else "") for r in got))
    sit = demarches.saved_situation(core, folder) if (folder / "situation.json").is_file() else None
    if res["par_sort"]["acheter"] and sit:
        lines.append(f"  à faire livrer à partir du {core.fr(sit['cles_entree'])}, jour des clés du nouveau logement.")
    if not res["par_sort"]["acheter"] and sit and sit.get("depart") in ("foyer", "premier"):
        lines.append("Le nouveau logement est vide ? Pour le premier soir : " + ", ".join(table["essentiels"])
                     + ". Ce qui manque : une ligne avec le sort « acheter ».")
    if res["par_sort"]["jeter"]:
        lines.append("Pour jeter : déchetterie, ou rendez-vous des encombrants (tâche `encombrants` du plan).")
    for title, key in (("Volume inconnu : écris-le en m³ dans volume_unite", "volume_inconnu"),
                       (f"Sort ou nombre illisible (sorts : {', '.join(SORTS)})", "sort_inconnu")):
        if res[key]:
            lines.append(f"{title} ({len(res[key])}) : " + ", ".join(f"{r['piece']} — {r['objet']}" for r in res[key]))
    if res["a_compter"]:
        by_room = {}
        for r in res["a_compter"]:
            by_room[r.get("piece") or "?"] = by_room.get(r.get("piece") or "?", 0) + 1
        lines.append("À compter (nombre vide ; 0 si tu ne l'as pas) : " + ", ".join(f"{k} {v}" for k, v in by_room.items()))
    lines.append("Les volumes sont des ordres de grandeur, pas des mesures : corrige volume_unite pour un objet hors "
                 "normes. Sort : " + ", ".join(SORTS) + " (vide : garder) ; lieu « box » pour ce qui y est déjà.")
    core.emit(as_json, {"fichier": str(path), "lignes": len(rows), "ajoutees": len(added),
                        **{k: v for k, v in res.items() if k != "par_sort"},
                        "a_compter": len(res["a_compter"]), "volume_inconnu": [r["objet"] for r in res["volume_inconnu"]],
                        "sort_inconnu": [r["objet"] for r in res["sort_inconnu"]],
                        "par_sort": {s: [r["objet"] for r in v] for s, v in res["par_sort"].items()}}, lines)
    return 0


# ------------------------------------------------------------------------------------------ cartons
def marker(r) -> str:
    """Ce qui s'écrit au marqueur sur le carton : le numéro et la pièce d'arrivée, jamais le contenu."""
    return " — ".join([str(r.get("numero", "")), str(r.get("piece", "")).upper()] + (["FRAGILE"] if yes(r.get("fragile"))
                                                                                  else []) + (["PRO"] if yes(r.get("pro"))
                                                                                              else []))


def cmd_cartons(core, folder, pos, opts, today, as_json, add) -> int:
    path = folder / "cartons.csv"
    rows = demarches.read_csv(path)
    if add:
        room = str(opts.get("piece") or "").strip()
        what = str(opts.get("contenu") or " ".join(pos[1:])).strip()
        if not room:
            raise core.Usage("il manque la pièce d'arrivée : --piece cuisine")
        n = 1 + max([int(r["numero"]) for r in rows if str(r.get("numero", "")).isdigit()] or [0])
        row = {"numero": str(n), "piece": room, "contenu": what, "fragile": "oui" if opts.get("fragile") else "",
               "pro": "oui" if opts.get("pro") else ""}
        demarches.write_csv(path, BOX_COLS, rows + [row])
        core.emit(as_json, dict(row, marqueur=marker(row)),
                  [f"Carton {n} noté dans {path}.", f"Au marqueur, sur le dessus et sur deux côtés : {marker(row)}"])
        return 0
    if not path.is_file():
        demarches.write_csv(path, BOX_COLS, [])
    seen, dup, rooms = set(), [], {}
    for r in rows:
        if r.get("numero") in seen:
            dup.append(r.get("numero"))
        seen.add(r.get("numero"))
        rooms[r.get("piece") or "?"] = rooms.get(r.get("piece") or "?", 0) + 1
    fragile = sum(yes(r.get("fragile")) for r in rows)
    pro = sum(yes(r.get("pro")) for r in rows)
    first = [r for r in rows if "premier soir" in " ".join(words(f"{r.get('piece')} {r.get('contenu')} {r.get('note')}"))]
    lines = [f"Cartons : {path} — {len(rows)} carton" + ("s" if len(rows) > 1 else "")
             + (f", {fragile} fragile" + ("s" if fragile > 1 else "") if fragile else "")
             + (f", {pro} de l'activité" if pro else "") + "."]
    if rooms:
        lines.append("Par pièce d'arrivée : " + ", ".join(f"{k} {v}" for k, v in sorted(rooms.items())))
    if dup:
        lines.append("✗ Numéros en double : " + ", ".join(sorted(set(dup))) + " — deux cartons ne doivent pas se confondre.")
    if rooms.get("?"):
        lines.append(f"✗ {rooms['?']} carton(s) sans pièce d'arrivée.")
    if rows and not first:
        lines.append("Pas de carton « premier soir » : chargeurs, trousse, draps, de quoi manger, papier toilette, "
                     "outils ; il voyage avec toi.")
    sit = demarches.saved_situation(core, folder) if (folder / "situation.json").is_file() else None
    if sit and sit.get("pro") and rows and not pro:
        lines.append("Les cartons de l'activité : colonne pro = oui, pour les garder à part et continuer d'expédier.")
    if rows:
        lines.append("\nÀ écrire au marqueur (le contenu reste dans le fichier, pas sur le carton) :")
        lines += [f"  {marker(r)}" for r in sorted(rows, key=lambda r: int(r["numero"]) if r["numero"].isdigit() else 0)]
    lines.append(f"Ajouter : python demenagement.py carton \"{folder}\" --piece cuisine --contenu \"bouilloire, "
                 "grille-pain\" [--fragile] [--pro] ; chercher : python demenagement.py ou \"" + str(folder) + "\" grille-pain")
    core.emit(as_json, {"fichier": str(path), "cartons": len(rows), "par_piece": rooms, "fragiles": fragile, "pro": pro,
                        "doublons": sorted(set(dup)), "premier_soir": bool(first),
                        "marqueur": [marker(r) for r in rows]}, lines)
    return 1 if dup else 0


def cmd_ou(core, folder, pos, as_json) -> int:
    """Où est un objet : dans quel carton, sinon où l'inventaire le met. Sans accents ni pluriels."""
    query = [w for w in words(" ".join(pos[1:]))]
    if not query:
        raise core.Usage("que chercher ? python demenagement.py ou <dossier> grille-pain")

    def hit(text):
        have = words(text)
        return all(any(h == q or h.startswith(q) for h in have) for q in query)

    boxes = [r for r in demarches.read_csv(folder / "cartons.csv")
             if hit(f"{r.get('contenu')} {r.get('note')} {r.get('piece')}")]
    things = [r for r in demarches.read_csv(folder / "inventaire.csv") if hit(f"{r.get('objet')} {r.get('note')}")]
    lines = [f"Carton {r['numero']} ({r.get('piece') or '?'}) : {r.get('contenu') or '—'}" for r in boxes]
    lines += [f"Inventaire : {r['objet']} — {r.get('piece') or '?'}, {sort_of(r.get('sort')) or r.get('sort')}"
              + (f" (au {r['lieu']})" if r.get("lieu") else "") for r in things]
    if not lines:
        lines = [f"Rien trouvé pour « {' '.join(pos[1:])} » dans les cartons ni l'inventaire (accents et pluriels "
                 "ne comptent pas : essaie un autre mot)."]
    core.emit(as_json, {"cartons": [dict(r, marqueur=marker(r)) for r in boxes], "inventaire": things}, lines)
    return 0 if boxes or things else 1


# ------------------------------------------------------------------------------------------ devis
def cmd_devis(core, folder, opts, today, as_json) -> int:
    path = folder / "devis.csv"
    if not path.is_file():
        demarches.write_csv(path, QUOTE_COLS, [])
    rows = [r for r in demarches.read_csv(path) if r.get("prestataire")]
    table, names = catalogue(core)
    inv = inventory(demarches.read_csv(folder / "inventaire.csv"), table, names)["avec_marge"]
    out = []
    for r in rows:
        prix, frais, vol = num(r.get("prix")), num(r.get("frais")) or 0, num(r.get("volume_m3"))
        total = prix + frais if prix is not None else None
        van = bool({"utilitaire", "location", "camion"} & set(words(r.get("formule"))))
        notes, same = [], vol is not None
        if prix is None:
            notes.append("prix à demander")
        if vol is None:
            notes.append("volume du devis à demander" if not van else "taille de l'utilitaire à écrire")
        elif van and inv and vol < inv:  # un utilitaire se compare par sa contenance : trop petit, il faut des trajets
            notes.append(f"{dec(vol)} m³ pour {dec(inv)} m³ : {math.ceil(inv / vol - 1e-9)} trajets")
        elif not van and inv and abs(vol - inv) / inv > SAME_VOLUME:
            notes.append(f"pas à volume égal : {dec(vol)} m³ contre {dec(inv)} m³ à l'inventaire")
            same = False
        out.append(dict(r, total=total, par_m3=round(total / vol, 2) if total is not None and vol and not van else None,
                        comparable=total is not None and same, remarques=notes))
    out.sort(key=lambda r: (r["total"] is None, r["total"] or 0))
    lines = [f"Devis : {path} — {len(out)} devis" + (f" ; inventaire : {dec(inv)} m³ avec la marge" if inv else
                                                    " ; pas d'inventaire, donc pas de comparaison à volume égal") + "."]
    for r in out:
        lines.append(f"- {r['prestataire']} ({r.get('formule') or 'formule ?'}) : "
                     + (money(r["total"]) if r["total"] is not None else "—")
                     + (f", {money(r['par_m3'])} le m³" if r["par_m3"] is not None else "")
                     + (f", acompte {r['acompte']}" if r.get("acompte") else "")
                     + (f", assurance : {r['assurance']}" if r.get("assurance") else "")
                     + (f" — {' ; '.join(r['remarques'])}" if r["remarques"] else ""))
    best = [r for r in out if r["comparable"]]
    if best:
        lines.append(f"Le moins cher à volume égal : {best[0]['prestataire']}, {money(best[0]['total'])}. Le prix n'est "
                     "pas tout : formule, assurance et date comptent.")
    if not out:
        lines.append("Aucun devis : une ligne par devis reçu (prix et volume tels qu'écrits sur le devis ; frais : "
                     "carburant, kilomètres, matériel). Pour un utilitaire, formule « utilitaire ».")
    core.emit(as_json, {"fichier": str(path), "inventaire_m3": inv, "devis": out}, lines)
    return 0


# ------------------------------------------------------------------------------------------ jour J
def clock(text, core) -> int:
    m = re.fullmatch(r"(\d{1,2})(?:[h:](\d{2})?)?", str(text or "").strip().lower())
    if not m or int(m.group(1)) > 23:
        raise core.Usage(f"heure illisible : « {text} » (attendu : 8:00 ou 8h30)")
    return int(m.group(1)) * 60 + int(m.group(2) or 0)


def cmd_jourj(core, folder, opts, today, as_json) -> int:
    sit = demarches.saved_situation(core, folder)
    table, names = catalogue(core)
    res = inventory(demarches.read_csv(folder / "inventaire.csv"), table, names)
    if not res["volume"]:
        raise core.Usage(f"pas de volume : fais d'abord l'inventaire (python demenagement.py inventaire \"{folder}\" "
                         "--pieces …) et compte les objets")
    aides = opts.get("aides") or 0
    if not str(aides).isdigit():
        raise core.Usage(f"--aides attend un nombre (reçu : « {aides} »)")
    people = int(sit.get("personnes") or 1) + int(aides)
    if opts.get("trajet") is not None and not str(opts["trajet"]).isdigit():
        raise core.Usage(f"--trajet attend des minutes (reçu : « {opts['trajet']} »)")
    if sit.get("loin") and opts.get("trajet") is None:
        raise core.Usage("autre région : donne la durée du trajet en minutes, --trajet 240")
    drive = int(opts.get("trajet") or 30)
    van, rate = res["utilitaire"], table["rythme"] * people
    steps, t, lunch = [], clock(opts.get("debut") or "8:00", core), False

    def step(what, minutes, who):
        nonlocal t, lunch
        if not lunch and 12 * 60 <= t < 14 * 60:
            steps.append((t, t + 45, "Pause repas", "tout le monde"))
            t, lunch = t + 45, True
        d = quarter(minutes)
        steps.append((t, t + d, what, who))
        t += d

    step(f"Retirer l'utilitaire de {van['taille']} m³ (permis, pièce d'identité)", 30, "le conducteur")
    plan = [(leg, k + 1, n) for leg, n in van["trajets"].items() for k in range(n)]
    for i, (leg, k, n) in enumerate(plan):
        load = van["besoin"][leg] / n
        step(f"Charger ({leg}{f', trajet {k}/{n}' if n > 1 else ''}, {dec(load)} m³) : le lourd et le gros d'abord, "
             "les cartons ensuite", load / rate * 60, f"tout le monde ({people})")
        step("Trajet", drive, "le conducteur et un passager")
        step("Décharger : chaque carton dans sa pièce, d'après la pièce écrite dessus", load / rate * 60
             * table["facteur_dechargement"], "tout le monde ; une personne dit où va chaque chose")
        if i < len(plan) - 1:
            origin = plan[i + 1][0].split(" → ")[0]
            step("Retour au logement quitté" if origin == "logement" else "Aller au box", drive, "le conducteur")
    if sit["cles_sortie"] == sit["date"]:
        meters = "" if sit.get("depart") == "foyer" else ", relevé des compteurs (photos datées)"
        step(f"Logement quitté : ménage{meters}, état des lieux de sortie, remise des clés", 60, "le titulaire du contrat")
    step("Rendre l'utilitaire (plein fait si le contrat le demande)", 30, "le conducteur")
    before = ["Avant : le carton « premier soir » et les papiers voyagent avec vous ; stationnement réservé aux deux "
              "adresses ; " + ("clés du nouveau logement reçues le " + core.fr(sit["cles_entree"])
                               if sit["cles_entree"] < sit["date"] else "clés du nouveau logement à prendre le matin") + "."]
    if int(sit.get("enfants") or 0):
        before.append("Les enfants sont gardés ailleurs toute la journée (tâche `garde-enfants`).")
    if sit.get("animaux"):
        before.append("L'animal est au calme ailleurs, ou dans une pièce fermée avec un mot sur la porte.")
    if sit.get("pro"):
        before.append("L'activité : l'ordinateur et les cartons « pro » voyagent à part ; les clients sont prévenus.")
    lines = [f"Jour J — {core.DAYS[sit['date'].weekday()]} {core.fr(sit['date'])} : {dec(res['avec_marge'])} m³ marge "
             f"comprise, utilitaire de {van['taille']} m³, {len(plan)} trajet" + ("s" if len(plan) > 1 else "")
             + f", {people} personne" + ("s" if people > 1 else "") + "."] + before + [""]
    lines += [f"{hm(a)} – {hm(b)}  {what}  ({who})" for a, b, what, who in steps]
    if t > 20 * 60:
        lines.append(f"\nFin vers {hm(t)} : c'est tard. Plus de bras (--aides), un utilitaire plus grand, ou une partie "
                     "la veille.")
    lines.append(f"\nDurées estimées : {dec(table['rythme'])} m³ chargés par personne et par heure, trajet de {drive} min "
                 "(usages, pas des mesures) ; à ajuster avec --debut, --aides et --trajet.")
    path = folder / "jour-j.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    core.emit(as_json, {"fichier": str(path), "debut": hm(steps[0][0]), "fin": hm(t), "personnes": people,
                        "utilitaire": van["taille"], "trajets": len(plan),
                        "etapes": [{"de": hm(a), "a": hm(b), "quoi": w, "qui": who} for a, b, w, who in steps]},
              lines + [f"Écrit dans {path}."])
    return 0


# ------------------------------------------------------------------------------------------ contrôle
def control(core) -> list:
    """Erreurs de la table des volumes : un volume nul, un nom en double, une pièce qui cite un objet inconnu."""
    errors = []
    table = demarches.load(core, "volumes.json")
    seen = {}
    for o in table.get("objets", []):
        if not isinstance(o.get("m3"), (int, float)) or o["m3"] <= 0:
            errors.append(f"volumes : {o.get('nom', '?')} sans volume")
        for n in [o.get("nom", "")] + o.get("aussi", []):
            key = " ".join(words(n))
            if key in seen and seen[key] is not o:
                errors.append(f"volumes : « {n} » désigne deux objets")
            seen[key] = o
    for room, items in table.get("pieces", {}).items():
        errors += [f"volumes : pièce {room}, objet inconnu « {i} »" for i in items if " ".join(words(i)) not in seen]
    sizes = table.get("utilitaires", [])
    if not sizes or sorted(sizes) != sizes or min(sizes) <= 0:
        errors.append("volumes : utilitaires, des tailles positives et croissantes")
    if not 0 < table.get("marge", 0) < 1 or table.get("rythme", 0) <= 0:
        errors.append("volumes : marge entre 0 et 1, rythme positif")
    return errors
