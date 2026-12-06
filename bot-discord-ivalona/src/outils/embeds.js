// Embeds aux couleurs du serveur et réponses d'interaction qui marchent dans tous les cas
// (première réponse, réponse différée ou déjà envoyée).
const { EmbedBuilder, MessageFlags } = require('discord.js');
const { config } = require('../config');

const couleur = (nom) => parseInt((config.couleurs[nom] || config.couleurs.principale).slice(1), 16);

function embed(type = 'principale') {
  return new EmbedBuilder()
    .setColor(couleur(type))
    .setFooter({ text: `${config.serveur.nom} • ${config.serveur.ip}` });
}

const succes = (texte) => embed('succes').setDescription(`✅ ${texte}`);
const erreur = (texte) => embed('erreur').setDescription(`❌ ${texte}`);
const info = (texte) => embed('info').setDescription(texte);

/** Répond à une interaction, quel que soit son état. `ephemere` : seul l'auteur voit la réponse. */
async function repondre(interaction, contenu, { ephemere = true } = {}) {
  const charge = typeof contenu === 'string' ? { content: contenu } : { ...contenu };
  if (interaction.deferred && !interaction.replied) return interaction.editReply(charge);
  if (ephemere) charge.flags = MessageFlags.Ephemeral;
  if (interaction.replied) return interaction.followUp(charge);
  return interaction.reply(charge);
}

const repondreErreur = (interaction, texte) => repondre(interaction, { embeds: [erreur(texte)] });
const repondreSucces = (interaction, texte, options) => repondre(interaction, { embeds: [succes(texte)] }, options);

/** Coupe un texte trop long pour un champ d'embed. */
const couper = (texte, max = 1024) => {
  const t = String(texte ?? '').trim() || '—';
  return t.length > max ? `${t.slice(0, max - 1)}…` : t;
};

/** Remplace les {variables} d'un modèle de texte. */
const remplir = (modele, valeurs) => String(modele).replace(/\{(\w+)\}/g, (tout, cle) => (cle in valeurs ? String(valeurs[cle]) : tout));

module.exports = { couleur, embed, succes, erreur, info, repondre, repondreErreur, repondreSucces, couper, remplir };
