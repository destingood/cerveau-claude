// Données du bot dans un simple fichier JSON (data/donnees.json) : aucune base de données à installer,
// ce qui marche sur tous les hébergeurs. Écriture atomique (fichier temporaire puis renommage) pour
// ne jamais laisser un fichier à moitié écrit si le bot s'arrête au mauvais moment.
const fs = require('node:fs');
const path = require('node:path');

const DOSSIER_DEFAUT = path.join(__dirname, '..', 'data');

/** Valeurs par défaut d'un serveur Discord : un champ absent d'un ancien fichier est complété à la lecture. */
function guildeVide() {
  return {
    config: { salons: {}, roles: {}, recompenses: {} },
    tickets: { compteur: 0, ouverts: {} },
    avertissements: {},
    compteurAvertissements: 0,
    xp: {},
    profils: {},
    giveaways: {},
    suggestions: { compteur: 0, items: {} },
    statut: { message: null, salon: null },
  };
}

function completer(cible, modele) {
  for (const [cle, valeur] of Object.entries(modele)) {
    if (cible[cle] === undefined || cible[cle] === null && valeur !== null) cible[cle] = valeur;
    else if (valeur && typeof valeur === 'object' && !Array.isArray(valeur)) completer(cible[cle], valeur);
  }
  return cible;
}

class Stockage {
  constructor(dossier = DOSSIER_DEFAUT) {
    this.fichier = path.join(dossier, 'donnees.json');
    this.donnees = { guildes: {} };
    this.minuteur = null;
    fs.mkdirSync(dossier, { recursive: true });
    if (fs.existsSync(this.fichier)) {
      try {
        this.donnees = JSON.parse(fs.readFileSync(this.fichier, 'utf8'));
      } catch (erreur) {
        const copie = `${this.fichier}.illisible-${Date.now()}`;
        fs.copyFileSync(this.fichier, copie);
        console.error(`⚠️ ${this.fichier} est illisible (${erreur.message}). Copie gardée dans ${copie}, on repart de zéro.`);
      }
    }
    this.donnees.guildes ??= {};
  }

  /** Les données d'un serveur Discord, créées au besoin. */
  guilde(id) {
    this.donnees.guildes[id] ??= {};
    return completer(this.donnees.guildes[id], guildeVide());
  }

  /** Demande une sauvegarde : regroupe les écritures rapprochées en une seule, une seconde plus tard. */
  sauver() {
    if (this.minuteur) return;
    this.minuteur = setTimeout(() => {
      this.minuteur = null;
      this.sauverMaintenant();
    }, 1000);
    this.minuteur.unref?.();
  }

  sauverMaintenant() {
    if (this.minuteur) {
      clearTimeout(this.minuteur);
      this.minuteur = null;
    }
    const temporaire = `${this.fichier}.tmp`;
    fs.writeFileSync(temporaire, JSON.stringify(this.donnees, null, 2));
    fs.renameSync(temporaire, this.fichier);
  }
}

module.exports = { Stockage, guildeVide };
