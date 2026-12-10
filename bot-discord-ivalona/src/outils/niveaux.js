// Calcul des niveaux : il faut 5n² + 50n + 100 XP pour passer du niveau n au niveau n + 1
// (100 XP pour le niveau 1, puis de plus en plus).

const xpPourPasser = (niveau) => 5 * niveau * niveau + 50 * niveau + 100;

/** { niveau, xpDansNiveau, xpRequis } pour un total d'XP. */
function niveauDepuisXp(total) {
  let niveau = 0;
  let reste = Math.max(0, Math.floor(total));
  while (reste >= xpPourPasser(niveau)) {
    reste -= xpPourPasser(niveau);
    niveau += 1;
  }
  return { niveau, xpDansNiveau: reste, xpRequis: xpPourPasser(niveau) };
}

/** XP totale qu'il faut pour atteindre `niveau`. */
function xpTotalPourNiveau(niveau) {
  let total = 0;
  for (let n = 0; n < niveau; n++) total += xpPourPasser(n);
  return total;
}

/** Phase OneBlock atteinte à ce niveau (la dernière dont le seuil est atteint). */
function phase(niveau, phases) {
  let actuelle = phases[0] || null;
  for (const p of phases) if (niveau >= p.niveau) actuelle = p;
  return actuelle;
}

/** Barre de progression en blocs : 🟩🟩🟩⬛⬛⬛⬛⬛⬛⬛ */
function barre(fraction, longueur = 10) {
  const pleins = Math.max(0, Math.min(longueur, Math.round(fraction * longueur)));
  return '🟩'.repeat(pleins) + '⬛'.repeat(longueur - pleins);
}

/** Membres classés par XP décroissante : [{ id, xp, rang }]. */
function classement(xpParMembre) {
  return Object.entries(xpParMembre)
    .filter(([, p]) => p.xp > 0)
    .sort((a, b) => b[1].xp - a[1].xp)
    .map(([id, p], i) => ({ id, xp: p.xp, messages: p.messages || 0, rang: i + 1 }));
}

module.exports = { xpPourPasser, niveauDepuisXp, xpTotalPourNiveau, phase, barre, classement };
