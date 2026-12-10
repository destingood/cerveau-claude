// Lit config.json (réglages fixes du bot : serveur Minecraft, couleurs, types de tickets, textes…).
// Les salons et rôles de ton Discord ne sont pas ici : ils se règlent avec /config, sans toucher aux fichiers.
const fs = require('node:fs');
const path = require('node:path');

const FICHIER = path.join(__dirname, '..', 'config.json');

/** Liste les erreurs de config.json qui empêcheraient le bot de marcher (vide = tout va bien). */
function verifierConfig(config) {
  const erreurs = [];
  const exiger = (condition, message) => { if (!condition) erreurs.push(message); };

  exiger(config.serveur && typeof config.serveur.ip === 'string' && config.serveur.ip.trim(),
    'serveur.ip doit être l\'adresse du serveur Minecraft (ex. play.ivalona.fr)');
  for (const [nom, valeur] of Object.entries(config.couleurs || {})) {
    exiger(/^#[0-9a-f]{6}$/i.test(valeur), `couleurs.${nom} doit être une couleur du type #FFAA00`);
  }
  const types = config.tickets?.types || [];
  exiger(types.length >= 1 && types.length <= 25, 'tickets.types doit contenir entre 1 et 25 types');
  const ids = new Set();
  for (const type of types) {
    exiger(/^[a-z0-9-]{1,20}$/.test(type.id || ''), `ticket « ${type.nom} » : id en minuscules sans espace (20 caractères max)`);
    exiger(!ids.has(type.id), `ticket « ${type.id} » : id déjà utilisé`);
    ids.add(type.id);
    exiger(type.nom && type.nom.length <= 80, `ticket « ${type.id} » : nom obligatoire (80 caractères max)`);
    const questions = type.questions || [];
    exiger(questions.length <= 5, `ticket « ${type.id} » : 5 questions au plus (limite de Discord)`);
    for (const q of questions) {
      exiger(q.label && q.label.length <= 45, `ticket « ${type.id} » : la question « ${q.label} » dépasse 45 caractères`);
      exiger(['court', 'long'].includes(q.style), `ticket « ${type.id} » : style « court » ou « long » pour « ${q.label} »`);
    }
  }
  for (const regle of config.moderation?.sanctionsAuto || []) {
    exiger(['mute', 'kick', 'ban'].includes(regle.action), `sanctionsAuto : action « ${regle.action} » inconnue (mute, kick ou ban)`);
  }
  const niveaux = config.niveaux || {};
  exiger(niveaux.xpMin >= 1 && niveaux.xpMax >= niveaux.xpMin, 'niveaux.xpMin et niveaux.xpMax : 1 ≤ xpMin ≤ xpMax');
  if (config.maj) {
    exiger(/^[\w.-]+\/[\w.-]+$/.test(config.maj.depot || ''), 'maj.depot doit être « propriétaire/dépôt » (ex. destingood/bot-ivalona)');
    exiger(typeof config.maj.branche === 'string' && config.maj.branche.trim(), 'maj.branche : la branche suivie (ex. main)');
    exiger(Number(config.maj.verificationHeures) >= 0, 'maj.verificationHeures : nombre d\'heures entre deux vérifications (0 = jamais)');
  }
  exiger((config.verification?.regles || []).join('\n').length <= 3500, 'verification.regles : texte trop long pour un message (3 500 caractères max)');
  const { verifierImages } = require('./outils/images'); // ici : outils/images lit lui-même ce module
  erreurs.push(...verifierImages(config.images));
  return erreurs;
}

const config = JSON.parse(fs.readFileSync(FICHIER, 'utf8'));

module.exports = { config, verifierConfig };
