// Durées écrites à la main : « 10m », « 1h30 », « 2j », « 1sem », « 45s ».
const UNITES = {
  s: 1000, sec: 1000, seconde: 1000, secondes: 1000,
  m: 60_000, min: 60_000, minute: 60_000, minutes: 60_000,
  h: 3_600_000, heure: 3_600_000, heures: 3_600_000,
  j: 86_400_000, d: 86_400_000, jour: 86_400_000, jours: 86_400_000,
  sem: 604_800_000, w: 604_800_000, semaine: 604_800_000, semaines: 604_800_000,
};

/** Durée en millisecondes, ou null si le texte n'est pas une durée. « 1h30 » = 1 h 30 min. */
function lireDuree(texte) {
  const propre = String(texte || '').toLowerCase().replace(/\s+/g, '');
  if (!propre) return null;
  const morceaux = [...propre.matchAll(/(\d+)([a-zé]*)/g)];
  if (morceaux.map((m) => m[0]).join('') !== propre) return null;
  let total = 0;
  let precedente = null;
  for (const [, nombre, unite] of morceaux) {
    let facteur = UNITES[unite];
    // « 1h30 » : un nombre sans unité après des heures compte en minutes (après des minutes, en secondes).
    if (!unite && precedente === 3_600_000) facteur = 60_000;
    else if (!unite && precedente === 60_000) facteur = 1000;
    if (!facteur) return null;
    total += Number(nombre) * facteur;
    precedente = facteur;
  }
  return total > 0 ? total : null;
}

/** 5 430 000 → « 1 h 30 min ». */
function ecrireDuree(ms) {
  const parties = [];
  let reste = Math.max(0, Math.round(ms / 1000));
  for (const [taille, nom] of [[86_400, 'j'], [3600, 'h'], [60, 'min'], [1, 's']]) {
    const n = Math.floor(reste / taille);
    if (n) parties.push(`${n} ${nom}`);
    reste -= n * taille;
  }
  return parties.slice(0, 2).join(' ') || '0 s';
}

module.exports = { lireDuree, ecrireDuree };
