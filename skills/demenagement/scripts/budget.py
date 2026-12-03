"""Déménagement, l'argent : le budget prévu et réel (`budget.csv`), qui doit combien à qui, et les aides possibles
(`aides.csv`), posées en questions, jamais promises. Appelé par demenagement.py, qui lui passe ses fonctions (`core`).
Bibliothèque standard, aucun réseau. Les montants viennent des devis, des factures et des relevés de l'utilisateur ;
le script additionne, compare et partage, au centime, sans jamais estimer un prix."""
import json
import re
import unicodedata

import demarches
from logistique import money, num, words, yes

COLS = ["id", "poste", "categorie", "prevu", "reel", "paye_par", "pro", "justificatif", "note"]
GIFT = "offert"  # payé par un proche, sans rien à rendre : compté dans le coût, pas dans les soldes


def who(name) -> str:
    """Un prénom comparé sans accents ni majuscules (pas comme un objet : « A » ou « Lou » restent entiers)."""
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(w for w in re.split(r"[^a-z0-9]+", s) if w)


def cents(text):
    v = num(text)
    return None if v is None else round(v * 100)


def eur(c) -> str:
    return money(c / 100)


def income(row) -> bool:
    return "".join(words(row.get("categorie"))).startswith("rentree")


# ------------------------------------------------------------------------------------------ postes
def template(core, sit) -> list:
    on = core.flags(sit)
    return [p for p in demarches.load(core, "budget.json")["postes"]
            if set(p.get("si", ())) <= on and not set(p.get("sauf", ())) & on]


def merge(core, sit, old) -> list:
    """Les postes de la situation, puis les lignes de l'utilisateur. Une ligne déjà là est gardée telle quelle ; un poste
    qui ne vaut plus s'en va s'il est vide, reste s'il porte un montant."""
    every = {p["id"] for p in demarches.load(core, "budget.json")["postes"]}
    new = template(core, sit)
    before = {r["id"]: r for r in old if r.get("id")}
    out = [before.get(p["id"]) or {"id": p["id"], "poste": p["poste"], "categorie": p["categorie"],
                                   "pro": "oui" if p.get("pro") else ""} for p in new]
    taken = {p["id"] for p in new}
    for r in old:
        rid = r.get("id", "")
        if rid in taken or (rid in every and not (r.get("prevu") or r.get("reel"))):
            continue
        if r.get("poste") or r.get("prevu") or r.get("reel"):
            out.append(r)
    overlap = (sit["cles_sortie"] - sit["cles_entree"]).days
    for r in out:
        if r.get("id") == "double-loyer" and not r.get("note") and overlap > 0:
            r["note"] = (f"{overlap} jours où les deux logements se paient : du {core.fr(sit['cles_entree'])} au "
                         f"{core.fr(sit['cles_sortie'])}")
    return out


# ------------------------------------------------------------------------------------------ parts et soldes
def parse_parts(core, text) -> dict:
    """« Camille 60, Sam 40 » (ou « Camille:60 ») → {"Camille": 60.0, "Sam": 40.0} ; la somme fait 100."""
    out = {}
    for item in re.split(r",(?!\d)|;", str(text)):  # « 33,33, B » : la virgule suivie d'un chiffre est décimale
        m = re.fullmatch(r"\s*(.+?)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*%?\s*", item)
        if not m:
            raise core.Usage(f"--parts : « {item.strip()} » illisible (attendu : \"Camille 50, Sam 50\")")
        name = m.group(1).strip()
        if who(name) in {who(n) for n in out} or who(name) == GIFT:
            raise core.Usage(f"--parts : « {name} » en double ou réservé")
        out[name] = float(m.group(2).replace(",", "."))
    if abs(sum(out.values()) - 100) > 0.01:
        raise core.Usage(f"--parts : les parts font {sum(out.values()):g} %, pas 100 %")
    return out


def shares(total, parts) -> dict:
    """Le total (en centimes) réparti selon les parts ; les centimes qui restent vont aux plus grosses parts."""
    exact = {n: total * p / 100 for n, p in parts.items()}
    base = {n: int(v // 1) for n, v in exact.items()}
    left = total - sum(base.values())
    for n in sorted(parts, key=lambda n: (-(exact[n] - base[n]), -parts[n], n))[:left]:
        base[n] += 1
    return base


def settle_up(rows, parts) -> dict:
    """Ce que chacun a payé (hors activité, hors « offert »), sa part, et les virements qui équilibrent les comptes."""
    names = {who(n): n for n in parts}
    paid, unknown, strangers, total = dict.fromkeys(parts, 0), [], [], 0
    for r in rows:
        c = cents(r.get("reel"))
        if c is None or yes(r.get("pro")):
            continue
        payer = who(r.get("paye_par"))
        if not payer:
            unknown.append(r)
            continue
        if payer == GIFT:
            continue
        if payer not in names:
            strangers.append(r)
            continue
        c = -c if income(r) else c
        paid[names[payer]] += c
        total += c
    due = shares(total, parts)
    balance = {n: paid[n] - due[n] for n in parts}
    debt = sorted([[n, -b] for n, b in balance.items() if b < 0], key=lambda x: (-x[1], x[0]))
    cred = sorted([[n, b] for n, b in balance.items() if b > 0], key=lambda x: (-x[1], x[0]))
    moves = []
    while debt and cred:
        amount = min(debt[0][1], cred[0][1])
        moves.append({"de": debt[0][0], "a": cred[0][0], "centimes": amount})
        debt[0][1] -= amount
        cred[0][1] -= amount
        debt = [d for d in debt if d[1]]
        cred = [c for c in cred if c[1]]
    return {"paye": paid, "part": due, "total": total, "virements": moves, "sans_payeur": unknown,
            "hors_parts": strangers}


def save_parts(core, folder, parts) -> None:
    path = folder / "situation.json"
    sit = json.loads(path.read_text(encoding="utf-8"))
    sit["parts"] = parts
    path.write_text(json.dumps(sit, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------------------------ budget
def totals(rows) -> dict:
    out = {k: {"prevu": 0, "reel": 0, "reste": 0} for k in ("perso", "pro")}
    out["rentrees"], out["ecarts"], out["illisibles"] = 0, [], []
    for r in rows:
        p, c = cents(r.get("prevu")), cents(r.get("reel"))
        for key in ("prevu", "reel"):
            if r.get(key) and cents(r[key]) is None:
                out["illisibles"].append(f"{r.get('poste') or '?'} ({key} : « {r[key]} »)")
        sign = -1 if income(r) else 1
        side = out["pro" if yes(r.get("pro")) else "perso"]
        side["prevu"] += sign * (p or 0)
        side["reel"] += sign * (c or 0)
        if income(r):
            out["rentrees"] += c or 0
        elif p is not None and c is None:
            side["reste"] += p
        if p is not None and c is not None and p != c and not income(r):
            out["ecarts"].append({"poste": r.get("poste", ""), "prevu": p, "reel": c, "ecart": c - p})
    out["ecarts"].sort(key=lambda e: (-e["ecart"], e["poste"]))
    return out


def received_aid(folder) -> int:
    return sum(cents(r.get("montant")) or 0 for r in demarches.read_csv(folder / "aides.csv"))


def cmd_budget(core, folder, opts, today, as_json) -> int:
    sit = demarches.saved_situation(core, folder)
    if opts.get("parts"):
        sit["parts"] = parse_parts(core, opts["parts"])
        save_parts(core, folder, sit["parts"])
    path = folder / "budget.csv"
    rows = merge(core, sit, demarches.read_csv(path))
    demarches.write_csv(path, COLS, rows)
    t, aid = totals(rows), received_aid(folder)
    me, pro = t["perso"], t["pro"]
    lines = [f"Budget : {path} ({len(rows)} postes ; montants à écrire en euros, depuis les devis et les factures).",
             f"Prévu : {eur(me['prevu'])} · payé : {eur(me['reel'])} · prévu pas encore payé : {eur(me['reste'])}"
             + (f" · aides reçues : {eur(aid)} (aides.csv)" if aid else "") + "."]
    if pro["prevu"] or pro["reel"]:
        lines.append(f"Activité, à part et jamais partagée : prévu {eur(pro['prevu'])}, payé {eur(pro['reel'])}.")
    over = [e for e in t["ecarts"] if e["ecart"] > 0]
    under = [e for e in t["ecarts"] if e["ecart"] < 0]
    if over:
        lines.append("Plus cher que prévu : " + " ; ".join(f"{e['poste']} +{eur(e['ecart'])}" for e in over))
    if under:
        lines.append("Moins cher que prévu : " + " ; ".join(f"{e['poste']} {eur(e['ecart'])}" for e in under))
    if t["illisibles"]:
        lines.append("✗ Montants illisibles : " + " ; ".join(t["illisibles"]))
    parts, people = sit.get("parts"), int(sit.get("personnes") or 1)
    settled = None
    if parts:
        settled = settle_up(rows, parts)
        lines.append("\nQui doit quoi (parts : " +", ".join(f"{n} {p:g} %" for n, p in parts.items())
                     + f" ; dépenses partagées payées : {eur(settled['total'])}) :")
        lines += [f"- {m['de']} doit {eur(m['centimes'])} à {m['a']}" for m in settled["virements"]] or [
            "- Les comptes sont équilibrés."]
        if settled["sans_payeur"]:
            lines.append(f"✗ Payé par qui ? ({len(settled['sans_payeur'])}) : "
                         + ", ".join(r.get("poste") or "?" for r in settled["sans_payeur"]) + " — hors du calcul.")
        if settled["hors_parts"]:
            lines.append("✗ Payeur absent des parts : " + ", ".join(f"{r.get('poste')} ({r.get('paye_par')})"
                                                                  for r in settled["hors_parts"])
                         + f" — ajoute-le à --parts, ou écris « {GIFT} » pour un cadeau d'un proche.")
    elif people > 1:
        lines.append(f"\nVous êtes {people} : pour savoir qui doit quoi, donne les parts une fois, "
                     "--parts \"Prénom 50, Prénom 50\" ; puis écris qui a payé chaque ligne (paye_par).")
    lines.append(f"paye_par « {GIFT} » : payé par un proche, sans rien à rendre. pro = oui : dépense de l'activité. "
                 "justificatif : le nom du reçu, rangé avec la skill factures-recus.")
    core.emit(as_json, {"fichier": str(path), "postes": len(rows), "perso": me, "pro": pro, "rentrees": t["rentrees"],
                        "aides_recues": aid, "ecarts": t["ecarts"], "illisibles": t["illisibles"],
                        "parts": parts, "soldes": settled and {k: v for k, v in settled.items()
                                                                 if k not in ("sans_payeur", "hors_parts")},
                        "sans_payeur": [r.get("poste") for r in (settled or {}).get("sans_payeur", [])],
                        "hors_parts": [r.get("poste") for r in (settled or {}).get("hors_parts", [])]}, lines)
    return 1 if t["illisibles"] else 0


# ------------------------------------------------------------------------------------------ aides
AID_COLS = ["id", "aide", "organisme", "statut", "quand", "limite", "demande_le", "reponse", "montant", "source", "lu",
            "note"]
KEEP = ("demande_le", "reponse", "montant", "note")  # ce que l'utilisateur écrit
QUESTIONS = {"moins_30": "As-tu moins de 30 ans ?", "salarie": "Es-tu salarié du secteur privé ?",
             "alternant": "Es-tu en alternance (apprentissage ou contrat de professionnalisation) ?",
             "sans_emploi_stable": "Es-tu en recherche d'emploi, ou en emploi non permanent (CDD, vacataire, "
                                   "contractuel) ?",
             "difficultes": "As-tu du mal à payer les frais d'installation (dépôt, 1er loyer, déménagement) ?",
             "cheque_energie": "Reçois-tu le chèque énergie ?"}


def sort_aids(core, sit, table) -> tuple:
    """(possibles, à vérifier avec leurs questions, écartées). Une condition de situation fausse écarte l'aide ; une
    condition d'éligibilité pas encore dite (âge, emploi) devient une question, jamais un oui."""
    on, possible, ask, out = core.flags(sit), [], [], []
    for t in [t for t in table["taches"] if t.get("categorie") == "aides"]:
        missing = set(t.get("si", ())) - on
        if set(t.get("sauf", ())) & on or missing - set(core.ELIGIBILITY) or any(sit.get(f) is False for f in missing):
            out.append(t)
            continue
        questions = sorted(missing)
        any_of = core.groups(t)
        if any_of and not any(set(g) <= on for g in any_of):
            # un groupe reste ouvert si aucune de ses conditions n'est fausse : seules l'âge, l'emploi… se demandent
            open_ = [g for g in any_of if not any(sit.get(f) is False or (f not in on and f not in core.ELIGIBILITY)
                                                  for f in g)]
            if not open_:
                out.append(t)
                continue
            questions += [f for f in dict.fromkeys(f for g in open_ for f in g) if f not in on and f not in questions]
        (ask if questions else possible).append((t, questions))
    return possible, ask, out


def aid_dates(core, sit, t) -> tuple:
    base = {"J": sit["date"], "entree": sit["cles_entree"], "sortie": sit["cles_sortie"]}[t["repere"]]
    limit = core.shift(base, t["limite"]) if t.get("limite") else None
    advised = core.shift(base, t["conseille"])
    return (min(advised, limit) if limit else advised), limit


def cmd_aides(core, folder, opts, today, as_json) -> int:
    sit = demarches.saved_situation(core, folder)
    table = core.load_table()
    possible, ask, out = sort_aids(core, sit, table)
    path = folder / "aides.csv"
    before = {r["id"]: r for r in demarches.read_csv(path) if r.get("id")}
    rows = []
    for status, group in (("possible", possible), ("à vérifier", ask)):
        for t, _ in group:
            advised, limit = aid_dates(core, sit, t)
            prev = before.pop(t["id"], {})
            rows.append(dict({"id": t["id"], "aide": t["titre"], "organisme": t.get("organisme", ""), "statut": status,
                              "quand": core.fr(advised), "limite": core.fr(limit),
                              "source": table["sources"].get(t.get("source", ""), ""),
                              "lu": core.fr(core.read_date(t.get("lu", "")))},
                             **{k: prev.get(k, "") for k in KEEP}))
    rows += [dict(r, statut="écartée") for r in before.values() if r.get("demande_le") or r.get("montant")]
    demarches.write_csv(path, AID_COLS, rows)
    lines = [f"Aides : {path} — {len(possible)} possible" + ("s" if len(possible) > 1 else "")
             + f", {len(ask)} à vérifier, {len(out)} écartée" + ("s" if len(out) > 1 else "") + " par ta situation."]
    if possible:
        lines.append("\nPossibles, et dans le plan avec leur date (l'organisme décide, d'après ses conditions) :")
        for t, _ in possible:
            advised, limit = aid_dates(core, sit, t)
            lines.append(f"- {t['titre']} — {t.get('organisme', '')} ; " + (f"au plus tard le {core.fr(limit)}"
                                                                           if limit else f"vers le {core.fr(advised)}")
                         + (f". {t['note']}" if t.get("note") else ""))
    if ask:
        lines.append("\nÀ vérifier : réponds, puis relance « plan » et « aides » :")
        for t, qs in ask:
            lines.append(f"- {t['titre']} — " + " ".join(f"{QUESTIONS[q]} (--{q.replace('_', '-')} ou "
                                                          f"--non-{q.replace('_', '-')})" for q in qs))
    if not possible and not ask:
        lines.append("Aucune aide de la table ne correspond à ta situation telle qu'elle est décrite.")
    lines.append("Une aide n'est jamais acquise : chaque ligne cite la fiche officielle lue ; le montant reçu se note "
                 "dans aides.csv (colonne montant) et apparaît dans le budget.")
    core.emit(as_json, {"fichier": str(path), "possibles": [t["id"] for t, _ in possible],
                        "a_verifier": {t["id"]: qs for t, qs in ask}, "ecartees": [t["id"] for t in out]}, lines)
    return 0
