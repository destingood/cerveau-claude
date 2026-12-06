// Images du pack Ivalona (dossier images/, réglées dans config.json → images) : jointes au message
// et affichées dans l'embed avec « attachment:// ». Une adresse https:// est utilisée telle quelle.
const fs = require('node:fs');
const path = require('node:path');
const { AttachmentBuilder } = require('discord.js');
const { config } = require('../config');

const RACINE = path.join(__dirname, '..', '..');
const FORMATS = ['.png', '.jpg', '.jpeg', '.gif', '.webp'];

/** Chemin complet d'une image locale de config.json, ou null pour une adresse web ou une image vide. */
const cheminLocal = (valeur) => (!valeur || /^https?:\/\//.test(valeur) ? null : path.resolve(RACINE, valeur));

/**
 * L'image `nom` de config.images : { url, fichiers }. `url` va dans setImage ou setThumbnail,
 * `fichiers` dans les `files` du message (vide pour une adresse web). Sans image : { url: null, fichiers: [] }.
 */
function image(nom) {
  const valeur = (config.images || {})[nom];
  if (!valeur) return { url: null, fichiers: [] };
  const chemin = cheminLocal(valeur);
  if (!chemin) return { url: valeur, fichiers: [] };
  if (!fs.existsSync(chemin)) return { url: null, fichiers: [] };
  const nomFichier = `${nom}${path.extname(chemin).toLowerCase()}`;
  return { url: `attachment://${nomFichier}`, fichiers: [new AttachmentBuilder(chemin, { name: nomFichier })] };
}

/** Erreurs des images de config.json (fichier absent, format que Discord n'affiche pas). */
function verifierImages(images = {}) {
  const erreurs = [];
  for (const [nom, valeur] of Object.entries(images)) {
    const chemin = cheminLocal(valeur);
    if (!chemin) continue;
    if (!FORMATS.includes(path.extname(chemin).toLowerCase())) erreurs.push(`images.${nom} : format ${path.extname(chemin) || 'inconnu'} (png, jpg, gif ou webp)`);
    else if (!fs.existsSync(chemin)) erreurs.push(`images.${nom} : fichier « ${valeur} » introuvable (mets "" pour ne pas mettre d'image)`);
  }
  return erreurs;
}

module.exports = { image, verifierImages, cheminLocal };
