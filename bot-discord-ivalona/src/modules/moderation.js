// Modération : ban, unban, kick, mute, unmute, avertissements (avec sanctions automatiques), clear,
// slowmode, verrouillage de salon, anti-invitations, et logs des messages supprimés ou modifiés.
const { ChannelType, MessageFlags, PermissionFlagsBits, SlashCommandBuilder } = require('discord.js');
const { config } = require('../config');
const { embed, repondre, repondreErreur, repondreSucces, couper } = require('../outils/embeds');
const { estStaff, refusSanction } = require('../outils/permissions');
const { envoyerLog } = require('../outils/logs');
const { lireDuree, ecrireDuree } = require('../outils/duree');

const P = PermissionFlagsBits;
const MUTE_MAX = 28 * 86_400_000; // limite de Discord
const INVITATION = /(discord\.gg|discord(?:app)?\.com\/invite)\/[\w-]+/i;
const TITRES = { ban: '🔨 Bannissement', unban: '🕊️ Débannissement', kick: '👢 Expulsion', mute: '🔇 Mute', unmute: '🔊 Fin du mute', warn: '⚠️ Avertissement' };

const raison = (interaction) => interaction.options.getString('raison') || 'Aucune raison donnée';

/** Log d'une sanction, et message privé au membre visé (s'il accepte les MP). */
async function journaliser(interaction, ctx, action, utilisateur, motif, details = {}) {
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const carte = embed(action === 'unban' || action === 'unmute' ? 'succes' : 'erreur')
    .setTitle(TITRES[action])
    .addFields(
      { name: 'Membre', value: `${utilisateur} (${utilisateur.tag || utilisateur.id})`, inline: true },
      { name: 'Modérateur', value: `${interaction.user}`, inline: true },
      ...(details.duree ? [{ name: 'Durée', value: details.duree, inline: true }] : []),
      { name: 'Raison', value: couper(motif) },
    )
    .setTimestamp();
  await envoyerLog(interaction.guild, donnees, carte);
}

async function prevenir(utilisateur, action, motif, duree) {
  const verbes = { ban: 'banni', kick: 'expulsé', mute: 'rendu muet', warn: 'averti' };
  if (!verbes[action]) return;
  await utilisateur.send({
    embeds: [embed('erreur').setTitle(`${TITRES[action]} — ${config.serveur.nom}`)
      .setDescription(`Tu as été **${verbes[action]}**${duree ? ` pour **${duree}**` : ''}.\n**Raison :** ${motif}\n\nTu peux contester dans un ticket.`)],
  }).catch(() => null);
}

/** Le membre visé, ou une réponse d'erreur déjà envoyée (null). */
async function cibleValide(interaction, action, { obligatoire = true } = {}) {
  const utilisateur = interaction.options.getUser('membre');
  const membre = await interaction.guild.members.fetch(utilisateur.id).catch(() => null);
  if (!membre) {
    if (obligatoire) await repondreErreur(interaction, 'Ce membre n\'est pas sur le serveur.');
    return obligatoire ? null : { utilisateur, membre: null };
  }
  const refus = refusSanction(interaction.member, membre, action);
  if (refus) {
    await repondreErreur(interaction, refus);
    return null;
  }
  return { utilisateur, membre };
}

// ------------------------------------------------------------------------------- sanctions
const optionMembre = (o) => o.setName('membre').setDescription('Le membre visé').setRequired(true);
const optionRaison = (o) => o.setName('raison').setDescription('La raison').setMaxLength(500);

const ban = {
  data: new SlashCommandBuilder().setName('ban').setDescription('Bannit un membre').setDefaultMemberPermissions(P.BanMembers)
    .addUserOption(optionMembre).addStringOption(optionRaison)
    .addIntegerOption((o) => o.setName('effacer_messages').setDescription('Effacer ses messages récents').addChoices(
      { name: 'Non', value: 0 }, { name: 'Dernière heure', value: 3600 }, { name: 'Dernières 24 h', value: 86_400 }, { name: '7 derniers jours', value: 604_800 })),
  async execute(interaction, ctx) {
    const cible = await cibleValide(interaction, 'ban', { obligatoire: false });
    if (!cible) return null;
    const motif = raison(interaction);
    if (cible.membre) await prevenir(cible.utilisateur, 'ban', motif);
    await interaction.guild.bans.create(cible.utilisateur.id, {
      reason: `${motif} — par ${interaction.user.tag}`, deleteMessageSeconds: interaction.options.getInteger('effacer_messages') || 0,
    });
    await journaliser(interaction, ctx, 'ban', cible.utilisateur, motif);
    return repondre(interaction, { embeds: [embed('erreur').setDescription(`🔨 **${cible.utilisateur.tag}** a été banni. Raison : ${motif}`)] }, { ephemere: false });
  },
};

const unban = {
  data: new SlashCommandBuilder().setName('unban').setDescription('Débannit un utilisateur').setDefaultMemberPermissions(P.BanMembers)
    .addStringOption((o) => o.setName('id').setDescription('Identifiant Discord de l\'utilisateur').setRequired(true))
    .addStringOption(optionRaison),
  async execute(interaction, ctx) {
    const id = interaction.options.getString('id').replace(/\D/g, '');
    const bannissement = id && await interaction.guild.bans.fetch(id).catch(() => null);
    if (!bannissement) return repondreErreur(interaction, 'Aucun bannissement pour cet identifiant.');
    const motif = raison(interaction);
    await interaction.guild.bans.remove(id, `${motif} — par ${interaction.user.tag}`);
    await journaliser(interaction, ctx, 'unban', bannissement.user, motif);
    return repondreSucces(interaction, `**${bannissement.user.tag}** est débanni.`, { ephemere: false });
  },
};

const kick = {
  data: new SlashCommandBuilder().setName('kick').setDescription('Expulse un membre').setDefaultMemberPermissions(P.KickMembers)
    .addUserOption(optionMembre).addStringOption(optionRaison),
  async execute(interaction, ctx) {
    const cible = await cibleValide(interaction, 'kick');
    if (!cible) return null;
    const motif = raison(interaction);
    await prevenir(cible.utilisateur, 'kick', motif);
    await cible.membre.kick(`${motif} — par ${interaction.user.tag}`);
    await journaliser(interaction, ctx, 'kick', cible.utilisateur, motif);
    return repondre(interaction, { embeds: [embed('erreur').setDescription(`👢 **${cible.utilisateur.tag}** a été expulsé. Raison : ${motif}`)] }, { ephemere: false });
  },
};

const mute = {
  data: new SlashCommandBuilder().setName('mute').setDescription('Rend un membre muet pour une durée').setDefaultMemberPermissions(P.ModerateMembers)
    .addUserOption(optionMembre)
    .addStringOption((o) => o.setName('duree').setDescription('Durée : 10m, 1h, 1h30, 2j… (28 j au plus)').setRequired(true))
    .addStringOption(optionRaison),
  async execute(interaction, ctx) {
    const duree = lireDuree(interaction.options.getString('duree'));
    if (!duree || duree < 5000 || duree > MUTE_MAX) return repondreErreur(interaction, 'Durée invalide : écris par exemple 10m, 1h, 1h30 ou 2j (28 jours au plus).');
    const cible = await cibleValide(interaction, 'mute');
    if (!cible) return null;
    const motif = raison(interaction);
    await cible.membre.timeout(duree, `${motif} — par ${interaction.user.tag}`);
    await prevenir(cible.utilisateur, 'mute', motif, ecrireDuree(duree));
    await journaliser(interaction, ctx, 'mute', cible.utilisateur, motif, { duree: ecrireDuree(duree) });
    return repondre(interaction, { embeds: [embed('erreur').setDescription(`🔇 ${cible.membre} est muet pour **${ecrireDuree(duree)}**. Raison : ${motif}`)] }, { ephemere: false });
  },
};

const unmute = {
  data: new SlashCommandBuilder().setName('unmute').setDescription('Rend la parole à un membre').setDefaultMemberPermissions(P.ModerateMembers)
    .addUserOption(optionMembre).addStringOption(optionRaison),
  async execute(interaction, ctx) {
    const cible = await cibleValide(interaction, 'mute');
    if (!cible) return null;
    if (!cible.membre.isCommunicationDisabled()) return repondreErreur(interaction, 'Ce membre n\'est pas muet.');
    const motif = raison(interaction);
    await cible.membre.timeout(null, `${motif} — par ${interaction.user.tag}`);
    await journaliser(interaction, ctx, 'unmute', cible.utilisateur, motif);
    return repondreSucces(interaction, `${cible.membre} peut de nouveau parler.`, { ephemere: false });
  },
};

// ------------------------------------------------------------------------- avertissements
/** Sanction automatique prévue pour ce nombre d'avertissements, appliquée ; renvoie son texte ou null. */
async function sanctionAutomatique(interaction, ctx, membre, nombre) {
  const regle = (config.moderation.sanctionsAuto || []).find((r) => r.avertissements === nombre);
  if (!regle) return null;
  const motif = `Sanction automatique : ${nombre} avertissements`;
  try {
    if (regle.action === 'mute') {
      const duree = Math.min(lireDuree(regle.duree) || 3_600_000, MUTE_MAX);
      if (!membre.moderatable) return null;
      await membre.timeout(duree, motif);
      await prevenir(membre.user, 'mute', motif, ecrireDuree(duree));
      await journaliser(interaction, ctx, 'mute', membre.user, motif, { duree: ecrireDuree(duree) });
      return `🔇 muet pour ${ecrireDuree(duree)}`;
    }
    if (regle.action === 'kick' && membre.kickable) {
      await prevenir(membre.user, 'kick', motif);
      await membre.kick(motif);
      await journaliser(interaction, ctx, 'kick', membre.user, motif);
      return '👢 expulsé';
    }
    if (regle.action === 'ban' && membre.bannable) {
      await prevenir(membre.user, 'ban', motif);
      await membre.ban({ reason: motif });
      await journaliser(interaction, ctx, 'ban', membre.user, motif);
      return '🔨 banni';
    }
  } catch (e) {
    console.warn(`Sanction automatique impossible : ${e.message}`);
  }
  return null;
}

const warn = {
  data: new SlashCommandBuilder().setName('warn').setDescription('Avertissements').setDefaultMemberPermissions(P.ModerateMembers)
    .addSubcommand((s) => s.setName('ajouter').setDescription('Avertit un membre').addUserOption(optionMembre)
      .addStringOption((o) => o.setName('raison').setDescription('La raison').setRequired(true).setMaxLength(500)))
    .addSubcommand((s) => s.setName('liste').setDescription('Avertissements d\'un membre').addUserOption(optionMembre))
    .addSubcommand((s) => s.setName('retirer').setDescription('Retire un avertissement').addUserOption(optionMembre)
      .addIntegerOption((o) => o.setName('numero').setDescription('Numéro donné par /warn liste').setRequired(true).setMinValue(1)))
    .addSubcommand((s) => s.setName('effacer').setDescription('Efface tous les avertissements d\'un membre').addUserOption(optionMembre)),
  async execute(interaction, ctx) {
    const sous = interaction.options.getSubcommand();
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const utilisateur = interaction.options.getUser('membre');
    const liste = donnees.avertissements[utilisateur.id] ||= [];

    if (sous === 'ajouter') {
      const cible = await cibleValide(interaction, 'warn');
      if (!cible) return null;
      const motif = raison(interaction);
      liste.push({ numero: ++donnees.compteurAvertissements, raison: motif, moderateur: interaction.user.id, date: Date.now() });
      ctx.stockage.sauver();
      await prevenir(utilisateur, 'warn', motif);
      await journaliser(interaction, ctx, 'warn', utilisateur, motif);
      const auto = await sanctionAutomatique(interaction, ctx, cible.membre, liste.length);
      return repondre(interaction, { embeds: [embed('attention').setDescription(
        `⚠️ ${utilisateur} a reçu un avertissement (**${liste.length}** au total). Raison : ${motif}${auto ? `\nSanction automatique : ${auto}` : ''}`)] }, { ephemere: false });
    }
    if (sous === 'liste') {
      if (!liste.length) return repondreSucces(interaction, `${utilisateur} n'a aucun avertissement.`);
      const lignes = liste.map((a) => `**#${a.numero}** — <t:${Math.floor(a.date / 1000)}:d> par <@${a.moderateur}>\n${couper(a.raison, 200)}`);
      return repondre(interaction, { embeds: [embed('attention').setTitle(`⚠️ Avertissements de ${utilisateur.tag} (${liste.length})`).setDescription(couper(lignes.join('\n\n'), 4000))] });
    }
    if (sous === 'retirer') {
      const numero = interaction.options.getInteger('numero');
      const index = liste.findIndex((a) => a.numero === numero);
      if (index < 0) return repondreErreur(interaction, `Pas d'avertissement n°${numero} pour ce membre.`);
      liste.splice(index, 1);
      ctx.stockage.sauver();
      return repondreSucces(interaction, `Avertissement n°${numero} retiré (${liste.length} restant).`);
    }
    if (sous === 'effacer') {
      donnees.avertissements[utilisateur.id] = [];
      ctx.stockage.sauver();
      return repondreSucces(interaction, `Tous les avertissements de ${utilisateur} sont effacés.`);
    }
    return null;
  },
};

// ------------------------------------------------------------------------------ salons
const clear = {
  data: new SlashCommandBuilder().setName('clear').setDescription('Supprime des messages récents').setDefaultMemberPermissions(P.ManageMessages)
    .addIntegerOption((o) => o.setName('nombre').setDescription('Combien (1 à 100)').setRequired(true).setMinValue(1).setMaxValue(100))
    .addUserOption((o) => o.setName('membre').setDescription('Seulement les messages de ce membre')),
  async execute(interaction, ctx) {
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const nombre = interaction.options.getInteger('nombre');
    const membre = interaction.options.getUser('membre');
    let messages = await interaction.channel.messages.fetch({ limit: 100 });
    if (membre) messages = messages.filter((m) => m.author.id === membre.id);
    const supprimes = await interaction.channel.bulkDelete([...messages.values()].slice(0, nombre), true);
    await envoyerLog(interaction.guild, ctx.stockage.guilde(interaction.guildId), embed('neutre')
      .setDescription(`🧹 ${interaction.user} a supprimé ${supprimes.size} message(s) dans ${interaction.channel}${membre ? ` (de ${membre})` : ''}.`));
    const vieux = Math.min(nombre, messages.size) - supprimes.size;
    return repondreSucces(interaction, `${supprimes.size} message(s) supprimé(s).${vieux > 0 ? ` ${vieux} avaient plus de 14 jours : Discord ne permet pas de les effacer en masse.` : ''}`);
  },
};

const slowmode = {
  data: new SlashCommandBuilder().setName('slowmode').setDescription('Mode lent d\'un salon').setDefaultMemberPermissions(P.ManageChannels)
    .addIntegerOption((o) => o.setName('secondes').setDescription('Délai entre deux messages (0 = désactivé)').setRequired(true).setMinValue(0).setMaxValue(21_600))
    .addChannelOption((o) => o.setName('salon').setDescription('Salon (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText)),
  async execute(interaction) {
    const salon = interaction.options.getChannel('salon') || interaction.channel;
    const secondes = interaction.options.getInteger('secondes');
    await salon.setRateLimitPerUser(secondes, `Par ${interaction.user.tag}`);
    return repondreSucces(interaction, secondes ? `Mode lent de ${ecrireDuree(secondes * 1000)} dans ${salon}.` : `Mode lent désactivé dans ${salon}.`);
  },
};

function commandeVerrou(nom, verrouiller) {
  return {
    data: new SlashCommandBuilder().setName(nom)
      .setDescription(verrouiller ? 'Empêche les membres d\'écrire dans un salon' : 'Rouvre un salon verrouillé')
      .setDefaultMemberPermissions(P.ManageChannels)
      .addChannelOption((o) => o.setName('salon').setDescription('Salon (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText))
      .addStringOption(optionRaison),
    async execute(interaction, ctx) {
      const salon = interaction.options.getChannel('salon') || interaction.channel;
      await salon.permissionOverwrites.edit(interaction.guild.roles.everyone, { SendMessages: verrouiller ? false : null });
      const texte = verrouiller ? `🔒 Salon verrouillé par le staff. ${raison(interaction)}` : '🔓 Salon rouvert.';
      await salon.send({ embeds: [embed(verrouiller ? 'erreur' : 'succes').setDescription(texte)] });
      await envoyerLog(interaction.guild, ctx.stockage.guilde(interaction.guildId), embed('neutre').setDescription(`${verrouiller ? '🔒' : '🔓'} ${salon} par ${interaction.user}.`));
      return repondreSucces(interaction, verrouiller ? `${salon} est verrouillé.` : `${salon} est rouvert.`);
    },
  };
}

// --------------------------------------------------------------------------- événements
async function antiInvitations(message, ctx) {
  if (!config.moderation.antiInvitations || !message.inGuild() || message.author.bot || !INVITATION.test(message.content)) return;
  const donnees = ctx.stockage.guilde(message.guildId);
  if (estStaff(message.member, donnees) || donnees.tickets.ouverts[message.channelId]) return;
  await message.delete().catch(() => null);
  const avis = await message.channel.send({ content: `${message.author}`, embeds: [embed('erreur').setDescription('🚫 Les invitations vers d\'autres serveurs Discord sont interdites.')] }).catch(() => null);
  setTimeout(() => avis?.delete().catch(() => null), 6000);
  await envoyerLog(message.guild, donnees, embed('erreur').setTitle('🚫 Invitation supprimée')
    .setDescription(`${message.author} dans ${message.channel}\n\`\`\`${couper(message.content, 900)}\`\`\``));
}

async function messageSupprime(message, ctx) {
  if (message.partial || !message.inGuild() || message.author?.bot) return;
  if (!message.content && !message.attachments.size) return;
  const fichiers = message.attachments.map((a) => a.name).join(', ');
  await envoyerLog(message.guild, ctx.stockage.guilde(message.guildId), embed('erreur').setTitle('🗑️ Message supprimé')
    .setDescription(`De ${message.author} dans ${message.channel}`)
    .addFields(
      { name: 'Contenu', value: couper(message.content || '(aucun texte)') },
      ...(fichiers ? [{ name: 'Pièces jointes', value: couper(fichiers) }] : []),
    )
    .setTimestamp());
}

async function messageModifie(avant, apres, ctx) {
  if (avant.partial || !apres.inGuild() || apres.author?.bot || avant.content === apres.content) return;
  await envoyerLog(apres.guild, ctx.stockage.guilde(apres.guildId), embed('info').setTitle('✏️ Message modifié')
    .setDescription(`De ${apres.author} dans ${apres.channel} — [voir](${apres.url})`)
    .addFields({ name: 'Avant', value: couper(avant.content) }, { name: 'Après', value: couper(apres.content) })
    .setTimestamp());
}

module.exports = {
  categorie: '🛡️ Modération',
  commandes: [ban, unban, kick, mute, unmute, warn, clear, slowmode, commandeVerrou('verrouiller', true), commandeVerrou('deverrouiller', false)],
  evenements: { messageCreate: antiInvitations, messageDelete: messageSupprime, messageUpdate: messageModifie },
  INVITATION,
};
