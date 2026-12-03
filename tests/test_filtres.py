"""La recherche filtrée (étape 23 du plan, d'après `search_filter/` de khoj) : `+mot`, `-mot`, `+"phrase"`, périodes
(`depuis:`, `apres:`, `avant:`, `jusqu:`, `le:`, `pendant:`, `dt>=` à la manière de khoj) à leur granularité naturelle,
croisées, vides ; `projet:`, `type:`, `page:` ; un filtre mal écrit dit, jamais ignoré ; dans `brain q` (mots en
`-…` sur la ligne de commande compris, filtres seuls : les plus récents d'abord) et dans `memory_search`, dont la liste
des outils ne s'allonge pas. Dans un dossier temporaire.

Lancement : python tests/test_filtres.py   (sortie : « N vérifications OK, M échec(s) »)"""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="cerveau-filtres-test-"))
CODE = Path(__file__).resolve().parent.parent
for k in ("BRAIN_WIKI", "CLAUDE_CODE_REMOTE", "CERVEAU_CLOUD", "BRAIN_IMPL", "BRAIN_PLUS"):
    os.environ.pop(k, None)
os.environ.update({"CLAUDE_CONFIG_DIR": str(TMP / "claude"), "BRAIN_HOME": str(TMP / "brain"), "PYTHONUTF8": "1",
                   "BRAIN_NO_BACKGROUND": "1"})
WORK = TMP / "travail"
WORK.mkdir(parents=True)
os.chdir(WORK)
sys.path.insert(0, str(CODE))
OK, FAIL = [], []

from brainkit import filtres  # noqa: E402
from brainkit.common import remove_tree  # noqa: E402


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-900:]}" if detail else ""))


def brain(*args):
    r = subprocess.run([sys.executable, "-I", "-S", str(CODE / "brain.py"), *args], capture_output=True, cwd=str(WORK),
                       env=dict(os.environ), timeout=180)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


D = dt.date
T = D(2026, 12, 3)  # un jeudi


def lu(q):
    rest, f = filtres.parse(q, T)
    return rest, f


# ------------------------------------------------------------------ 1. lecture des filtres
rest, f = lu('facture +amazon -remboursement +"mot de passe" -\'carte bleue\'')
check(rest == "facture", "les filtres sont retirés de la question, le reste garde ses mots", rest)
check([r for r, _ in f.must] == ["amazon", "mot de passe"] and [r for r, _ in f.must_not] == ["remboursement", "carte bleue"],
      "+mot, -mot, +\"phrase\", -'phrase' lus", (f.must, f.must_not))
for q, lo, hi, label in (
        ("depuis:octobre", D(2026, 10, 1), None, "depuis:octobre commence le 1er octobre"),
        ("avant:octobre", None, D(2026, 9, 30), "avant:octobre finit le 30 septembre"),
        ("apres:octobre", D(2026, 11, 1), None, "apres:octobre commence le 1er novembre"),
        ("jusqu:octobre", None, D(2026, 10, 31), "jusqu:octobre finit le 31 octobre"),
        ("pendant:octobre", D(2026, 10, 1), D(2026, 10, 31), "pendant:octobre : tout le mois le plus proche"),
        ("pendant:2025", D(2025, 1, 1), D(2025, 12, 31), "pendant:2025 : toute l'année"),
        ("le:15/12", D(2026, 12, 15), D(2026, 12, 15), "le:15/12 : un jour, le 15/12 le plus proche"),
        ('avant:"la semaine dernière"', None, D(2026, 11, 22), "avant:\"la semaine dernière\" : avant son lundi"),
        ("pendant:'la semaine dernière'", D(2026, 11, 23), D(2026, 11, 29), "la semaine dernière : ses sept jours"),
        ("dt>=2025-03-01", D(2025, 3, 1), None, "dt>= à la manière de khoj"),
        ("dt<2025", None, D(2024, 12, 31), "dt< exclut la période"),
        ("dt<=2025", None, D(2025, 12, 31), "dt<= l'inclut"),
        ("dt>2025", D(2026, 1, 1), None, "dt> l'exclut"),
        ("dt=10/2025", D(2025, 10, 1), D(2025, 10, 31), "dt= sur un mois chiffré (10/2025)"),
        ("pendant:'octobre 2024'", D(2024, 10, 1), D(2024, 10, 31), "mois et année écrits"),
        ("après:hier", D(2026, 12, 3), None, "après: avec l'accent, après hier = aujourd'hui"),
        ("pendant:'cette année'", D(2026, 1, 1), D(2026, 12, 31), "cette année"),
        ('pendant:"l\'an dernier"', D(2025, 1, 1), D(2025, 12, 31), "l'an dernier"),
):
    rest, f = lu(q)
    want_lo, want_hi = lo or filtres._MIN, hi or filtres._MAX
    check(not f.errors and rest == "" and (f.lo, f.hi) == (want_lo, want_hi), label, (q, f.lo, f.hi, f.errors))
rest, f = lu("depuis:2025 avant:2026 jusqu:'mars 2025'")
check((f.lo, f.hi) == (D(2025, 1, 1), D(2025, 3, 31)) and not f.empty_period,
      "plusieurs périodes se croisent (2025 ∩ jusqu'à mars 2025)", (f.lo, f.hi))
rest, f = lu("pendant:mars")
check((f.lo, f.hi) == (D(2027, 3, 1), D(2027, 3, 31)), "un mois sans année : le plus proche (le 03/12, mars 2027)",
      (f.lo, f.hi))
rest, f = lu("avant:2025 depuis:2026")
check(f.empty_period and "période vide" in f.describe(), "un croisement vide est une période vide, et c'est dit",
      f.describe())
rest, f = lu("projet:boutique type:decision type:fact page:\"Sources/*\"")
check((f.project, f.types, f.pages) == ("boutique", "decision,fact", ["Sources/*"]), "projet:, type: (cumulés), page:",
      (f.project, f.types, f.pages))
for q, frag in (("depuis:zorglub", "date illisible"), ('+"pas fermé', "guillemet"), ('projet:""', "valeur vide")):
    _, f = lu(q)
    check(any(frag in e for e in f.errors), f"filtre mal écrit dit, pas ignoré : {q}", f.errors)
for q in ("un e-mail de -20% - liste C++ et 3-4 jours", "le prix : 12 €", "mon projet: la boutique", "type de souvenir"):
    rest, f = lu(q)
    check(not f and not f.errors and rest == q, f"pas un filtre : « {q} »", (rest, f.describe(), f.errors))
check(not filtres.has_filters("combien on a vendu le mois dernier ?"), "question sans filtre : rien à analyser")
rest, f = lu("-rf efface le dossier")
check(rest == "-rf efface le dossier" and not f, "-mot en tête de question : un mot (« -rf efface »), pas un filtre",
      (rest, f.describe()))
rest, f = lu('-"remboursement" facture -carte')
check(rest == "facture" and [r for r, _ in f.must_not] == ["remboursement", "carte"],
      "en tête, -\"mot\" exclut ; plus loin, -mot aussi", (rest, f.must_not))
rest, f = lu("-rf depuis:2025 -tout")
check(rest == "-rf" and [r for r, _ in f.must_not] == ["tout"] and f.dated, "le mot de tête gardé, le reste filtré",
      (rest, f.must_not))

# ------------------------------------------------------------------ 2. le juge, sur des souvenirs
class _B:
    def __init__(self, files=None):
        self.data = {"wiki": {"files": files}} if files else {}


def node(nid, title, body="", created="2026-11-20", **extra):
    n = {"id": nid, "type": "fact", "title": title, "body": body, "created": created, "updated": created,
         "status": "active", "importance": 3}
    n.update(extra)
    return n


def garde(q, n, brain=None):
    return filtres.Juge(lu(q)[1], brain or _B()).keep(n)


n = node("a", "Factures de l'été", "Payées à Amazon, remboursement en cours")
check(garde("+facture +ete", n), "+mot : pluriel et accents neutralisés (factures, été)")
check(not garde("factures -remboursement", n) and not garde('-"remboursement"', n),
      "-mot (après un mot) et -\"mot\" écartent le souvenir qui le contient")
check(garde('+"payées à amazon"', n) and not garde('+"amazon payées"', n), "+\"phrase\" : les mots dans cet ordre")
check(not garde("+art", node("b", "La partie")), "+mot : un mot entier, pas un bout de mot")
check(garde("+clavier", node("c", "Achat", meta={"keys": "clavier, souris"})), "+mot cherche aussi les mots-clés")
cite_2025 = node("d", "Bilan", "Le salon a eu lieu le 14/03/2025.", created="2026-11-20")
ecrit_2025 = node("e", "Note", "Rien de daté ici.", created="2025-06-02")
ecrit_2025_cite_2026 = node("f", "Prévision", "Livraison prévue le 10/02/2026.", created="2025-06-02")
check(garde("pendant:2025", cite_2025), "dans la période : un souvenir qui cite une de ses dates")
check(garde("pendant:2025", ecrit_2025), "sans date citée : d'après le jour où il a été écrit")
check(not garde("pendant:2025", ecrit_2025_cite_2026),
      "écrit pendant la période mais citant une autre date : il parle de l'autre (règle du rappel daté)")
check(garde("le:2026-12-24", node("g", "Cadeau", meta={"due": "2026-12-24"})), "l'échéance compte comme date citée")
check(not garde("avant:2025 depuis:2026", ecrit_2025), "période vide : aucun souvenir")
wiki = _B({"s1": {"path": "wiki/Sources/Article sur Shopify.md"}, "p1": {"path": "wiki/Projets/Boutique.md"}})
check(garde('page:"Sources/*"', node("s1", "Article"), wiki) and not garde('page:"Sources/*"', node("p1", "B"), wiki),
      "page: motif sur le chemin de la page du wiki")
check(garde("page:boutique", node("p1", "B"), wiki), "page: le nom seul de la page suffit (casse ignorée)")

# ------------------------------------------------------------------ 3. dans `brain q`
for title, body, typ, proj in (
        ("Facture Amazon octobre", "Facture Amazon du 12/10/2026 : 49 €, remboursement demandé", "fact", "none"),
        ("Facture Amazon clavier", "Facture Amazon du 03/11/2026 pour le clavier : 89 €", "fact", "none"),
        ("Facture Fnac casque", "Facture Fnac du 05/11/2026 : casque à 120 €", "fact", "none"),
        ("Mot de passe du routeur changé", "Le mot de passe du routeur est rangé dans le gestionnaire", "decision", "none"),
        ("Salon de 2025", "Le salon des créateurs a eu lieu le 14/03/2025", "fact", "none")):
    c, out = brain("add", "-t", typ, "-p", proj, "-T", title, "-b", body)
    check(c == 0, f"ajout : {title}", out)
g = json.loads((TMP / "brain" / "graph.json").read_text(encoding="utf-8"))
ids = {n["title"]: n["id"] for n in g["nodes"].values()}
for title, day in (("Mot de passe du routeur changé", "2025-06-02"), ("Salon de 2025", "2026-11-20")):
    g["nodes"][ids[title]]["created"] = g["nodes"][ids[title]]["updated"] = day + "T10:00:00"
(TMP / "brain" / "graph.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")

c, out = brain("q", "facture +amazon depuis:2026-10-01 -remboursement")
check(c == 0 and "Filtres : +amazon · -remboursement · depuis le 01/10/2026" in out and ids["Facture Amazon clavier"] in out
      and ids["Facture Amazon octobre"] not in out and ids["Facture Fnac casque"] not in out,
      "q : +mot, -mot et période ensemble ; la ligne « Filtres » dit comment la question a été lue", out)
c, out = brain("q", "facture", "-remboursement", "-k", "1")
check(c == 0 and "Souvenirs (1)" in out and ids["Facture Amazon octobre"] not in out,
      "q sur la ligne de commande : « -remboursement » est un filtre, « -k 1 » une option", out)
c, out = brain("cherche", "facture", "-k2", "-amazon")
check(c == 0 and ids["Facture Fnac casque"] in out and "Amazon" not in out, "alias « cherche », option collée -k2", out)
c, out = brain("q", "pendant:2025")
check(c == 0 and ids["Salon de 2025"] in out and ids["Mot de passe du routeur changé"] in out
      and ids["Facture Fnac casque"] not in out, "filtre seul : les souvenirs de la période, sans autre mot", out)
c, out = brain("q", "depuis:2026-11-01")
lines = [x for x in out.splitlines() if x[:2] in ("1.", "2.", "3.", "4.", "5.")]
check(c == 0 and lines and ids["Salon de 2025"] not in out and len(lines) == 2,
      "depuis le 01/11 : le salon de 2025 écrit en novembre en reste dehors (il parle de 2025)", out)
c, out = brain("q", "type:decision")
check(c == 0 and ids["Mot de passe du routeur changé"] in out and "Facture" not in out, "type: dans la question", out)
c, out = brain("q", '+"mot de passe"')
check(c == 0 and ids["Mot de passe du routeur changé"] in out and "Souvenirs (1)" in out, "+\"phrase\" dans q", out)
c, out = brain("q", "avant:2025 depuis:2026")
check(c == 0 and "Aucun souvenir dans cette période." in out, "période vide : dit, aucun souvenir", out)
c, out = brain("q", "facture depuis:zorglub")
check(c != 0 and "date illisible" in out and "Traceback" not in out, "date illisible : refusée et dite (code ≠ 0)", out)
c, out = brain("q", 'page:"Sources/*"')
check(c != 0 and "mode wiki" in out, "page: sans wiki : dit qu'il ne sert qu'en mode wiki", out)
c, out = brain("q", "projet:inexistant facture")
check(c != 0 and "projet introuvable" in out, "projet: inconnu : dit", out)
c, out = brain("q", "-rf")
check(c == 2 and "brain q -- -rf" in out, "brain q -rf seul : le conseil « brain q -- -rf » d'avant", out)
c, out = brain("q", "facture amazon")
check(c == 0 and "Filtres" not in out and ids["Facture Amazon octobre"] in out, "sans filtre : `q` comme avant", out)

# ------------------------------------------------------------------ 4. memory_search
from brainkit import mcp_server  # noqa: E402

text, err, data = mcp_server.call_tool_full("memory_search", {"query": "facture -amazon"})
check(not err and ids["Facture Fnac casque"] in text and "Amazon" not in text
      and [s["id"] for s in (data or {}).get("souvenirs", [])] == [ids["Facture Fnac casque"]],
      "memory_search : les filtres dans le texte de query, résultat structuré filtré aussi", (text, data))
text, err, _ = mcp_server.call_tool_full("memory_search", {"query": "depuis:zorglub"})
check(err and "date illisible" in text, "memory_search : un filtre mal écrit est une erreur dite", text)
size = len(json.dumps({"tools": mcp_server.tools({})}, ensure_ascii=False, separators=(",", ":")))
check(size <= 3204 and "+mot -mot depuis:" in json.dumps(mcp_server.tools({}), ensure_ascii=False),
      f"liste des outils MCP par défaut : la syntaxe y est, {size} caractères (3 204 avant)", size)

remove_tree(TMP, wait=30)
print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
