// /maj : met le bot à jour depuis son dépôt GitHub privé (réglé dans config.json → maj, jeton GITHUB_TOKEN du .env).
// Le bot vérifie aussi régulièrement s'il y a du nouveau et prévient dans le salon des logs.
const { ActionRowBuilder, ButtonBuilder, ButtonStyle, MessageFlags, PermissionFlagsBits, SlashCommandBuilder } = require('discord.js');
const { config } = require('../config');
const { embed, erreur, repondre, repondreErreur, couper } = require('../outils/embeds');
const { envoyerLog } = require('../outils/logs');
const maj = require('../outils/maj');

const HEURE = 3_600_000;
let enCours = false;
let derniereErreur = null;

/** Réglages de la mise à jour : config.json → maj et le jeton du .env. ctx.maj les remplace (tests). */
const options = (ctx) => ({
  depot: config.maj?.depot, branche: config.maj?.branche || 'main', jeton: process.env.GITHUB_TOKEN, racine: maj.RACINE, ...(ctx.maj || {}),
});

const estAdmin = (interaction) => Boolean(interaction.memberPermissions?.has(PermissionFlagsBits.Administrator));
const rienAEcrire = (plan) => plan.aJour || plan.ecrire.length + plan.supprimer.length === 0;

function versions(plan) {
  const avant = plan.versionLocale || '?';
  const apres = plan.versionDistante || '?';
  return avant === apres ? `**${apres}** (corrections)` : `**${avant}** → **${apres}**`;
}

function carteMaj(plan) {
  const carte = embed('info').setTitle('🆕 Mise à jour disponible').setDescription(`Version ${versions(plan)}`);
  const notes = plan.nouveautes.map((n) => `**${n.version}**\n${n.texte}`).join('\n\n');
  if (notes) carte.addFields({ name: 'Nouveautés', value: couper(notes) });
  const modifies = plan.ecrire.filter((f) => !f.nouveau).length;
  const ajoutes = plan.ecrire.length - modifies;
  carte.addFields({
    name: 'Fichiers',
    value: `${modifies} modifié(s), ${ajoutes} ajouté(s), ${plan.supprimer.length} supprimé(s)`
      + (plan.dependances ? '\n📦 Les paquets seront réinstallés au redémarrage.' : ''),
  });
  const aSavoir = [];
  if (plan.gardes.length) aSavoir.push(`Changés sur l'hébergeur, gardés tels quels : ${plan.gardes.map((c) => `\`${c}\``).join(', ')}`);
  if (plan.conflitsConfig.length) aSavoir.push(`Tes réglages gardent leur valeur dans config.json : ${plan.conflitsConfig.map((c) => `\`${c}\``).join(', ')}`);
  if (plan.ecrases.length) aSavoir.push(`Changés sur l'hébergeur et remplacés (copie dans data/maj-sauvegarde) : ${plan.ecrases.map((c) => `\`${c}\``).join(', ')}`);
  if (plan.refuse) aSavoir.push('⚠️ Cette version a déjà planté au démarrage une fois : le bot était revenu à la précédente.');
  if (aSavoir.length) carte.addFields({ name: 'À savoir', value: couper(aSavoir.join('\n')) });
  return carte;
}

const commande = {
  data: new SlashCommandBuilder()
    .setName('maj')
    .setDescription('Met le bot à jour depuis son dépôt GitHub (admin)')
    .setDefaultMemberPermissions(PermissionFlagsBits.Administrator),
  async execute(interaction, ctx) {
    if (!estAdmin(interaction)) return repondreErreur(interaction, 'Réservé aux administrateurs du serveur.');
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    let plan;
    try {
      plan = await maj.preparer(options(ctx));
      if (rienAEcrire(plan)) {
        await maj.installer(plan); // rien à écrire : la version vue est seulement notée
        return repondre(interaction, { embeds: [embed('succes').setDescription(`✅ Le bot est à jour : version **${plan.versionDistante ?? '?'}** (${plan.commit.sha.slice(0, 7)}).`)] });
      }
    } catch (e) {
      if (!(e instanceof maj.MajErreur)) throw e;
      return repondreErreur(interaction, e.message);
    }
    const boutons = new ActionRowBuilder().addComponents(
      new ButtonBuilder().setCustomId(`maj:installer:${plan.commit.sha}`).setStyle(ButtonStyle.Success).setLabel('Installer et redémarrer').setEmoji('🔄'),
      new ButtonBuilder().setCustomId('maj:annuler').setStyle(ButtonStyle.Secondary).setLabel('Annuler'),
    );
    return repondre(interaction, { embeds: [carteMaj(plan)], components: [boutons] });
  },
};

async function installer(interaction, ctx, sha) {
  if (enCours) return repondreErreur(interaction, 'Une mise à jour est déjà en cours.');
  enCours = true;
  try {
    await interaction.update({ embeds: [embed('info').setDescription('⏳ Téléchargement et vérification de la nouvelle version…')], components: [] });
    const plan = await maj.preparer(options(ctx));
    if (plan.commit.sha !== sha) {
      return interaction.editReply({ embeds: [erreur('Une version plus récente vient de sortir : relance /maj pour la voir.')] });
    }
    const resultat = await maj.installer(plan, { par: interaction.user.id, guilde: interaction.guildId });
    if (!resultat.redemarrer) return interaction.editReply({ embeds: [embed('succes').setDescription('✅ Le bot est déjà à jour.')] });
    await envoyerLog(interaction.guild, ctx.stockage.guilde(interaction.guildId),
      embed('info').setDescription(`🔄 Mise à jour ${versions(plan)} installée par ${interaction.user}. Redémarrage du bot…`));
    if (!ctx.redemarrer) {
      return interaction.editReply({ embeds: [embed('attention').setDescription(`✅ Version ${versions(plan)} installée. Pour finir, redémarre le bot dans le panneau de l'hébergeur (**Restart**).`)] });
    }
    const lanceur = resultat.lanceur ? '\nLe lanceur du bot a aussi changé : fais un **Restart** dans le panneau quand tu peux.' : '';
    await interaction.editReply({ embeds: [embed('succes').setDescription(`✅ Version ${versions(plan)} installée. Le bot redémarre : la confirmation arrive dans le salon des logs.${lanceur}`)] });
    ctx.redemarrer();
  } catch (e) {
    if (!(e instanceof maj.MajErreur)) throw e;
    await interaction.editReply({ embeds: [erreur(e.message)] });
  } finally {
    enCours = false;
  }
}

async function composants(interaction, ctx, [action, sha]) {
  if (!estAdmin(interaction)) return repondreErreur(interaction, 'Réservé aux administrateurs du serveur.');
  if (action === 'annuler') return interaction.update({ embeds: [embed('neutre').setDescription('Mise à jour annulée.')], components: [] });
  if (action === 'installer') return installer(interaction, ctx, sha);
}

/** Envoie un message dans le salon des logs de chaque serveur (ou d'un seul). */
async function logPartout(ctx, charge, idGuilde = null) {
  const guildes = [...ctx.client.guilds.cache.values()].filter((g) => !idGuilde || g.id === idGuilde);
  for (const guilde of guildes.length ? guildes : ctx.client.guilds.cache.values()) {
    await envoyerLog(guilde, ctx.stockage.guilde(guilde.id), charge);
  }
}

/** Vérifie le dépôt et prévient dans les logs, une fois par nouvelle version. Rend le plan annoncé (ou null). */
async function verifierEtSignaler(ctx) {
  const opts = options(ctx);
  if (!opts.jeton) return null;
  let plan;
  try {
    plan = await maj.preparer(opts);
  } catch (e) {
    if (!(e instanceof maj.MajErreur)) throw e;
    // Un réseau coupé passe tout seul ; un jeton ou un dépôt faux, l'admin doit le savoir (une fois).
    if (['jeton', 'depot', 'acces'].includes(e.type) && derniereErreur !== e.message) {
      derniereErreur = e.message;
      await logPartout(ctx, embed('attention').setDescription(`⚠️ Vérification des mises à jour impossible : ${e.message}`));
    }
    return null;
  }
  derniereErreur = null;
  if (rienAEcrire(plan) || maj.lireEtat(opts.racine)?.signale === plan.commit.sha) return null;
  await logPartout(ctx, { content: 'Tape `/maj` pour l\'installer.', embeds: [carteMaj(plan)] });
  maj.noter(opts.racine, { signale: plan.commit.sha });
  return plan;
}

/** Après un redémarrage : dit dans les logs si la mise à jour a pris, ou si l'ancienne version est revenue. */
async function annoncer(ctx, annonce) {
  if (annonce.type === 'retour') {
    return logPartout(ctx, embed('erreur').setDescription(`⚠️ La version **${annonce.version}** a planté au démarrage : le bot est revenu tout seul à la version **${annonce.ancienne ?? '?'}**. Le détail est dans la console de l'hébergeur.`), annonce.guilde);
  }
  const lignes = [`✅ Bot mis à jour : version **${annonce.ancienne ?? '?'}** → **${annonce.version ?? '?'}**${annonce.par ? `, installée par <@${annonce.par}>` : ''}.`];
  if (annonce.conflits?.length) lignes.push(`Réglages gardés dans config.json : ${annonce.conflits.map((c) => `\`${c}\``).join(', ')}`);
  if (annonce.ecrases?.length) lignes.push(`Remplacés (copie dans data/maj-sauvegarde jusqu'à la prochaine mise à jour) : ${annonce.ecrases.map((c) => `\`${c}\``).join(', ')}`);
  return logPartout(ctx, embed('succes').setDescription(lignes.join('\n')), annonce.guilde);
}

function demarrer(ctx) {
  const opts = options(ctx);
  maj.initialiser(opts.racine);
  const annonce = maj.confirmer(opts.racine); // le bot est prêt : la nouvelle version tient
  if (annonce) annoncer(ctx, annonce).catch((e) => console.warn(`Annonce de mise à jour : ${e.message}`));
  if (!opts.jeton) {
    console.log('ℹ️ Mises à jour par /maj désactivées : ajoute GITHUB_TOKEN=… dans .env pour les activer.');
    return;
  }
  const heures = Number(config.maj?.verificationHeures ?? 6);
  if (!(heures > 0)) return;
  const verifier = () => verifierEtSignaler(ctx).catch((e) => console.warn(`Vérification des mises à jour : ${e.message}`));
  setTimeout(verifier, 60_000).unref();
  setInterval(verifier, heures * HEURE).unref();
}

module.exports = {
  categorie: '🔄 Mises à jour',
  commandes: [commande],
  composants: { maj: composants },
  demarrer,
  verifierEtSignaler,
  annoncer,
  carteMaj,
};
