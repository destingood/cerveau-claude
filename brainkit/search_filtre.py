"""Filtre du rappel automatique (découpé de search.py, étape 12 du plan, sans rien changer) : un souvenir trouvé
est-il assez proche du message pour être montré ? Couverture des mots, mots vides, longs messages. search.py
réexporte tout : `search.accept_recall` et les autres noms restent valables."""
from __future__ import annotations

import re

from .common import fold, tokenize

LONG_BODY, LONG_COV = 400, 0.62
NEAR = 12  # mots : au-delà, deux termes du message ne parlent plus de la même chose dans le souvenir


def _near(node, vs, window=NEAR, strict=False) -> bool:
    """Deux termes différents du message à moins de `window` mots l'un de l'autre dans le souvenir ? Vrai aussi quand
    on ne retrouve pas deux termes (forme approchée hors texte) : dans le doute, la règle d'avant décide (`strict` : non).
    « qui a gagné la coupe du monde » ↛ « tout le monde » … 60 mots … « connecteurs coupés »."""
    last, found = {}, set()
    for i, t in enumerate(tokenize(f"{node['title']} {node.get('body') or ''}")):
        for q, forms in vs.items():
            if t in forms:
                found.add(q)
                if any(q2 != q and i - j <= window for q2, j in last.items()):
                    return True
                last[q] = i
    return len(found) < 2 and not strict


WORD = re.compile(r"[^\W\d_]+")

# Mots d'un message qui ne disent rien de son sujet, retirés de la requête du rappel (pas de l'index) : avant, ils
# comptaient comme des mots du message que le souvenir ne contenait pas (« mon ordi plante avec un écran bleu, c'était
# quoi la solution déjà ? » : « était », « déjà »). Formes écrites, sans accents ; jamais une date (« hier », « mois »).
FILLER = frozenset("""
deja presque mieux pendant apres avant depuis ensuite puis enfin finalement souvent parfois vraiment absolument habitude
actuellement moment suite cas genre dessus dessous quelque quelques plusieurs
etait etaient etais serait seraient sera seront soit sois avaient aurait auraient aura
peuvent pourrait pourrais pouvais pouvait voudrais voudrait voulais voulait sais sait savais savait savoir faudrait
fallait vais va vas allait aller viens vient venais venait crois croit croyais pense pensais connais connait
souviens souvient souvenais rappeler rappelle rappelles trouve trouves trouvait trouvais marchait marchaient
marchent hesite hesites hesitais cherche cherches cherchais
koi kel kelle pr pk pq bcp tjs dc ds ki jsp
""".split())


def drop_filler(text) -> str:
    """Le message sans ses mots de remplissage (FILLER) : la requête du rappel automatique."""
    return WORD.sub(lambda m: " " if fold(m.group()) in FILLER else m.group(), str(text or ""))


def _head_hit(node, qterms) -> bool:
    head = set(tokenize(f"{node['title']} {' '.join(node.get('tags') or [])} {(node.get('meta') or {}).get('keys') or ''}"))
    return any(q in head or (len(q) >= 5 and any(h.startswith(q[:5]) for h in head)) for q in qterms)


def accept_recall(r, min_cov, min_score=0.0, query=None) -> bool:
    """Filtre anti-bruit du rappel automatique : assez de termes du message ET une bonne part de leur poids
    (un seul mot en commun avec un long message ne suffit jamais). Un long souvenir attrape des mots au hasard
    (« coupe du monde » → « coupé ») : sans couverture forte, son titre ou ses étiquettes doivent parler du sujet."""
    return not recall_refusal(r, min_cov, min_score, query)


def recall_refusal(r, min_cov, min_score=0.0, query=None) -> str:
    """Pourquoi le filtre du rappel écarte ce résultat ('' : accepté) : la règle d'`accept_recall` elle-même, donc
    le diagnostic (`brain recall --pourquoi`) ne peut pas s'en écarter. Un message long qui échoue à la règle
    ordinaire passe encore par celle des messages longs (`_long_refusal`)."""
    world = _world_refusal(r, query)
    if world:
        return world
    why = _short_refusal(r, min_cov, min_score, query)
    if not why or query is None or r.get("node") is None or r["nq"] < LONG_NQ:
        return why
    other = _long_refusal(r, query)
    return f"{why} ; message long : {other}" if other else ""


# Question sur le monde, pas sur l'utilisateur (étape 24) : aucun mot ne le désigne (« je », « mon », « on », « nos »…),
# et elle porte sur le jour présent (« le prix du bitcoin aujourd'hui ») ou sur une chose quelconque, avec un article
# indéfini (« un export Excel en CSV », « un abonnement Netflix »). Le cerveau ne sait pas l'actualité : un souvenir
# n'y répond que s'il date du jour même. Une chose quelconque : seulement un souvenir dont le titre ou les mots-clés
# parlent du sujet (« combien coûte un coffret découverte ? » → « Meilleure vente : coffret découverte matcha »), pas
# un souvenir d'autre chose qui en cite deux mots au passage (mais tous les mots du message, tels quels, suffisent :
# « le minimum de commande chez un grossiste de thé ? » → le fournisseur dont le texte dit « grossiste de thé »). Le jour
# présent : sauf si, posée depuis le dossier du projet du souvenir, elle nomme son titre (« le seuil de livraison gratuite
# aujourd'hui » depuis la boutique ; pas « le prix de l'action Hermès aujourd'hui », hors de tout projet). Les
# questions de tous les jours sur ses propres affaires disent « je », « mon », « on » (« quels titres je surveille en ce
# moment ? »), ou nomment la chose sans article indéfini (« politique de retour », « le contact chez Marukyu »).
SELF_RX = re.compile(r"(?<!\w)(?:je|j|me|m|moi|mon|ma|mes|on|nous|notre|nos|perso|my|our|we|i|us|mine)(?!\w)")
# Une question sur ce que le cerveau a gardé parle de l'utilisateur, même sans « je » (« tu te souviens d'un… »).
CUE_RX = re.compile(r"(?<!\w)(?:souviens|souvient|souvenir|rappelle|rappelles|note|notes|notee|notees|retenu|remember)(?!\w)")
# (« en ce moment », « actuellement » : déjà retirés de la requête comme mots de remplissage, FILLER ; pas regardés)
TODAY_RX = re.compile(r"(?<!\w)(?:aujourd['’ ]?hui|a l['’ ]heure actuelle|today)(?!\w)")
# (« un peu », « un pour cent » : pas une chose quelconque)
SOME_RX = re.compile(r"(?<!\w)(?:un|une)(?!\w)(?! peu(?!\w))(?! pour ?cent(?!\w))")


def world_question(query) -> str:
    """'jour' (question d'actualité), 'indéfini' (une chose quelconque) ou '' : voir plus haut."""
    f = fold(str(query or ""))
    if not f or SELF_RX.search(f) or CUE_RX.search(f):
        return ""
    return "jour" if TODAY_RX.search(f) else "indéfini" if SOME_RX.search(f) else ""


def _names_title(node, query) -> bool:
    """La question nomme le souvenir lui-même : au moins 2 mots sur 3 de son titre (« quel est le seuil de livraison
    gratuite aujourd'hui ? » → « Seuil de livraison gratuite »). « aujourd'hui » y veut dire « en ce moment », pas
    l'actualité ; « le prix du bitcoin aujourd'hui » ne nomme pas « Bitcoin : prix de revient moyen » (2 sur 4)."""
    title = [t for t in tokenize(node.get("title") or "") if not t.isdigit()]
    if not title:
        return False
    asked = set(tokenize(query))
    found = sum(1 for t in title if t in asked or (len(t) >= 5 and any(q.startswith(t[:5]) for q in asked)))
    return 3 * found >= 2 * len(title)


def _world_refusal(r, query) -> str:
    node = r.get("node")
    if query is None or node is None:
        return ""
    kind = world_question(query)
    if kind == "jour":
        import datetime as _dt
        if str(node.get("updated") or node.get("created") or "")[:10] != _dt.date.today().isoformat() \
                and not (r.get("here") and _names_title(node, query)):
            return "question d'actualité sans « je », « mon », « on » : le souvenir ne date pas du jour, et la " \
                   "question ne nomme pas son titre depuis son projet"
    elif kind == "indéfini" and not _head_hit(node, set(tokenize(query))) \
            and r.get("strong", r["matched"]) < r["nq"]:
        return "question sur une chose quelconque (article indéfini, sans « je », « mon », « on ») : ni le titre ni les " \
               "mots-clés ne parlent du sujet, et le message n'y est pas retrouvé en entier"
    return ""


# Règle des messages longs (LONG_NQ mots porteurs de sens ou plus). Un tel message décrit la situation avant de poser
# sa question : la couverture d'un message court lui est hors de portée (avant, aucun des 6 messages de trois phrases du
# banc d'essai ne rappelait rien, même quand le bon souvenir était classé premier). Le souvenir passe quand la preuve est
# forte et ramassée : 2 mots du message trouvés tels quels (pas une forme approchée), proches l'un de l'autre, dont un
# dans le titre ou les mots-clés, un score d'au moins LONG_SCORE, et un message qui parle surtout du monde du cerveau :
# au plus 1 mot sur 3 qu'aucun souvenir ne contient tel quel (« Ma cousine passe un entretien d'embauche pour un poste
# d'infirmière » n'est pas l'entretien de l'utilisateur, « une série sur Netflix » n'est pas sa série de vidéos).
# Jamais une règle ni le profil : l'index du démarrage les montre déjà, et leurs mots de consigne (« proposer un plan »,
# « expliquer simplement ») se retrouvent dans bien des demandes.
LONG_NQ, LONG_SCORE = 5, 10.0
AT_START = ("feedback", "user")


# Un nombre en lettres (« deux », « trois ») ne dit rien du sujet tout seul, seulement avec ce qu'il compte : « deux
# pertes » retrouve « Après deux pertes consécutives », mais « un plan en trois parties » ne retrouve pas « préparer
# trois exemples chiffrés » (étape 24). Il compte donc comme mot retrouvé quand un des deux mots qui l'entourent dans
# le message (avant ou après) le suit dans le souvenir. Les petits nombres en chiffres sont déjà retirés de la requête
# (hooks.NUM_NOISE).
NUMBER_WORDS = frozenset("deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize vingt "
                         "trente quarante cinquante soixante cent mille".split())


def _lone_numbers(r, query) -> int:
    """Nombres en lettres du message retrouvés dans le souvenir sans ce qu'ils comptent (à retirer des mots retrouvés)."""
    node, vs = r.get("node"), r.get("vars") or {}
    if query is None or node is None or not r.get("matched"):
        return 0
    qt = tokenize(query)
    nums = {t for t in qt if t in NUMBER_WORDS}
    if not nums:
        return 0
    mt = tokenize(f"{node['title']} {node.get('body') or ''}")
    lone = 0
    for t in nums:
        at = [i for i, x in enumerate(mt) if x == t]
        if not at:
            continue  # pas retrouvé : rien à retirer
        # dans le message, avant ou après (« pertes : deux d'affilée ») ; dans le souvenir, après (« deux pertes ») :
        # « préparer trois idées » ne retrouve pas « préparer trois exemples » par le verbe d'avant
        near = {f for i, x in enumerate(qt) if x == t for w in qt[max(0, i - 2):i] + qt[i + 1:i + 3]
                for f in vs.get(w, {w})}
        if not any(set(mt[i + 1:i + 3]) & near for i in at):
            lone += 1
    return lone


def _long_refusal(r, query) -> str:
    """Pourquoi la règle des messages longs écarte ce résultat ('' : accepté)."""
    node, vs = r["node"], r.get("vars") or {}
    if node["type"] in AT_START:
        return "règle ou profil, déjà dans l'index du démarrage"
    if r.get("strong", r["matched"]) - _lone_numbers(r, query) < 2:
        return "moins de 2 mots retrouvés tels quels (un nombre seul, sans ce qu'il compte, ne compte pas)"
    if r["score"] < LONG_SCORE:
        return f"score {r['score']} < {LONG_SCORE}"
    if 3 * r.get("unknown", 0) > r["nq"]:
        return f"{r['unknown']} mots sur {r['nq']} inconnus du cerveau : le message parle d'autre chose"
    if not _head_hit(node, set(tokenize(query))):
        return "ni le titre ni les mots-clés ne parlent du sujet"
    if not _near(node, vs, strict=True):
        return f"mots retrouvés à plus de {NEAR} mots l'un de l'autre"
    return ""


def _short_refusal(r, min_cov, min_score=0.0, query=None) -> str:
    """La règle ordinaire : assez de mots du message, une bonne part de leur poids, un score suffisant."""
    nq = r["nq"]
    need = 1 if nq == 1 else 2 if nq <= 4 else 3
    if r["matched"] < need:
        return f"trop peu de mots du message retrouvés ({r['matched']}/{nq}, il en faut {need})"
    lone = _lone_numbers(r, query)
    if lone and r["matched"] - lone < need:
        return (f"trop peu de mots du message retrouvés ({r['matched'] - lone}/{nq} sans un nombre retrouvé sans ce qu'il "
                f"compte, il en faut {need})")
    if nq > 1 and r["matched"] - r.get("loose", 0) < need:  # « postulé » n'est pas « poste » : 3 trigrammes communs
        return (f"trop peu de mots du message retrouvés ({r['matched'] - r.get('loose', 0)}/{nq} sans ceux qui ne "
                f"ressemblent que par des morceaux, il en faut {need})")
    if r.get("cov", 0) < min_cov:
        return f"couverture {r.get('cov', 0):.3f} < min_cov {min_cov} : les mots retrouvés pèsent peu dans le message"
    if r["score"] < min_score:
        return f"score {r['score']} < min_score {min_score}"
    node = r.get("node")
    if query is not None and node is not None and len(node.get("body") or "") >= LONG_BODY and r.get("cov", 0) < LONG_COV:
        return "" if _head_hit(node, set(tokenize(query))) else \
            f"long souvenir, couverture {r.get('cov', 0):.3f} < {LONG_COV} et ni le titre ni les mots-clés ne parlent du sujet"
    # Termes épars : message pas entièrement retrouvé, titre muet, et ses mots semés loin les uns des autres → coïncidence
    # (342 rappels réels rejoués : 9 inutiles coupés, aucun utile perdu ; tous les mots retrouvés → la règle d'avant).
    if query is not None and node is not None and 2 <= r["matched"] < r["nq"] and r.get("vars") \
            and not _head_hit(node, set(tokenize(query))) and not _near(node, r["vars"]):
        return f"mots épars : retrouvés à plus de {NEAR} mots l'un de l'autre, titre muet (coïncidence probable)"
    return ""
