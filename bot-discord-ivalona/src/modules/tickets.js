// Tickets de support : un panneau à boutons (un par type de demande), un formulaire, un salon privé
// entre le membre et le staff, prise en charge, ajout de membres, fermeture avec transcript HTML.
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, ChannelType, LabelBuilder, MessageFlags, ModalBuilder, OverwriteType,
  PermissionFlagsBits, SlashCommandBuilder, TextInputBuilder, TextInputStyle,
} = require('discord.js');
const { config } = require('../config');
const { embed, repondre, repondreErreur, repondreSucces, couper } = require('../outils/embeds');
const { estStaff } = require('../outils/permissions');
const { envoyerLog } = require('../outils/logs');
const { fabriquerTranscript } = require('../outils/transcript');
const { ecrireDuree } = require('../outils/duree');
const { image } = require('../outils/images');

const P = PermissionFlagsBits;
const typeTicket = (id) => config.tickets.types.find((t) => t.id === id);
const enCreation = new Set(); // membres dont le ticket est en train d'être créé (double clic)
const ticketsDe = (donnees, idMembre) => Object.entries(donnees.tickets.ouverts).filter(([, t]) => t.auteur === idMembre);

// ------------------------------------------------------------------------------------- panneau
function panneau() {
  const types = config.tickets.types;
  const carte = embed()
    .setTitle(config.tickets.titrePanneau)
    .setDescription(config.tickets.textePanneau)
    .addFields(types.map((t) => ({ name: `${t.emoji || '🎫'} ${t.nom}`, value: t.description || '​', inline: true })));
  const visuel = image('tickets');
  if (visuel.url) carte.setImage(visuel.url);
  const lignes = [];
  for (let i = 0; i < types.length; i += 5) {
    lignes.push(new ActionRowBuilder().addComponents(types.slice(i, i + 5).map((t) => {
      const bouton = new ButtonBuilder().setCustomId(`ticket:ouvrir:${t.id}`).setLabel(t.nom).setStyle(ButtonStyle.Secondary);
      if (t.emoji) bouton.setEmoji(t.emoji);
      return bouton;
    })));
  }
  return { embeds: [carte], components: lignes, files: visuel.fichiers };
}

function formulaire(type) {
  const modal = new ModalBuilder().setCustomId(`ticket:creer:${type.id}`).setTitle(couper(`${type.emoji || ''} ${type.nom}`.trim(), 45));
  modal.addLabelComponents(type.questions.map((q) => {
    const champ = new TextInputBuilder()
      .setCustomId(q.id)
      .setStyle(q.style === 'long' ? TextInputStyle.Paragraph : TextInputStyle.Short)
      .setRequired(q.requis !== false)
      .setMaxLength(Math.min(q.max || 1000, 4000));
    if (q.placeholder) champ.setPlaceholder(q.placeholder);
    return new LabelBuilder().setLabel(q.label).setTextInputComponent(champ);
  }));
  return modal;
}

const boutonsTicket = (pris) => new ActionRowBuilder().addComponents(
  new ButtonBuilder().setCustomId('ticket:reclamer').setStyle(ButtonStyle.Primary)
    .setLabel(pris ? `Pris en charge par ${pris}`.slice(0, 80) : 'Prendre en charge').setEmoji('🙋').setDisabled(Boolean(pris)),
  new ButtonBuilder().setCustomId('ticket:fermer').setStyle(ButtonStyle.Danger).setLabel('Fermer').setEmoji('🔒'),
);

// ------------------------------------------------------------------------------------ création
async function creerTicket(interaction, ctx, type, reponses) {
  if (enCreation.has(interaction.user.id)) return repondreErreur(interaction, 'Ton ticket est déjà en cours de création.');
  enCreation.add(interaction.user.id);
  try {
    return await creerSalon(interaction, ctx, type, reponses);
  } finally {
    enCreation.delete(interaction.user.id);
  }
}

async function creerSalon(interaction, ctx, type, reponses) {
  const guilde = interaction.guild;
  const donnees = ctx.stockage.guilde(guilde.id);
  const existants = ticketsDe(donnees, interaction.user.id);
  if (existants.length >= config.tickets.maxParMembre) {
    return repondreErreur(interaction, `Tu as déjà un ticket ouvert : <#${existants[0][0]}>. Ferme-le avant d'en ouvrir un autre.`);
  }
  const roleStaff = donnees.config.roles.staff && guilde.roles.cache.get(donnees.config.roles.staff);
  const categorie = donnees.config.salons.tickets && guilde.channels.cache.get(donnees.config.salons.tickets);
  const numero = ++donnees.tickets.compteur;
  const autorise = [P.ViewChannel, P.SendMessages, P.ReadMessageHistory, P.AttachFiles, P.EmbedLinks];
  const permissions = [
    { id: guilde.roles.everyone.id, type: OverwriteType.Role, deny: [P.ViewChannel] },
    { id: interaction.user.id, type: OverwriteType.Member, allow: autorise },
    { id: guilde.members.me.id, type: OverwriteType.Member, allow: [...autorise, P.ManageChannels, P.ManageMessages] },
  ];
  if (roleStaff) permissions.push({ id: roleStaff.id, type: OverwriteType.Role, allow: [...autorise, P.ManageMessages] });

  const salon = await guilde.channels.create({
    name: `${type.id}-${String(numero).padStart(4, '0')}`,
    type: ChannelType.GuildText,
    parent: categorie?.type === ChannelType.GuildCategory ? categorie.id : null,
    topic: `Ticket ${type.nom} de ${interaction.user.tag} (${interaction.user.id})`,
    permissionOverwrites: permissions,
  });
  donnees.tickets.ouverts[salon.id] = {
    numero, type: type.id, auteur: interaction.user.id, ouvertLe: Date.now(), reclamePar: null, reponses,
  };
  ctx.stockage.sauver();

  const accueil = embed()
    .setTitle(`${type.emoji || '🎫'} ${type.nom} — ticket n°${numero}`)
    .setDescription(config.tickets.messageAccueil)
    .setAuthor({ name: interaction.user.tag, iconURL: interaction.user.displayAvatarURL() })
    .addFields(type.questions.filter((q) => reponses[q.id]).map((q) => ({ name: q.label, value: couper(reponses[q.id]) })))
    .setTimestamp();
  await salon.send({
    content: `${interaction.user}${roleStaff ? ` ${roleStaff}` : ''}`,
    embeds: [accueil],
    components: [boutonsTicket(null)],
    allowedMentions: { users: [interaction.user.id], roles: roleStaff ? [roleStaff.id] : [] },
  });
  await envoyerLog(guilde, donnees, embed('info').setTitle('🎫 Ticket ouvert')
    .setDescription(`${salon} — ${type.nom} — par ${interaction.user} (n°${numero})`));
  return repondreSucces(interaction, `Ton ticket est ouvert : ${salon}`);
}

// ----------------------------------------------------------------------------------- fermeture
async function fermerTicket(salon, ctx, fermePar, raison = 'Aucune raison donnée') {
  const donnees = ctx.stockage.guilde(salon.guild.id);
  const ticket = donnees.tickets.ouverts[salon.id];
  if (!ticket) return false;
  delete donnees.tickets.ouverts[salon.id];
  ctx.stockage.sauver();
  await salon.send({ embeds: [embed('attention').setDescription(`🔒 Ticket fermé par ${fermePar}. Suppression du salon dans 5 secondes…`)] });

  const type = typeTicket(ticket.type);
  const transcript = await fabriquerTranscript(salon, `${type?.nom || ticket.type} • ouvert par ${ticket.auteur} • fermé par ${fermePar.tag || fermePar.id}`);
  const resume = embed('neutre')
    .setTitle(`📁 Ticket n°${ticket.numero} fermé`)
    .addFields(
      { name: 'Type', value: type?.nom || ticket.type, inline: true },
      { name: 'Ouvert par', value: `<@${ticket.auteur}>`, inline: true },
      { name: 'Fermé par', value: `${fermePar}`, inline: true },
      { name: 'Pris en charge par', value: ticket.reclamePar ? `<@${ticket.reclamePar}>` : 'personne', inline: true },
      { name: 'Durée', value: ecrireDuree(Date.now() - ticket.ouvertLe), inline: true },
      { name: 'Messages', value: String(transcript.nombre), inline: true },
      { name: 'Raison', value: couper(raison) },
    )
    .setTimestamp();
  await envoyerLog(salon.guild, donnees, { embeds: [resume], files: [transcript.fichier] }, 'transcripts');
  const auteur = await ctx.client.users.fetch(ticket.auteur).catch(() => null);
  await auteur?.send({ content: `Ton ticket sur **${salon.guild.name}** est fermé. Voici sa copie :`, embeds: [resume], files: [transcript.fichier] })
    .catch(() => null); // Messages privés fermés : tant pis.
  setTimeout(() => salon.delete(`Ticket fermé par ${fermePar.tag || fermePar.id}`).catch(() => null), 5000);
  return true;
}

// ---------------------------------------------------------------------------------- composants
async function composants(interaction, ctx, [action, argument]) {
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const ticket = donnees.tickets.ouverts[interaction.channelId];

  if (action === 'ouvrir') {
    const type = typeTicket(argument);
    if (!type) return repondreErreur(interaction, 'Ce type de ticket n\'existe plus : demande au staff de republier le panneau.');
    const existants = ticketsDe(donnees, interaction.user.id);
    if (existants.length >= config.tickets.maxParMembre) {
      return repondreErreur(interaction, `Tu as déjà un ticket ouvert : <#${existants[0][0]}>.`);
    }
    if (!type.questions?.length) {
      await interaction.deferReply({ flags: MessageFlags.Ephemeral });
      return creerTicket(interaction, ctx, type, {});
    }
    return interaction.showModal(formulaire(type));
  }
  if (action === 'creer') {
    const type = typeTicket(argument);
    if (!type) return repondreErreur(interaction, 'Ce type de ticket n\'existe plus.');
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const reponses = Object.fromEntries(type.questions.map((q) => [q.id, interaction.fields.getTextInputValue(q.id) || '']));
    return creerTicket(interaction, ctx, type, reponses);
  }
  if (!ticket) return repondreErreur(interaction, 'Ce ticket est déjà fermé.');

  if (action === 'reclamer') {
    if (!estStaff(interaction.member, donnees)) return repondreErreur(interaction, 'Seul le staff peut prendre en charge un ticket.');
    if (ticket.reclamePar) return repondreErreur(interaction, `Déjà pris en charge par <@${ticket.reclamePar}>.`);
    ticket.reclamePar = interaction.user.id;
    ctx.stockage.sauver();
    await interaction.update({ components: [boutonsTicket(interaction.member.displayName)] });
    return interaction.followUp({ embeds: [embed('info').setDescription(`🙋 ${interaction.user} prend en charge ce ticket.`)] });
  }
  if (action === 'fermer') {
    if (ticket.auteur !== interaction.user.id && !estStaff(interaction.member, donnees)) {
      return repondreErreur(interaction, 'Seuls l\'auteur du ticket et le staff peuvent le fermer.');
    }
    const confirmation = new ActionRowBuilder().addComponents(
      new ButtonBuilder().setCustomId('ticket:confirmer').setStyle(ButtonStyle.Danger).setLabel('Oui, fermer'),
      new ButtonBuilder().setCustomId('ticket:annuler').setStyle(ButtonStyle.Secondary).setLabel('Annuler'),
    );
    return repondre(interaction, { embeds: [embed('attention').setDescription('Fermer ce ticket ? Une copie sera gardée.')], components: [confirmation] });
  }
  if (action === 'annuler') return interaction.update({ embeds: [embed('neutre').setDescription('Fermeture annulée.')], components: [] });
  if (action === 'confirmer') {
    await interaction.update({ embeds: [embed('neutre').setDescription('Fermeture en cours…')], components: [] });
    return fermerTicket(interaction.channel, ctx, interaction.user);
  }
  return null;
}

// ------------------------------------------------------------------------------------ commande
const commande = {
  data: new SlashCommandBuilder()
    .setName('ticket')
    .setDescription('Tickets de support')
    .addSubcommand((s) => s.setName('panneau').setDescription('Publie le panneau d\'ouverture des tickets (admin)')
      .addChannelOption((o) => o.setName('salon').setDescription('Salon du panneau (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText)))
    .addSubcommand((s) => s.setName('ajouter').setDescription('Ajoute un membre à ce ticket (staff)')
      .addUserOption((o) => o.setName('membre').setDescription('Membre à ajouter').setRequired(true)))
    .addSubcommand((s) => s.setName('retirer').setDescription('Retire un membre de ce ticket (staff)')
      .addUserOption((o) => o.setName('membre').setDescription('Membre à retirer').setRequired(true)))
    .addSubcommand((s) => s.setName('renommer').setDescription('Renomme ce ticket (staff)')
      .addStringOption((o) => o.setName('nom').setDescription('Nouveau nom').setRequired(true).setMaxLength(90)))
    .addSubcommand((s) => s.setName('fermer').setDescription('Ferme ce ticket')
      .addStringOption((o) => o.setName('raison').setDescription('Raison de la fermeture').setMaxLength(500))),

  async execute(interaction, ctx) {
    const sous = interaction.options.getSubcommand();
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const staff = estStaff(interaction.member, donnees);

    if (sous === 'panneau') {
      if (!interaction.memberPermissions.has(P.ManageGuild)) return repondreErreur(interaction, 'Il faut la permission « Gérer le serveur ».');
      const salon = interaction.options.getChannel('salon') || interaction.channel;
      await salon.send(panneau());
      const conseils = [];
      if (!donnees.config.roles.staff) conseils.push('règle le rôle staff : `/config role reglage:Staff`');
      if (!donnees.config.salons.tickets) conseils.push('choisis une catégorie : `/config salon reglage:Catégorie des tickets`');
      if (!donnees.config.salons.transcripts && !donnees.config.salons.logs) conseils.push('choisis où ranger les transcripts : `/config salon reglage:Transcripts`');
      return repondreSucces(interaction, `Panneau publié dans ${salon}.${conseils.length ? `\n\nÀ faire ensuite :\n- ${conseils.join('\n- ')}` : ''}`);
    }

    const ticket = donnees.tickets.ouverts[interaction.channelId];
    if (!ticket) return repondreErreur(interaction, 'Cette commande se lance dans le salon d\'un ticket.');

    if (sous === 'fermer') {
      if (ticket.auteur !== interaction.user.id && !staff) return repondreErreur(interaction, 'Seuls l\'auteur du ticket et le staff peuvent le fermer.');
      await repondre(interaction, { embeds: [embed('neutre').setDescription('Fermeture en cours…')] });
      return fermerTicket(interaction.channel, ctx, interaction.user, interaction.options.getString('raison') || undefined);
    }
    if (!staff) return repondreErreur(interaction, 'Réservé au staff.');
    const cible = interaction.options.getUser('membre');
    if (sous === 'ajouter') {
      await interaction.channel.permissionOverwrites.edit(cible.id, { ViewChannel: true, SendMessages: true, ReadMessageHistory: true, AttachFiles: true });
      return repondre(interaction, { embeds: [embed('succes').setDescription(`➕ ${cible} a été ajouté au ticket.`)] }, { ephemere: false });
    }
    if (sous === 'retirer') {
      if (cible.id === ticket.auteur) return repondreErreur(interaction, 'L\'auteur du ticket ne peut pas en être retiré.');
      await interaction.channel.permissionOverwrites.delete(cible.id);
      return repondre(interaction, { embeds: [embed('neutre').setDescription(`➖ ${cible} a été retiré du ticket.`)] }, { ephemere: false });
    }
    if (sous === 'renommer') {
      await interaction.channel.setName(interaction.options.getString('nom'));
      return repondreSucces(interaction, 'Ticket renommé (Discord limite à 2 renommages toutes les 10 minutes).');
    }
    return null;
  },
};

/** Un salon de ticket supprimé à la main : on l'oublie. */
function salonSupprime(salon, ctx) {
  if (!salon.guild) return;
  const donnees = ctx.stockage.guilde(salon.guild.id);
  if (donnees.tickets.ouverts[salon.id]) {
    delete donnees.tickets.ouverts[salon.id];
    ctx.stockage.sauver();
  }
}

module.exports = {
  categorie: '🎫 Tickets',
  commandes: [commande],
  composants: { ticket: composants },
  evenements: { channelDelete: salonSupprime },
  panneau,
  formulaire,
  fermerTicket,
};
