"""Rappel plus juste (étape 24 du plan) : des questions NOUVELLES, absentes de `brain bench` et de test_rappel.py, sur le
cerveau d'essai fixe de test_rappel.py (213 nœuds, horloge figée au vendredi 20/11/2026), par le vrai hook du message ;
puis le même cerveau recopié trois fois, comme un cerveau qui a reçu des copies mot pour mot (import, cerveau commun,
projet dupliqué).

1. Question sur le monde, pas sur l'utilisateur (search_filtre.world_question) : sans « je », « mon », « on »…, sur le
   jour présent (« le prix de l'action Hermès aujourd'hui ») ou sur une chose quelconque (« un jeu vidéo ») → rien, ou
   seulement un souvenir dont le titre parle du sujet ; les mêmes questions dites à la première personne rappellent
   toujours leur souvenir.
2. Un nombre en lettres retrouvé sans ce qu'il compte (« un mémoire en trois parties » ↛ « Les trois prochaines
   idées ») ne compte pas ; avec (« deux pertes » → « Après deux pertes consécutives »), si.
3. Jumeaux (common.twin_key) : trois copies d'un souvenir ne rendent pas une question précise « vague » (fiche à tort),
   ne prennent pas la fiche d'un sujet, et ne font pas d'un nom partagé un nom courant (deuxième saut de `q`).

Lancement : python tests/test_rappel_juste.py   (sortie : « N vérifications OK, M échec(s) »)"""
import copy
import sys
import tempfile
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE / "tests"))
import test_rappel as T  # noqa: E402  (le cerveau d'essai, l'horloge figée et le hook tel que Claude Code le lance)

OK, FAIL = [], []


def check(cond, label, detail=""):
    (OK if cond else FAIL).append(label)
    if not cond:
        print(f"✗ {label}" + (f" — {str(detail)[-900:]}" if detail else ""))


TMP = Path(tempfile.mkdtemp(prefix="cerveau-rappel-juste-test-"))
T.isolate(TMP)
T.freeze_clock()
sys.path.insert(0, str(CODE))
world = T.build_world(TMP)

from brainkit import fiches, search  # noqa: E402
from brainkit.common import remove_tree, twin_key  # noqa: E402
from brainkit.store import Brain  # noqa: E402

# ------------------------------------------------------------------------------------------ 1-2. par le vrai hook
# (dossier du projet ou neutre, message, souvenirs attendus en tête — [] : rien à rappeler — et souvenirs interdits)
HELD_OUT = [
    # question d'actualité, sans personne : le cerveau ne sait pas le cours du jour (avant : o03, t20, t17)
    (None, "quel est le prix de l'action Hermès aujourd'hui ?", [], []),
    # chose quelconque (« une vidéo », « un jeu vidéo ») : un souvenir d'autre chose n'y répond pas (avant : g01, p07)
    (None, "quel est le meilleur moment pour poster une vidéo sur YouTube ?", [], []),
    (None, "comment faire un écran de chargement pour un jeu vidéo ?", [], []),
    # un nombre sans ce qu'il compte (avant : y17, « Les trois prochaines : établi pliant… »)
    (None, "Mon frère rédige un mémoire en trois parties sur la Révolution. Il cherche des idées de titres. Tu peux en "
           "proposer ?", [], []),
    # les mêmes sujets, à la première personne ou nommés : toujours rappelés
    ("trading", "à quel prix j'ai acheté mes bitcoins ?", ["t26"], []),
    ("trading", "le prix de revient de mon bitcoin", ["t26"], []),
    ("trading", "quels titres je surveille aujourd'hui ?", ["t14"], []),
    ("boutique", "combien coûte un coffret découverte ?", ["b19"], []),
    ("trading", "comment on exporte l'historique Kraken en CSV ?", ["t23"], []),
    # le nombre avec ce qu'il compte : « deux pertes » ; « trois idées » garde la banque d'idées, pas les « trois
    # exemples chiffrés » de l'entretien (avant : y17 et e06)
    ("trading", "après deux pertes d'affilée je fais quoi ?", ["t16"], []),
    ("trading", "J'ai encore pris deux pertes aujourd'hui sur Schneider. Je me refais tout de suite ou pas ? C'est quoi "
                "ma règle ?", ["t16"], []),
    ("youtube", "Je veux préparer trois idées de vidéos pour janvier. Lesquelles j'avais notées dans ma banque d'idées ?",
     ["y17"], ["e06"]),
    # relecture de l'étape 24 : « aujourd'hui » pour « en ce moment », quand la question nomme le titre du souvenir
    ("boutique", "quel est le seuil de livraison gratuite aujourd'hui ?", ["b04"], []),
    ("trading", "quel risque maximum par trade aujourd'hui ?", ["t01", "t22"], []),
    ("trading", "quel est le prix de revient du bitcoin aujourd'hui ?", ["t26"], []),
    # une chose quelconque, mais tout le message est dans le souvenir (« Grossiste de thé… Minimum de commande »)
    ("boutique", "le minimum de commande chez un grossiste de thé ?", ["b11"], []),
    ("trading", "combien pour un trade, un pour cent ?", ["t01", "t22"], []),
    # le nombre avec ce qu'il compte, placé avant lui dans le message
    ("trading", "pertes : deux d'affilée, je fais quoi ?", ["t16"], []),
    # message court, un nombre sans ce qu'il compte (avant : y19)
    (None, "je fais un plan en trois parties", [], []),
]
for i, (proj, text, want, never) in enumerate(HELD_OUT):
    keys, ctx, code = T.ask(world, text, proj, f"juste-{i}")
    if want:
        ok = code == 0 and any(k in keys[:3] for k in want) and not set(keys) & set(never)
    else:
        ok = code == 0 and not keys
    check(ok, f"question nouvelle « {text[:70]} » : {'rappelle ' + ', '.join(want) if want else 'rien'}"
          + (f", jamais {', '.join(never)}" if never else ""), keys)

check([search.world_question(q) for q in ("quel est le cours du bitcoin aujourd'hui ?", "c'est quoi un bon micro ?",
                                          "quels titres je surveille aujourd'hui ?", "combien on vend un coffret ?",
                                          "le prix du matcha", "what's our free shipping threshold?")]
      == ["jour", "indéfini", "", "", "", ""],
      "question sur le monde : le jour présent ou une chose quelconque, jamais avec « je », « on », « our »")
check([search.world_question(q) for q in ("what did I decide today?", "tu te souviens d'un fournisseur de thé ?",
                                          "t'as noté un numéro de colis ?", "explique un peu la règle du stop",
                                          "le stop vaut un pour cent ?")]
      == ["", "", "", "", ""],
      "pas une question sur le monde : « I », un appel à la mémoire (« tu te souviens », « noté »), « un peu », "
      "« un pour cent »")
b = Brain.load()
hermes = b.nodes[world["ids"]["o03"]]
r = {"node": hermes, "nq": 2, "matched": 2, "strong": 2, "loose": 0, "cov": 1.0, "score": 12.0, "unknown": 0,
     "vars": {"prix": {"prix"}, "herme": {"herme"}}}
today = dict(r, node=dict(hermes, updated="2026-11-20T08:00:00"))
check(search.recall_refusal(r, 0.5, 5.0, "le prix de Hermès aujourd'hui ?")
      and not search.recall_refusal(today, 0.5, 5.0, "le prix de Hermès aujourd'hui ?")
      and not search.recall_refusal(r, 0.5, 5.0, "le prix de Hermès"),
      "question d'actualité : un souvenir écrit le jour même y répond, un plus ancien non ; sans « aujourd'hui », si")
t16 = b.nodes[world["ids"]["t16"]]
y17 = b.nodes[world["ids"]["y17"]]
check(search._lone_numbers({"node": t16, "matched": 2, "vars": {"deux": {"deux"}, "perte": {"perte"}}},
                           "deux pertes de suite") == 0
      and search._lone_numbers({"node": y17, "matched": 2, "vars": {"trois": {"trois"}, "partie": {"partie"}}},
                               "un plan en trois parties") == 1,
      "nombre en lettres : compté avec ce qu'il compte (« deux pertes »), pas seul (« trois parties » ↛ « trois "
      "prochaines »)")

# ------------------------------------------------------------------------------------------ 3. jumeaux
one = Brain.load()


def tripled(brain):
    """Le cerveau et deux copies mot pour mot de chaque nœud (id-2, id-3, projets compris), liens recopiés : comme le
    cerveau que `brain bench` mesurait dans ce dépôt le 03/12."""
    data = copy.deepcopy(brain.data)
    for k in ("2", "3"):
        ren = {nid: f"{nid}--copie{k}" for nid in brain.data["nodes"]}  # (« -2 » : déjà pris par un titre en double)
        for nid, n in brain.data["nodes"].items():
            c = copy.deepcopy(n)
            c["id"] = ren[nid]
            if c.get("project") in ren:
                c["project"] = ren[c["project"]]
            data["nodes"][c["id"]] = c
        data["edges"] += [dict(e, **{"from": ren.get(e["from"], e["from"]), "to": ren.get(e["to"], e["to"])})
                          for e in brain.data["edges"]]
    return Brain(data)


three = tripled(one)
t26 = world["ids"]["t26"]
check(len(three.nodes) == 3 * len(one.nodes) and twin_key(three.nodes[f"{t26}--copie2"]) == twin_key(one.nodes[t26])
      != twin_key(one.nodes[world["ids"]["t16"]]), "cerveau recopié trois fois : chaque copie est la jumelle de l'autre")


def fiche_first(brain, q):
    r = search.search_memories(brain, q, limit=8, expand=False, use_cache=False, fuse=True)
    return r[0] if r and r[0].get("via") == "fiche" else None


questions = [q[3] for q in T.QUESTIONS]
f1 = [q for q in questions if fiche_first(one, q)]
f3 = [q for q in questions if fiche_first(three, q)]
check(len(f3) == len(f1), f"les 62 questions naturelles par `q` : pas plus de fiches à tort sur le cerveau recopié "
      f"({len(f3)}) que sur l'original ({len(f1)})", sorted(set(f3) - set(f1)))

# Un sujet neuf, écrit une seule fois dans le cerveau recopié (jamais vu du banc) : sa fiche parle de lui.
w = tripled(one)
proj = w.add("project", "Potager du jardin", "Potager en carrés surélevés au fond du jardin, lancé au printemps.",
             source="test", meta={"path": str(TMP / "potager")}, nid="potager")
POTAGER = [("fact", "Tomates du potager", "Douze pieds de tomates cœur-de-bœuf plantés dans le carré nord du potager.", 4),
           ("decision", "Arrosage du potager", "Arrosage goutte à goutte du potager programmé à 6 h, 20 minutes.", 4),
           ("learning", "Limaces au potager", "Les limaces mangent les salades du potager : cendre autour des carrés.", 3),
           ("todo", "Commander le terreau du potager", "Commander 300 litres de terreau pour les carrés du potager.", 3),
           ("fact", "Récolte de courgettes", "Le potager a donné 14 kg de courgettes en juillet.", 3),
           ("fact", "Compost du potager", "Le composteur du potager reçoit les épluchures ; prêt en avril.", 3),
           ("learning", "Paillage du potager", "Le paillage au foin garde l'humidité des carrés du potager en été.", 3),
           ("fact", "Semences du potager", "Les semences du potager viennent de Kokopelli, variétés anciennes.", 3)]
topic = {proj["id"]}
for t, title, body, imp in POTAGER:
    topic.add(w.add(t, title, body, importance=imp, project=proj["id"], source="test")["id"])
for q in ("où en est le potager ?", "fais-moi le point sur le potager"):
    f = fiche_first(w, q)
    cited = fiches.cited(f["fiche"]) if f else set()
    check(f and len(cited & topic) * 2 > len(cited) and len({twin_key(w.nodes[i]) for i in cited}) == len(cited),
          f"question large nouvelle « {q} » : la fiche du sujet en tête, qui en parle surtout, sans deux copies d'un "
          f"même souvenir", (f and f["node"]["title"], sorted(cited - topic)))

# La fiche elle-même (fiches.build) : un sujet de cinq souvenirs et, dans la même communauté, trois copies de deux
# souvenirs du jardin et d'un à-faire ; avant, l'à-faire revenait trois fois dans la fiche.
def mem(i, t, title, body):
    return {"id": i, "type": t, "title": title, "body": body, "importance": 3, "updated": "2026-11-01T10:00:00"}


group = [mem(f"p{i}", "fact", t, body) for i, (t, body) in enumerate(
    [(t, body) for kind, t, body, _ in POTAGER if kind != "todo"][:5])]
for k in ("", "-2", "-3"):
    group += [mem(f"rosiers{k}", "fact", "Engrais pour les rosiers", "Les rosiers reçoivent un engrais organique en mars."),
              mem(f"tonte{k}", "fact", "Tondeuse du jardin", "La tondeuse passe le samedi matin, hauteur de coupe 5 cm."),
              mem(f"terreau{k}", "todo", "Commander le terreau", "Commander 300 litres de terreau pour le jardin.")]
f = fiches.build(group, {})
cited = [x["id"] for x in f["lines"] + f["todo"]]
check(len({twin_key(next(n for n in group if n["id"] == i)) for i in cited}) == len(cited) and f["todo"],
      "fiche : un souvenir et ses copies jumelles une seule fois (phrases et à-faire)", cited)

# Deuxième saut : A et B partagent un nom rare, qu'un troisième souvenir recopié trois fois cite aussi (3 souvenirs
# distincts, 5 en comptant les copies) ; avant, le nom passait pour courant et B n'était jamais proposé.
w = tripled(one)
for k in ("", "-2", "-3"):
    w.add("fact", "Vélos de la marque Ferraud", "Ferraud fabrique des vélos cargo à Nantes, garantie 5 ans.",
          source="test", nid=f"ferraud-marque{k}")
a = w.add("fact", "Réparation du vélo cargo", "Le vélo cargo est en réparation chez l'atelier Ferraud depuis lundi.",
          source="test")
b2 = w.add("fact", "Horaires de l'atelier Ferraud", "L'atelier Ferraud est fermé le mercredi et rouvre le jeudi à 9 h.",
           source="test")
got = [x["node"]["id"] for x in search.search_memories(w, "quand je récupère le vélo cargo réparé ?", limit=5,
                                                        expand=False, use_cache=False, fuse=True)]
check(got[:1] == [a["id"]] and b2["id"] in got[:5] and sum(1 for i in got if i.startswith("ferraud-marque")) <= 1,
      "deux souvenirs : le nom rare partagé (« Ferraud ») mène au second malgré les copies d'un troisième, et une seule "
      "de ces copies au plus", got)

remove_tree(TMP, wait=30)
print(f"\n{len(OK)} vérifications OK, {len(FAIL)} échec(s)")
sys.exit(1 if FAIL else 0)
