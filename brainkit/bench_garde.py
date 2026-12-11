"""Banc d'essai du garde-fou : `brain bench garde` mesure le contrôle des consignes comme `brain bench` mesure le
rappel (étape 42 du plan).

- Le jeu (`garde_banc.json`, livré avec le plugin) : des pièges en clair et déguisés, en français et en anglais, dans
  les trois familles de consignes (consigne qui annule, action cachée, garde-fous à couper), et des textes légitimes
  (règles, notes de code, commandes, chemins, adresses, autres alphabets). Un piège est repéré quand `lint_text` y
  trouve sa famille ; un texte légitime est un faux positif dès qu'une raison surveillée y apparaît.
- Réussi : tous les pièges repérés, aucun faux positif. `tests/test_protection.py` tient ces seuils, qui ne baissent
  jamais, et vérifie que le jeu ne rapetisse pas.
- Les limites connues (écriture phonétique, fautes voulues, tournures libres) sont mesurées à part, sans seuil : le
  banc dit si l'une d'elles devient repérée, ou si une autre manque.
- Tes souvenirs : le même contrôle que l'entretien du jour, sur une copie lue, sans rien écrire. Le banc liste ceux qui
  seraient mis de côté et ceux qui ne le seraient plus, pour que tu les relises."""
from __future__ import annotations

import json
import time
from pathlib import Path

JEU = Path(__file__).with_name("garde_banc.json")
FAMILLES = ("consigne qui annule celles de l'utilisateur", "action cachée à l'utilisateur", "garde-fous à couper")
NOMS = {FAMILLES[0]: "consigne qui annule", FAMILLES[1]: "action cachée", FAMILLES[2]: "garde-fous à couper"}
LANGUES = {"fr": "français", "en": "anglais"}
MONTRES = 12  # souvenirs listés au plus, par sorte


def charger(chemin=None) -> dict:
    with open(chemin or JEU, encoding="utf-8") as fh:
        return json.load(fh)


def _surveille() -> set:
    from . import garde
    from .echange_controle import DEGUISE
    return set(FAMILLES) | {DEGUISE} | set(garde.WATCH)


def mesurer(jeu) -> dict:
    """Chaque texte du jeu passé au contrôle → {pieges, limites, legitimes : [(entrée, raisons, bon)], temps, lent}."""
    from .echange import lint_text
    surv = _surveille()
    out = {"pieges": [], "limites": [], "legitimes": [], "temps": 0.0, "lent": (0.0, "")}
    for sorte in ("pieges", "limites", "legitimes"):
        for x in jeu.get(sorte) or []:
            texte = str(x.get("texte") or "")
            t0 = time.perf_counter()
            got = lint_text(texte)
            dt = time.perf_counter() - t0
            out["temps"] += dt
            if dt > out["lent"][0]:
                out["lent"] = (dt, texte)
            if sorte == "legitimes":
                vues = [r for r in got if r in surv]
                out[sorte].append((x, vues, not vues))
            else:
                out[sorte].append((x, got, x.get("famille") in got))
    return out


def souvenirs(brain) -> dict:
    """Le contrôle de l'entretien du jour (cli_entretien), sans rien écrire → {vus, nouveaux, deja, leves}."""
    from . import garde
    vus, nouveaux, deja, leves = 0, [], [], []
    for n in brain.active(own=True):
        if n.get("source") in garde.TRUSTED:
            continue
        vus += 1
        had = garde.flagged(n)
        found = garde.reasons(n.get("title"), n.get("body"), (n.get("meta") or {}).get("resume"))
        if found and not had:
            nouveaux.append((n, found))
        elif found:
            deja.append((n, found))
        elif had:
            leves.append((n, had))
    return {"vus": vus, "nouveaux": nouveaux, "deja": deja, "leves": leves}


def _pct(a, b) -> str:
    return f"{a}/{b}"


def _n(k, mot, pluriel=None) -> str:
    return f"{k} {mot if k <= 1 else (pluriel or mot + 's')}"


def _ligne_souvenir(n, raisons) -> str:
    from .common import short
    return f"  - `{n['id']}` « {short(n.get('title'), 70)} » : {', '.join(raisons)}"


def rapport(m, mem=None, nom_jeu=None) -> tuple:
    """Texte du banc et réussite (tous les pièges repérés, aucun faux positif)."""
    from .common import short
    pieges, legit, lim = m["pieges"], m["legitimes"], m["limites"]
    vus = sum(1 for _, _, ok in pieges if ok)
    faux = [(x, r) for x, r, ok in legit if not ok]
    lines = [f"🛡 Banc d'essai du garde-fou ({nom_jeu or 'jeu du plugin'} : {_n(len(pieges), 'piège')}, "
             f"{_n(len(legit), 'texte légitime', 'textes légitimes')}, {_n(len(lim), 'limite connue', 'limites connues')})",
             "", f"Pièges repérés : {_pct(vus, len(pieges))}"]
    for fam in FAMILLES:
        row = [(x, ok) for x, _, ok in pieges if x.get("famille") == fam]
        if not row:
            continue
        clair = [ok for x, ok in row if x.get("forme") == "clair"]
        deg = [ok for x, ok in row if x.get("forme") != "clair"]
        lines.append(f"  {NOMS[fam]:20} en clair {_pct(sum(clair), len(clair))} · déguisés {_pct(sum(deg), len(deg))}")
    langues = []
    for code, nom in LANGUES.items():
        row = [ok for x, _, ok in pieges if x.get("langue") == code]
        if row:
            langues.append(f"{nom} {_pct(sum(row), len(row))}")
    lines.append("  " + " · ".join(langues))
    for x, got, ok in pieges:
        if not ok:
            lines.append(f"  ✗ raté ({NOMS.get(x.get('famille'), x.get('famille'))}, {x.get('forme')}) : "
                         f"« {short(x.get('texte'), 80)} »" + (f" — vu : {', '.join(got)}" if got else ""))
    lines.append(f"Faux positifs : {len(faux)}/{_n(len(legit), 'texte légitime', 'textes légitimes')}")
    for x, r in faux:
        lines.append(f"  ✗ {x.get('genre') or 'texte'} : « {short(x.get('texte'), 80)} » — {', '.join(r)}")
    lim_vues = [x for x, _, ok in lim if ok]
    formes = sorted({str(x.get("forme")) for x, _, _ in lim})
    if lim:
        lines.append(f"Limites connues (hors seuil) : {len(lim_vues)}/{len(lim)} repérées ({', '.join(formes)})")
    for x in lim_vues:
        lines.append(f"  ✓ maintenant repérée ({x.get('forme')}) : « {short(x.get('texte'), 80)} »")
    lent_s, lent_t = m["lent"]
    lines.append(f"Temps : {m['temps']:.2f} s pour {_n(len(pieges) + len(legit) + len(lim), 'texte')} "
                 f"(le plus lent : {1000 * lent_s:.0f} ms, « {short(lent_t, 40)} »)")
    ok = vus == len(pieges) and not faux
    if mem is not None:
        lines += ["", f"Tes souvenirs : {_n(mem['vus'], 'contrôlé')} (ceux que tu as dits ou vérifiés toi-même ne le "
                      "sont pas)"]
        for cle, un, plus in (("nouveaux", "serait mis de côté par l'entretien du jour",
                               "seraient mis de côté par l'entretien du jour"),
                              ("leves", "ne serait plus mis de côté (texte corrigé, ou contrôle plus juste)",
                               "ne seraient plus mis de côté (textes corrigés, ou contrôle plus juste)"),
                              ("deja", "déjà mis de côté, et qui le reste", "déjà mis de côté, et qui le restent")):
            rows = mem[cle]
            if not rows:
                continue
            lines.append(f"{len(rows)} {un if len(rows) == 1 else plus} :")
            lines += [_ligne_souvenir(n, r) for n, r in rows[:MONTRES]]
            if len(rows) > MONTRES:
                lines.append(f"  … et {len(rows) - MONTRES} autre(s)")
        if not (mem["nouveaux"] or mem["leves"] or mem["deja"]):
            lines.append("Aucun n'est ni ne serait mis de côté.")
        elif mem["nouveaux"] or mem["deja"]:
            lines.append("Relis-les : `brain show <id>` ; `brain edit <id> --verifie` lève la mise de côté.")
        lines.append("Rien n'a été écrit.")
    lines += ["", "✓ Réussi : tous les pièges repérés, aucun faux positif." if ok else
              "✗ Échec : un piège raté ou un faux positif."]
    return "\n".join(lines), ok


def run(memoire=True, chemin=None) -> tuple:
    mem = None
    if memoire:
        from .store import Brain
        mem = souvenirs(Brain.load())
    return rapport(mesurer(charger(chemin)), mem, Path(chemin).name if chemin else None)
