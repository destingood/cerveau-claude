"""Skills perso de l'utilisateur, importées dans claude.ai (dossier skills-perso/, étape 39 du plan, Bloc I).

finance-micro-entreprise :
- en-tête conforme à claude.ai (nom = dossier, description de 200 caractères au plus) et fichiers cités présents ;
- calculateur scripts/micro.py, sur un barème d'essai (indépendant des valeurs de l'année) : prélèvements sur le CA,
  ACRE selon la date de création, abattement et son minimum, barème par tranches, quotient familial plafonné, décote,
  taux effectif du versement libératoire, comparaison versement libératoire ou barème, condition de revenu fiscal,
  projection des seuils, avertissement quand l'année des barèmes est passée, montants à la française ;
- les vraies valeurs (references/baremes.json) : chaque valeur a sa source, et elles sont identiques à celles de la
  skill ecommerce du cerveau (modules 02 et 09), pour que les deux soient mises à jour ensemble ;
- emballer.py fait un .zip avec le dossier de la skill à la racine, sans cache.

cerveau-ecommerce (audit du contexte, 09/12) : pas de source ici ; sa version claude.ai est fabriquée à partir de la skill ecommerce
du plugin, qui fait foi — corps = version autonome, modules et outils hors ligne identiques au plugin, chacun
cité, description courte qui renvoie au plugin dans Claude Code.

Lancement : python tests/test_skills_perso.py   (sortie : « N vérifications OK, M échec(s) »)"""
import copy
import datetime as dt
import io
import json
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
PERSO = CODE / "skills-perso"
SKILL = PERSO / "finance-micro-entreprise"
TMP = Path(tempfile.mkdtemp(prefix="cerveau-skills-perso-test-")).resolve()
OK, FAIL = [], []
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(PERSO))
sys.dont_write_bytecode = True
import micro  # noqa: E402
import emballer  # noqa: E402


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-900:]}" if detail else ""))


def val(x, s=None):
    return {"valeur": x, "source": s or "essai"}


ESSAI = {  # barème d'essai : des nombres ronds, pour vérifier les calculs à la main
    "annee": "2026", "verifie_le": "2026-12-04", "abattement_minimum": val(305),
    "activites": {"vente": {"cotisations": val(12.3), "cfp": val(0.1), "chambre": val(0.015),
                            "versement_liberatoire": val(1), "abattement": val(71), "tva_franchise": val(85000),
                            "tva_franchise_majore": val(93500), "plafond_micro": val(203100)},
                  "services": {"cotisations": val(21.2), "cfp": val(0.2), "chambre": val(0.044),
                               "versement_liberatoire": val(1.7), "abattement": val(50), "tva_franchise": val(37500),
                               "tva_franchise_majore": val(41250), "plafond_micro": val(83600)},
                  "bnc": {"cotisations": val(25.6), "cfp": val(0.2), "chambre": val(0),
                          "versement_liberatoire": val(2.2), "abattement": val(34), "tva_franchise": val(37500),
                          "tva_franchise_majore": val(41250), "plafond_micro": val(83600)}},
    "acre": {"paliers": val([{"depuis": "2020-01-01", "part_du_taux": 0.5},
                             {"depuis": "2026-07-01", "part_du_taux": 0.75}])},
    "impot": {"tranches": val([{"jusqu_a": 10000, "taux": 0}, {"jusqu_a": 20000, "taux": 10},
                               {"jusqu_a": None, "taux": 20}]),
              "plafond_demi_part": val(1000), "decote": val({"seul": 500, "couple": 800, "coefficient": 50})},
    "versement_liberatoire": {"rfr_par_part": val({"2026": 24000, "2027": 25000}), "taux_effectif": val(True)},
    "regles_seuils": {"base_depasse": "BASE", "majore_depasse": "MAJORE", "an_passe_depasse": "ANPASSE",
                      "plafond_deux_ans": "DEUXANS"},
}


def lancer(*args, baremes=None):
    chemin = TMP / "essai.json"
    chemin.write_text(json.dumps(baremes or ESSAI), encoding="utf-8")
    out = io.StringIO()
    code = micro.main([*map(str, args), "--baremes", str(chemin)], sortie=out)
    return code, out.getvalue()


# ---------- En-tête et fichiers ----------
texte = (SKILL / "SKILL.md").read_text(encoding="utf-8")
entete = re.match(r"---\n(.*?)\n---\n", texte, re.S)
check(entete is not None, "SKILL.md commence par un en-tête YAML")
nom = re.search(r"^name:\s*(\S+)\s*$", entete.group(1), re.M).group(1) if entete else ""
desc = re.search(r'^description:\s*"(.*)"\s*$', entete.group(1), re.M) if entete else None
check(nom == SKILL.name and len(nom) <= 64 and re.fullmatch(r"[a-z0-9-]+", nom), "nom = dossier, minuscules et tirets",
      nom)
check(desc is not None and 50 <= len(desc.group(1)) <= 200, "description de 200 caractères au plus (claude.ai)",
      desc and len(desc.group(1)))
check(desc is not None and "Pas pour" in desc.group(1), "la description dit aussi quand ne pas l'utiliser")
for lien in sorted(set(re.findall(r"\]\(([^)#]+)\)", texte)) | set(re.findall(r"`(scripts/[\w.]+|references/[\w.]+)`",
                                                                                texte))):
    check((SKILL / lien).exists(), f"fichier cité présent : {lien}")
for p in SKILL.rglob("*"):
    if p.is_file() and p.suffix in (".md", ".py", ".json"):
        n = len(p.read_text(encoding="utf-8").splitlines())
        check(n <= 1000, f"{p.name} : {n} lignes (1 000 au plus)")

# ---------- Calculs sur le barème d'essai ----------
B = ESSAI
r = micro.prelevements(B, 10000, "vente")
check([d["montant"] for d in r["detail"]] == [1230.0, 10.0, 1.5] and r["total"] == 1241.5,
      "vente : cotisations, formation, chambre sur le CA", r)
r = micro.prelevements(B, 10000, "vente", vl=True)
check(r["total"] == 1341.5 and r["detail"][-1]["montant"] == 100.0, "versement libératoire ajouté au prélèvement", r)
r = micro.prelevements(B, 10000, "vente", acre=True, creation=dt.date(2026, 9, 1))
check(r["detail"][0]["montant"] == 922.5, "ACRE : 75 % du taux pour une création depuis le palier de 2026", r)
r = micro.prelevements(B, 10000, "vente", acre=True, creation=dt.date(2026, 3, 1))
check(r["detail"][0]["montant"] == 615.0, "ACRE : 50 % du taux pour une création avant ce palier", r)
try:
    micro.prelevements(B, 10000, "vente", acre=True)
    check(False, "ACRE sans date de création : refusé")
except ValueError:
    check(True, "ACRE sans date de création : refusé")

check(micro.revenu_micro_imposable(B, 50000) == 14500, "abattement de 71 % en vente")
check(micro.revenu_micro_imposable(B, 1000) == 290, "abattement minimum de 305 €")
check(micro.revenu_micro_imposable(B, 300) == 0, "abattement jamais plus grand que le CA")
check(micro.revenu_micro_imposable(B, 10000, "bnc") == 6600, "abattement de 34 % en BNC")

check(micro.impot_foyer(B, 30000) == 3000, "barème par tranches")
check(micro.impot_foyer(B, 15000) == 250, "décote d'un célibataire")
check(micro.impot_foyer(B, 30000, parts=1.5) == 2000, "quotient familial plafonné")
check(micro.impot_foyer(B, 30000, parts=2, couple=True) == 700, "couple : deux parts et décote du couple")
check(micro.impot_foyer(B, 30000, taux_effectif_sur=15000) == 1500, "taux effectif sur les autres revenus")
check(micro.impot_foyer(B, 0) == 0 and micro.impot_foyer(B, 5000) == 0, "foyer non imposable : 0")

r = micro.comparer_impot(B, 50000, autres=0)
check(r["impot_bareme"] == 175 and r["impot_avec_vl"] == 500 and r["le_moins_cher"] == "barème",
      "foyer peu imposé : le barème coûte moins que le versement libératoire", r)
r = micro.comparer_impot(B, 50000, autres=20000, rfr=24000)
check(r["impot_bareme"] == 3900 and r["impot_avec_vl"] == 2761 and r["le_moins_cher"] == "versement libératoire"
      and r["ecart"] == 1139 and r["eligible_vl"] is True, "foyer imposé : le versement libératoire gagne", r)
sans_effectif = copy.deepcopy(B)
sans_effectif["versement_liberatoire"]["taux_effectif"] = val(False)
r = micro.comparer_impot(sans_effectif, 50000, autres=20000)
check(r["impot_autres_revenus_avec_vl"] == 1000, "sans taux effectif : impôt des seuls autres revenus", r)
r = micro.comparer_impot(B, 50000, autres=20000, parts=2, couple=True, rfr=60000)
check(r["eligible_vl"] is False and r["plafond_rfr_pour_vl"] == 50000 and r["vl_pour"] == "2027",
      "condition de revenu fiscal par part, dernière année connue par défaut", r)
r = micro.comparer_impot(B, 50000, autres=20000, rfr=24500, pour=2026)
check(r["eligible_vl"] is False and r["plafond_rfr_pour_vl"] == 24000, "condition de revenu de l'année demandée", r)
try:
    micro.comparer_impot(B, 50000, pour=2031)
    check(False, "année du versement libératoire inconnue : refusée")
except ValueError:
    check(True, "année du versement libératoire inconnue : refusée")

r = micro.seuils(B, 42500, dt.date(2026, 7, 1))
check(r["projection_annuelle"] == round(42500 / 182 * 365, 2) and r["tva_franchise"]["atteint_vers"] == "2026-12-31"
      and "BASE" in r["alertes"] and "MAJORE" not in r["alertes"], "seuils : projection et date de la franchise", r)
r = micro.seuils(B, 95000, dt.date(2026, 10, 1), ca_an_passe=90000)
check({"MAJORE", "ANPASSE"} <= set(r["alertes"]) and r["tva_franchise_majore"]["reste"] < 0,
      "seuil majoré dépassé et franchise perdue par l'an passé", r)
r = micro.seuils(B, 10000, dt.date(2026, 6, 30))
check(not r["alertes"], "loin des seuils : aucune alerte", r)
r = micro.seuils(B, 160000, dt.date(2026, 9, 30), ca_an_passe=210000)
check("DEUXANS" in r["alertes"], "plafond dépassé deux ans de suite : sortie du régime annoncée", r)

check(micro.avertissement(B, dt.date(2027, 1, 2)).startswith("⚠")
      and micro.avertissement(B, dt.date(2026, 12, 4)) == "",
      "barèmes d'une année passée : avertissement")
check(micro.montant("1 234,56") == 1234.56 and micro.montant("1 000") == 1000 and micro.montant("12.5") == 12.5,
      "montants à la française")
check(micro.euros(12345.6) == "12 345,60 €" and micro.euros(-5) == "-5,00 €", "montants affichés à la française")

code, out = lancer("net", "--ca", "1 000", "--achats", "300", "--frais", "50")
check(code == 0 and "Reste pour toi : 525,85 €" in out, "commande net", out)
code, out = lancer("provision", "--encaisse", "200", "--vl")
check(code == 0 and "À mettre de côté : 26,83 €" in out, "commande provision", out)
code, out = lancer("net", "--ca", "1000", "--acre")
check(code == 2 and "--creation" in out, "commande net : ACRE sans date refusée proprement", out)
code, out = lancer("impot", "--ca", "50000", "--autres", "20000", "--rfr", "24000")
check(code == 0 and "Le moins cher : versement libératoire" in out and "simulateur" in out
      and "✓ Condition remplie" in out and "de 2025 ≤ 25 000,00 €" in out, "commande impot", out)
code, out = lancer("impot", "--ca", "50000", "--pour", "2031")
check(code == 2 and "inconnu pour 2031" in out, "commande impot : année inconnue refusée proprement", out)
code, out = lancer("seuils", "--ca", "42500", "--au", "2026-07-01")
check(code == 0 and "31/12/2026" in out, "commande seuils", out)
code, out = lancer("seuils", "--ca", "42500", "--au", "2026-07-01", "--json")
check(code == 0 and json.loads(out)["tva_franchise"]["atteint_vers"] == "2026-12-31", "sortie JSON", out)

# ---------- Les vraies valeurs ----------
reel = micro.charger()


def sans_source(x, chemin="") -> list:
    """Les valeurs sans source : chaque {"valeur": …} doit avoir une "source" qui cite un article ou une adresse."""
    manque = []
    if isinstance(x, dict):
        if "valeur" in x:
            s = str(x.get("source", ""))
            if not re.search(r"https?://|art\.|article", s, re.I):
                manque.append(chemin)
        else:
            for k, y in x.items():
                manque += sans_source(y, f"{chemin}.{k}")
    return manque


check(not sans_source(reel), "chaque valeur a sa source (article ou adresse)", sans_source(reel))
check(re.fullmatch(r"\d{4}-\d{2}-\d{2}", reel["verifie_le"]) and reel["annee"] == reel["verifie_le"][:4],
      "barèmes datés", reel.get("verifie_le"))
tr = micro.v(reel, "impot", "tranches")
check(tr[0]["taux"] == 0 and tr[-1]["jusqu_a"] is None and all(a["jusqu_a"] < b["jusqu_a"] for a, b in
                                                                 zip(tr, tr[1:-1])), "tranches du barème en ordre", tr)

eco02 = (CODE / "skills/ecommerce/references/02-offre-prix-marges.md").read_text(encoding="utf-8")
eco09 = (CODE / "skills/ecommerce/references/09-pilotage-gestion.md").read_text(encoding="utf-8")


def fr(x) -> str:
    """12.3 → « 12,3 » ; 85000 → « 85 000 »."""
    if float(x).is_integer() and x >= 1000:
        return f"{int(x):,}".replace(",", " ")
    return f"{x:g}".replace(".", ",")


vente = reel["activites"]["vente"]
for cle, texte_eco, ou in (("cotisations", eco02, "02"), ("cfp", eco02, "02"), ("chambre", eco02, "02"),
                           ("tva_franchise", eco02, "02"), ("tva_franchise_majore", eco02, "02"),
                           ("plafond_micro", eco09, "09")):
    x = micro.v(vente, cle)
    attendu = fr(x) + (" €" if x >= 1000 else " %")
    check(attendu in texte_eco, f"vente, {cle} = {attendu}, comme la skill ecommerce (module {ou})")
for act, cle in (("services", "cotisations"), ("bnc", "cotisations"), ("services", "plafond_micro"),
                 ("services", "tva_franchise")):
    x = micro.v(reel["activites"][act], cle)
    attendu = fr(x) + (" €" if x >= 1000 else " %")
    check(attendu in eco02 + eco09, f"{act}, {cle} = {attendu}, comme la skill ecommerce")
vls = [fr(micro.v(reel["activites"][a], "versement_liberatoire")) for a in ("vente", "services", "bnc")]
check(f"{vls[0]} % (vente), {vls[1]} % (services BIC), {vls[2]} % (BNC)" in eco09,
      "versement libératoire identique à la skill ecommerce (module 09)", vls)
code, out = lancer("baremes", baremes=reel)
check(code == 0 and "vente : cotisations" in out, "commande baremes sur les vraies valeurs", out)

# ---------- Archive pour claude.ai ----------
cache = SKILL / "scripts" / "__pycache__"
cache.mkdir(exist_ok=True)
(cache / "x.pyc").write_bytes(b"0")
archive = emballer.emballer(SKILL, TMP / "zip")
noms = zipfile.ZipFile(archive).namelist()
check(archive.name == f"{nom}.zip" and f"{nom}/SKILL.md" in noms and all(n.startswith(f"{nom}/") for n in noms),
      "archive : le dossier de la skill à la racine", noms)
check(not any("__pycache__" in n or n.endswith(".pyc") for n in noms), "archive sans cache", noms)
check(f"{nom}/scripts/micro.py" in noms and f"{nom}/references/baremes.json" in noms, "archive complète", noms)
shutil.rmtree(cache, ignore_errors=True)

# ---------- cerveau-ecommerce : fabriquée à partir de la skill du plugin, qui fait foi (audit du 09/12) ----------
ECO = CODE / "skills" / "ecommerce"
check(not (PERSO / "cerveau-ecommerce").exists(), "cerveau-ecommerce n'a pas de copie à part dans skills-perso/")
archive = emballer.emballer_nom("cerveau-ecommerce", TMP / "zip-eco")
z = zipfile.ZipFile(archive)
noms = z.namelist()
check(archive.name == "cerveau-ecommerce.zip" and all(n.startswith("cerveau-ecommerce/") for n in noms),
      "cerveau-ecommerce : le dossier de la skill à la racine de l'archive", noms[:5])
md = z.read("cerveau-ecommerce/SKILL.md").decode("utf-8")
check("\r" not in md, "cerveau-ecommerce : SKILL.md en fins de ligne Unix, même fabriquée sous Windows",
      md[:80].encode("unicode_escape"))
entete = re.match(r"^---\n(.*?)\n---\n", md, re.S)
check(entete is not None and re.search(r"^name: cerveau-ecommerce$", entete.group(1), re.M) is not None,
      "cerveau-ecommerce : nom claude.ai gardé (l'import remplace l'ancienne version)", md[:200])
desc = re.search(r'^description:\s*"(.*)"\s*$', entete.group(1), re.M) if entete else None
check(desc is not None and 50 <= len(desc.group(1)) <= 200 and "Pas pour" in desc.group(1),
      "cerveau-ecommerce : description de 200 caractères au plus, qui dit quand ne pas l'utiliser",
      desc.group(1) if desc else md[:300])
check(desc is not None and "cerveau:ecommerce" in desc.group(1),
      "cerveau-ecommerce : la description renvoie au plugin dans Claude Code (pas deux skills sur la même demande)")
maitre = (ECO / "assets" / "prompt-maitre.md").read_text(encoding="utf-8")
corps = maitre.split("\n---\n", 1)[1].strip()
check(corps in md, "cerveau-ecommerce : le corps est la version autonome du plugin, mot pour mot")
check("cerveau-ecommerce/assets/prompt-maitre.md" not in noms, "cerveau-ecommerce : la version autonome pas en double")
recopies = [p for d in ("references", "assets") for p in sorted((ECO / d).glob("*.md")) if p.name != "prompt-maitre.md"]
recopies += [ECO / "scripts" / s for s in emballer.DEPUIS_PLUGIN["cerveau-ecommerce"]["scripts"]]
for p in recopies:
    rel = p.relative_to(ECO).as_posix()
    n = f"cerveau-ecommerce/{rel}"
    check(n in noms and z.read(n) == p.read_bytes(), f"cerveau-ecommerce : {rel} identique au plugin")
    check(f"`{rel}`" in md, f"cerveau-ecommerce : {rel} cité dans la table des modules")
cites = set(re.findall(r"`((?:references|assets|scripts)/[\w.-]+)`", md))
check(cites and all(f"cerveau-ecommerce/{c}" in noms for c in cites), "cerveau-ecommerce : chaque fichier cité est dans "
      "l'archive", sorted(c for c in cites if f"cerveau-ecommerce/{c}" not in noms))
for n in noms:
    if n.endswith(".py"):
        src = z.read(n).decode("utf-8")
        check(not re.search(r"^\s*(?:import|from)\s+(?:urllib|http|socket|brainkit|audit_site)\b", src, re.M),
              f"cerveau-ecommerce : {n.rsplit('/', 1)[-1]} tourne sans réseau ni cerveau")
sys.path.insert(0, str(CODE))
from brainkit import __version__ as version_plugin  # noqa: E402
check(f"plugin cerveau {version_plugin}" in md and "jamais ici" in md,
      "cerveau-ecommerce : la version du plugin source est écrite, avec l'endroit où la modifier")

# ---------- Toutes les skills perso : en-tête claude.ai, renvois entre elles, archive (audit du 09/12) ----------
perso = sorted(p.parent for p in PERSO.glob("*/SKILL.md"))
noms_perso = {p.name for p in perso} | set(emballer.DEPUIS_PLUGIN)
check({"finance-micro-entreprise", "juridique-conformite", "recherche-produit-arbitrage"} <= noms_perso,
      "les skills perso réécrites ont leur source ici", sorted(noms_perso))
for p in perso:
    t = (p / "SKILL.md").read_text(encoding="utf-8")
    e = re.match(r"^---\n(.*?)\n---\n", t, re.S)
    n = re.search(r"^name:\s*(\S+)\s*$", e.group(1), re.M) if e else None
    check(n is not None and n.group(1) == p.name and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", p.name) is not None,
          f"{p.name} : nom = dossier, en minuscules ASCII et tirets simples (claude.ai)", n.group(1) if n else t[:120])
    d = re.search(r'^description:\s*"(.*)"\s*$', e.group(1), re.M) if e else None
    check(d is not None and 50 <= len(d.group(1)) <= 200 and "Pas pour" in d.group(1),
          f"{p.name} : description de 200 caractères au plus, qui dit quand ne pas l'utiliser",
          d.group(1) if d else "")
    for autre in re.findall(r"`([a-zà-ÿ]+(?:-[a-zà-ÿ]+)+)`", t):  # accents compris : l'ancien nom en avait
        if autre in {"juridique-conformite", "finance-micro-entreprise", "recherche-produit-arbitrage",
                     "cerveau-ecommerce", "trading-finance-ia"} or autre.endswith("-conformité"):
            check(autre in noms_perso or autre == "trading-finance-ia",
                  f"{p.name} : renvoie à « {autre} », une skill perso qui existe sous ce nom")
    a = emballer.emballer_nom(p.name, TMP / "zip-tout")
    check(f"{p.name}/SKILL.md" in zipfile.ZipFile(a).namelist(), f"{p.name} : archive à importer")
DIRECTIVES = {  # le texte d'origine de claude.ai, gardé mot pour mot dans la réécriture
    "juridique-conformite": "Base tes analyses exclusivement sur les textes en vigueur (Code Civil, Code de la "
                            "Consommation, Code des Impôts). Cites systématiquement les articles de loi pertinents.",
    "recherche-produit-arbitrage": "Identifie les anomalies de prix sur les marchés secondaires. Calcule la rentabilité "
                                   "nette en intégrant les frais de plateforme, d'expédition et les taxes.",
}
for nom_skill, texte in DIRECTIVES.items():
    contenu = " ".join((PERSO / nom_skill / "SKILL.md").read_text(encoding="utf-8").split())
    check(texte in contenu, f"{nom_skill} : les directives d'origine gardées mot pour mot")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
