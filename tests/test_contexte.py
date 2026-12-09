"""Ce que les consignes citent existe (audit du contexte du 09/12, fin du Bloc I du plan).

Un CLAUDE.md, une règle ou une skill qui nomme un fichier, un test, un agent ou une skill disparus envoie Claude dans
le vide : il cherche, se trompe de chemin ou invente. Ce test lit les consignes du dépôt et vérifie chaque renvoi.

- CLAUDE.md (racine) : chaque test nommé existe ; chaque chemin cité existe (racine, brainkit/, vue3d/, skill brain),
  motifs compris (`hooks*.py`) ; chaque `module.nom` de brainkit existe ; les nombres « skills/ (N) » et
  « agents/ (N) » sont justes.
- plateforme/CLAUDE.md, ses règles, skills et agents : chaque agent ou skill nommé existe ; chaque cible `make`
  existe dans le Makefile ; chaque document de `docs/` cité existe.
- Skills, agents et style du plugin : chaque renvoi `cerveau:<nom>` mène à une skill, un agent ou un style du plugin.

Lancement : python tests/test_contexte.py   (sortie : « N vérifications OK, M échec(s) »)"""
import re
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
PF = CODE / "plateforme"
OK, FAIL = [], []


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-600:]}" if detail else ""))


def ticks(texte: str) -> list:
    return re.findall(r"`([^`\n]+)`", texte)


# ------------------------------------------------------------------ 1. CLAUDE.md de la racine
racine = (CODE / "CLAUDE.md").read_text(encoding="utf-8")
CHERCHER = (CODE, CODE / "brainkit", CODE / "brainkit" / "vue3d", CODE / "skills" / "brain")
EXT = (".py", ".md", ".json", ".js", ".exe")
HORS_DEPOT = {"graph.json"}  # fichiers du cerveau de l'utilisateur, jamais dans le dépôt

tests_cites = sorted(set(re.findall(r"\btest_\w+", racine)))
check(len(tests_cites) >= 20, "CLAUDE.md : la liste des tests est lue", tests_cites)
for t in tests_cites:
    check((CODE / "tests" / f"{t.removesuffix('.py')}.py").is_file(), f"CLAUDE.md : le test {t} existe")

chemins = set()
for tok in ticks(racine):
    for mot in tok.split():
        mot = mot.strip("(),;:")
        if "$" in mot or "<" in mot or mot.startswith("-") or "\\" in mot or mot.startswith("test_"):
            continue
        if (mot.endswith("/") or mot.endswith(EXT)) and mot not in HORS_DEPOT:
            chemins.add(mot)
check(len(chemins) >= 25, "CLAUDE.md : les chemins cités sont lus", sorted(chemins))
for c in sorted(chemins):
    trouve = any(list(base.glob(c.rstrip("/"))) if "*" in c else (base / c).exists() for base in CHERCHER)
    check(trouve, f"CLAUDE.md : « {c} » existe")

for module, nom in sorted(set(re.findall(r"`(install|publish|store|search|plugin)\.(?!py`)(\w+)`", racine))):
    src = (CODE / "brainkit" / f"{module}.py").read_text(encoding="utf-8")
    check(re.search(rf"^(?:def |class )?{nom}\b", src, re.M) is not None, f"CLAUDE.md : brainkit.{module}.{nom} existe")

skills = sorted(p.parent.name for p in (CODE / "skills").glob("*/SKILL.md"))
agents = sorted(p.stem for p in (CODE / "agents").glob("*.md"))
styles = sorted(p.stem for p in (CODE / "output-styles").glob("*.md"))
for dossier, vrai in (("skills/", len(skills)), ("agents/", len(agents))):
    m = re.search(rf"`{re.escape(dossier)}` \((\d+)\)", racine)
    check(m is not None and int(m.group(1)) == vrai, f"CLAUDE.md : `{dossier}` ({vrai}) — le nombre écrit est juste",
          m.group(0) if m else "nombre absent")

# ------------------------------------------------------------------ 2. plateforme : consignes, règles, skills, agents
pf_agents = {p.stem for p in (PF / ".claude" / "agents").glob("*.md")}
pf_skills = {p.parent.name for p in (PF / ".claude" / "skills").glob("*/SKILL.md")}
AUTRES = {"cerveau-plateforme"}  # nom du pont MCP (ADR-069), ni agent ni skill
pf_md = PF / "CLAUDE.md"
consignes = [pf_md, *sorted((PF / ".claude" / "rules").glob("*.md")), *sorted((PF / ".claude" / "skills").glob("*/SKILL.md")),
             *sorted((PF / ".claude" / "agents").glob("*.md"))]
for f in consignes:
    rel = f.relative_to(CODE).as_posix()
    for tok in sorted(set(t for t in ticks(f.read_text(encoding="utf-8")) if re.fullmatch(r"[a-z]+(?:-[a-z]+)+", t))):
        check(tok in pf_agents | pf_skills | AUTRES, f"{rel} : « {tok} » est un agent ou une skill de la plateforme")

texte_pf = pf_md.read_text(encoding="utf-8")
revue = re.search(r"^- Les revues passent par les agents :(.*?)(?=^\S|^- |\Z)", texte_pf, re.M | re.S)
check(revue is not None, "plateforme/CLAUDE.md : la liste des agents de revue est lue")
for nom in ticks(revue.group(1)) if revue else []:
    check(nom in pf_agents, f"plateforme/CLAUDE.md : l'agent de revue {nom} existe")

cibles = set(re.findall(r"^([A-Za-z][\w-]*):", (PF / "Makefile").read_text(encoding="utf-8"), re.M))
for cible in sorted(set(re.findall(r"^make ([\w-]+)", texte_pf, re.M))):
    check(cible in cibles, f"plateforme/CLAUDE.md : la cible make {cible} existe")
for doc in sorted(set(re.findall(r"`(docs/[^`*\s]+)`", texte_pf))):
    check((PF / doc).exists(), f"plateforme/CLAUDE.md : {doc} existe")

# ------------------------------------------------------------------ 3. renvois cerveau:<nom> du plugin
noms_plugin = set(skills) | set(agents) | set(styles)
sources = [*sorted((CODE / "skills").rglob("*.md")), *sorted((CODE / "agents").glob("*.md")),
           *sorted((CODE / "output-styles").glob("*.md"))]
renvois = {}
for f in sources:
    for nom in re.findall(r"\bcerveau:([a-z][a-z-]*[a-z])", f.read_text(encoding="utf-8")):
        renvois.setdefault(nom, f.relative_to(CODE).as_posix())
check(len(renvois) >= 15, "plugin : les renvois cerveau:<nom> sont lus", sorted(renvois))
for nom, ou in sorted(renvois.items()):
    check(nom in noms_plugin, f"plugin : cerveau:{nom} (cité dans {ou}) existe")

print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
