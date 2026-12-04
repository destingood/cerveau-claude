#!/usr/bin/env python3
"""Calculs d'une micro-entreprise française : prélèvements sur le CA, impôt (versement libératoire ou barème),
seuils de TVA et de CA, somme à mettre de côté. Bibliothèque standard seule (Python 3.10 et plus).

Aucun taux n'est écrit ici : tous viennent de ../references/baremes.json, daté et sourcé. Si l'année en cours dépasse
celle des barèmes, le script le dit : il faut vérifier les nouvelles valeurs avant de s'y fier.

    python scripts/micro.py net --ca 50000 [--activite vente] [--vl] [--acre --creation 2026-09-01]
                                [--achats 20000] [--frais 3000]
    python scripts/micro.py impot --ca 50000 --autres 18000 [--parts 1] [--couple] [--rfr 21000]
    python scripts/micro.py seuils --ca 41000 --au 2026-09-30 [--ca-an-passe 60000]
    python scripts/micro.py provision --encaisse 1234,56 [--vl] [--acre --creation 2026-09-01]
    python scripts/micro.py baremes
Montants en euros ; virgule ou point acceptés. --json pour une sortie lisible par un programme.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

BAREMES = Path(__file__).resolve().parent.parent / "references" / "baremes.json"
ACTIVITES = ("vente", "services", "bnc")


def charger(chemin=BAREMES) -> dict:
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def montant(texte) -> float:
    """« 1 234,56 », « 1234.56 » ou « 1234 » → 1234.56 (espaces et insécables ignorés)."""
    t = str(texte).replace(" ", "").replace("\xa0", "").replace(" ", "").replace("€", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        raise argparse.ArgumentTypeError(f"montant illisible : {texte!r}") from None


def euros(x: float) -> str:
    """12345.6 → « 12 345,60 € »."""
    signe = "-" if x < 0 else ""
    entier, dec = f"{abs(x):.2f}".split(".")
    groupes = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    groupes.insert(0, entier)
    return f"{signe}{' '.join(groupes)},{dec} €"


def pct(x: float) -> str:
    return f"{x:g}".replace(".", ",") + " %"


def v(b: dict, *chemin):
    """Valeur d'un barème : {"valeur": …, "source": …} ou valeur brute."""
    x = b
    for c in chemin:
        x = x[c]
    return x["valeur"] if isinstance(x, dict) and "valeur" in x else x


def avertissement(b: dict, aujourd_hui=None) -> str:
    annee = (aujourd_hui or dt.date.today()).year
    if annee > int(b["annee"]):
        return (f"⚠ Barèmes de {b['annee']} (vérifiés le {b['verifie_le']}) : nous sommes en {annee}. Vérifie les "
                f"valeurs {annee} (references/regles.md, « Mettre à jour ») avant de t'y fier.")
    return ""


# ---------- Prélèvements sur le chiffre d'affaires ----------

def taux_acre(b: dict, creation) -> float:
    """Part du taux normal payée pendant l'ACRE, selon la date de création (début d'activité)."""
    if creation is None:
        raise ValueError("--acre demande --creation AAAA-MM-JJ (date de début d'activité)")
    for palier in sorted(v(b, "acre", "paliers"), key=lambda p: p["depuis"], reverse=True):
        if creation >= dt.date.fromisoformat(palier["depuis"]):
            return palier["part_du_taux"]
    return 1.0


def prelevements(b: dict, ca: float, activite="vente", vl=False, acre=False, creation=None) -> dict:
    """Ce que l'URSSAF prélève sur un CA encaissé : cotisations sociales, formation, chambre, impôt libératoire."""
    a = b["activites"][activite]
    cot = v(a, "cotisations")
    if acre:
        cot = cot * taux_acre(b, creation)
    lignes = [("Cotisations sociales", cot), ("Formation professionnelle (CFP)", v(a, "cfp")),
              ("Taxe pour frais de chambre", v(a, "chambre"))]
    if vl:
        lignes.append(("Versement libératoire de l'impôt", v(a, "versement_liberatoire")))
    detail = [{"poste": nom, "taux": round(t, 4), "montant": round(ca * t / 100, 2)} for nom, t in lignes]
    total = round(sum(d["montant"] for d in detail), 2)
    return {"ca": round(ca, 2), "activite": activite, "detail": detail, "total": total,
            "taux_total": round(sum(t for _, t in lignes), 4)}


# ---------- Impôt sur le revenu ----------

def impot_brut_par_part(b: dict, revenu_par_part: float) -> float:
    impot, bas = 0.0, 0.0
    for tranche in v(b, "impot", "tranches"):
        haut = tranche["jusqu_a"]
        haut = float("inf") if haut is None else haut
        if revenu_par_part > bas:
            impot += (min(revenu_par_part, haut) - bas) * tranche["taux"] / 100
        bas = haut
    return impot


def impot_foyer(b: dict, revenu: float, parts=1.0, couple=False, taux_effectif_sur=None) -> float:
    """Impôt au barème d'un foyer : quotient familial plafonné, puis décote. `taux_effectif_sur` : revenu qui supporte
    réellement le barème quand `revenu` comprend aussi des revenus au versement libératoire (taux effectif)."""
    revenu = max(0.0, revenu)
    base = 2.0 if couple else 1.0
    parts = max(parts, base)
    brut = parts * impot_brut_par_part(b, revenu / parts)
    plafond = v(b, "impot", "plafond_demi_part") * (parts - base) * 2
    brut = max(brut, base * impot_brut_par_part(b, revenu / base) - plafond)
    if taux_effectif_sur is not None and revenu > 0:
        brut = brut * max(0.0, taux_effectif_sur) / revenu
    d = v(b, "impot", "decote")
    forfait = d["couple"] if couple else d["seul"]
    decote = max(0.0, forfait - d["coefficient"] / 100 * brut) if brut < forfait / (d["coefficient"] / 100) else 0.0
    return round(max(0.0, brut - decote))


def revenu_micro_imposable(b: dict, ca: float, activite="vente") -> float:
    a = b["activites"][activite]
    abattement = min(ca, max(ca * v(a, "abattement") / 100, v(b, "abattement_minimum")))
    return round(ca - abattement, 2)


def plafond_rfr(b: dict, pour=None) -> tuple:
    """(année d'application du VL, plafond de revenu fiscal de référence par part) : la valeur de `pour`, sinon la
    dernière année connue."""
    x = v(b, "versement_liberatoire", "rfr_par_part")
    if not isinstance(x, dict):
        return str(pour or b["annee"]), x
    annee = str(pour) if pour else max(x)
    if annee not in x:
        raise ValueError(f"plafond du versement libératoire inconnu pour {annee} (connus : {', '.join(sorted(x))})")
    return annee, x[annee]


def comparer_impot(b: dict, ca: float, autres=0.0, parts=1.0, couple=False, activite="vente", rfr=None,
                   pour=None) -> dict:
    """Impôt du foyer avec la micro au barème, puis avec le versement libératoire (VL)."""
    micro = revenu_micro_imposable(b, ca, activite)
    bareme = impot_foyer(b, autres + micro, parts, couple)
    effectif = v(b, "versement_liberatoire", "taux_effectif")
    impot_autres = impot_foyer(b, autres + micro, parts, couple, taux_effectif_sur=autres) if effectif \
        else impot_foyer(b, autres, parts, couple)
    vl_montant = round(ca * v(b["activites"][activite], "versement_liberatoire") / 100)
    avec_vl = impot_autres + vl_montant
    annee_vl, par_part = plafond_rfr(b, pour)
    plafond = par_part * parts
    eligible = None if rfr is None else rfr <= plafond
    meilleur = "versement libératoire" if avec_vl < bareme else "barème"
    return {"revenu_micro_imposable": micro, "impot_bareme": bareme, "impot_autres_revenus_avec_vl": impot_autres,
            "versement_liberatoire": vl_montant, "impot_avec_vl": avec_vl, "ecart": abs(bareme - avec_vl),
            "le_moins_cher": meilleur if bareme != avec_vl else "égalité",
            "vl_pour": annee_vl, "plafond_rfr_pour_vl": round(plafond), "eligible_vl": eligible,
            "bareme_des_revenus": b.get("impot", {}).get("revenus")}


# ---------- Seuils ----------

def seuils(b: dict, ca: float, au: dt.date, activite="vente", ca_an_passe=None) -> dict:
    """Projection sur l'année au rythme actuel et position face à la franchise de TVA et au plafond micro."""
    debut = dt.date(au.year, 1, 1)
    jours_annee = (dt.date(au.year + 1, 1, 1) - debut).days
    jours = (au - debut).days + 1
    projection = ca / jours * jours_annee if jours > 0 else ca
    a = b["activites"][activite]
    res = {"ca": round(ca, 2), "au": au.isoformat(), "projection_annuelle": round(projection, 2), "alertes": []}
    for cle, nom, e in (("tva_franchise", "franchise de TVA", "e"), ("tva_franchise_majore", "seuil majoré de TVA", ""),
                        ("plafond_micro", "plafond de la micro-entreprise", "")):
        seuil = v(a, cle)
        reste = seuil - ca
        res[cle] = {"seuil": seuil, "reste": round(reste, 2)}
        if reste > 0 and projection > seuil and ca > 0:
            jour = debut + dt.timedelta(days=int(seuil / (ca / jours)))
            res[cle]["atteint_vers"] = jour.isoformat()
            res["alertes"].append(f"au rythme actuel, {nom} ({euros(seuil)}) atteint{e} vers le {jour:%d/%m/%Y}")
        elif reste <= 0:
            res["alertes"].append(f"{nom} ({euros(seuil)}) dépassé{e}")
    regles = b["regles_seuils"]
    if ca > v(a, "tva_franchise_majore"):
        res["alertes"].append(regles["majore_depasse"])
    elif ca > v(a, "tva_franchise") or projection > v(a, "tva_franchise"):
        res["alertes"].append(regles["base_depasse"])
    if ca_an_passe is not None and ca_an_passe > v(a, "tva_franchise"):
        res["alertes"].append(regles["an_passe_depasse"])
    if ca_an_passe is not None and ca_an_passe > v(a, "plafond_micro") and projection > v(a, "plafond_micro"):
        res["alertes"].append(regles["plafond_deux_ans"])
    return res


# ---------- Sorties ----------

def _date(texte):
    try:
        return dt.date.fromisoformat(texte)
    except ValueError:
        raise argparse.ArgumentTypeError(f"date attendue au format AAAA-MM-JJ : {texte!r}") from None


def main(argv=None, sortie=sys.stdout) -> int:
    p = argparse.ArgumentParser(prog="micro.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--activite", choices=ACTIVITES, default="vente")
    commun.add_argument("--json", action="store_true")
    commun.add_argument("--baremes", type=Path, default=BAREMES, help=argparse.SUPPRESS)
    urssaf = argparse.ArgumentParser(add_help=False)
    urssaf.add_argument("--vl", action="store_true", help="versement libératoire de l'impôt")
    urssaf.add_argument("--acre", action="store_true", help="ACRE en cours")
    urssaf.add_argument("--creation", type=_date, help="date de début d'activité (pour l'ACRE)")
    s = sub.add_parser("net", parents=[commun, urssaf], help="ce qui reste d'un CA après prélèvements et dépenses")
    s.add_argument("--ca", type=montant, required=True)
    s.add_argument("--achats", type=montant, default=0.0, help="marchandises achetées")
    s.add_argument("--frais", type=montant, default=0.0, help="autres dépenses (abonnements, frais de paiement…)")
    s = sub.add_parser("provision", parents=[commun, urssaf], help="somme à mettre de côté sur un encaissement")
    s.add_argument("--encaisse", type=montant, required=True)
    s = sub.add_parser("impot", parents=[commun], help="versement libératoire ou barème")
    s.add_argument("--ca", type=montant, required=True)
    s.add_argument("--autres", type=montant, default=0.0, help="revenu net imposable du foyer hors micro")
    s.add_argument("--parts", type=montant, default=1.0)
    s.add_argument("--couple", action="store_true", help="marié ou pacsé, imposition commune")
    s.add_argument("--rfr", type=montant, help="revenu fiscal de référence de l'avant-dernière année")
    s.add_argument("--pour", type=int, help="année au titre de laquelle le versement libératoire s'applique")
    s = sub.add_parser("seuils", parents=[commun], help="franchise de TVA et plafond de CA")
    s.add_argument("--ca", type=montant, required=True, help="CA encaissé depuis le 1er janvier")
    s.add_argument("--au", type=_date, default=dt.date.today(), help="date du CA cumulé (défaut : aujourd'hui)")
    s.add_argument("--ca-an-passe", type=montant)
    sub.add_parser("baremes", parents=[commun], help="les valeurs utilisées, leurs sources et leur date")
    a = p.parse_args(argv)
    b = charger(a.baremes)
    alerte = avertissement(b)

    def dire(texte=""):
        print(texte, file=sortie)

    if a.cmd in ("net", "provision"):
        try:
            res = prelevements(b, a.ca if a.cmd == "net" else a.encaisse, a.activite, a.vl, a.acre, a.creation)
        except ValueError as e:
            dire(f"✗ {e}")
            return 2
        if a.cmd == "net":
            res["achats"], res["frais"] = a.achats, a.frais
            res["reste"] = round(a.ca - res["total"] - a.achats - a.frais, 2)
    elif a.cmd == "impot":
        try:
            res = comparer_impot(b, a.ca, a.autres, a.parts, a.couple, a.activite, a.rfr, a.pour)
        except ValueError as e:
            dire(f"✗ {e}")
            return 2
    elif a.cmd == "seuils":
        res = seuils(b, a.ca, a.au, a.activite, a.ca_an_passe)
    else:
        res = b
    if a.json:
        if alerte:
            res = dict(res, avertissement=alerte)
        dire(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if alerte:
        dire(alerte)
    if a.cmd in ("net", "provision"):
        base = "CA encaissé" if a.cmd == "net" else "Encaissement"
        dire(f"{base} : {euros(res['ca'])} ({a.activite})")
        for d in res["detail"]:
            dire(f"  − {d['poste']} ({pct(d['taux'])}) : {euros(d['montant'])}")
        dire(f"  = prélevé par l'URSSAF : {euros(res['total'])} ({pct(res['taux_total'])})")
        if a.cmd == "net":
            if a.achats or a.frais:
                dire(f"  − achats : {euros(a.achats)} · − autres dépenses : {euros(a.frais)}")
            dire(f"Reste pour toi : {euros(res['reste'])}" + ("" if a.vl else " (avant impôt sur le revenu)"))
        else:
            dire(f"À mettre de côté : {euros(res['total'])}")
    elif a.cmd == "impot":
        dire(f"Revenu micro imposable (après abattement) : {euros(res['revenu_micro_imposable'])}")
        dire(f"Impôt du foyer, micro au barème : {euros(res['impot_bareme'])}")
        dire(f"Impôt du foyer avec versement libératoire : {euros(res['impot_avec_vl'])} "
             f"(dont versement libératoire {euros(res['versement_liberatoire'])})")
        dire(f"Le moins cher : {res['le_moins_cher']} (écart {euros(res['ecart'])} sur l'année)")
        cond = (f"pour opter au titre de {res['vl_pour']}, revenu fiscal de référence de {int(res['vl_pour']) - 2} "
                f"≤ {euros(res['plafond_rfr_pour_vl'])} pour {a.parts:g} part(s)")
        if res["eligible_vl"] is False:
            dire(f"✗ Versement libératoire impossible : il faut, {cond}")
        elif res["eligible_vl"] is None:
            dire(f"Condition du versement libératoire : {cond} (--rfr pour vérifier)")
        else:
            dire(f"✓ Condition remplie : {cond}")
        dire(f"Estimation au barème des revenus {res['bareme_des_revenus']}, sans crédits ni réductions d'impôt : à "
             f"confirmer avec le simulateur d'impots.gouv.fr.")
    elif a.cmd == "seuils":
        dire(f"CA au {dt.date.fromisoformat(res['au']):%d/%m/%Y} : {euros(res['ca'])} · "
             f"projection sur l'année : {euros(res['projection_annuelle'])}")
        for cle, nom in (("tva_franchise", "Franchise de TVA"), ("tva_franchise_majore", "Seuil majoré de TVA"),
                         ("plafond_micro", "Plafond micro")):
            r = res[cle]
            dire(f"  {nom} : {euros(r['seuil'])} · reste {euros(r['reste'])}"
                 + (f" · atteint vers le {dt.date.fromisoformat(r['atteint_vers']):%d/%m/%Y}" if "atteint_vers" in r
                    else ""))
        for al in res["alertes"]:
            dire(f"⚠ {al}")
        if not res["alertes"]:
            dire("✓ aucun seuil en vue au rythme actuel")
    else:
        dire(f"Barèmes {b['annee']}, vérifiés le {b['verifie_le']} : détail et sources dans references/regles.md")
        for nom, act in b["activites"].items():
            dire(f"  {nom} : cotisations {pct(v(act, 'cotisations'))} · CFP {pct(v(act, 'cfp'))} · chambre "
                 f"{pct(v(act, 'chambre'))} · VL {pct(v(act, 'versement_liberatoire'))} · abattement "
                 f"{pct(v(act, 'abattement'))} · franchise TVA {euros(v(act, 'tva_franchise'))} · plafond "
                 f"{euros(v(act, 'plafond_micro'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
