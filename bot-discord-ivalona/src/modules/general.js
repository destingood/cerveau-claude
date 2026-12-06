// Commandes générales : aide, ping, infos serveur et membre, sondage, annonce.
const {
  ActionRowBuilder, ChannelType, LabelBuilder, ModalBuilder, PermissionFlagsBits, SlashCommandBuilder,
  StringSelectMenuBuilder, TextInputBuilder, TextInputStyle, time, TimestampStyles,
} = require('discord.js');
const { config } = require('../config');
const { embed, repondre, repondreErreur, repondreSucces, couper } = require('../outils/embeds');
const { estStaff } = require('../outils/permissions');
const { niveauDepuisXp } = require('../outils/niveaux');
const { image } = require('../outils/images');

const annoncesEnAttente = new Map(); // id du membre → réglages de l'annonce en cours d'écriture

/** Lignes d'aide d'un module : une par commande ou sous-commande. */
function lignesAide(module) {
  const lignes = [];
  for (const commande of module.commandes || []) {
    const json = commande.data.toJSON();
    const cadenas = json.default_member_permissions ? ' 🔒' : '';
    const sous = (json.options || []).filter((o) => o.type === 1);
    if (sous.length === 0) lignes.push(`**/${json.name}**${cadenas} — ${json.description}`);
    for (const s of sous) lignes.push(`**/${json.name} ${s.name}**${cadenas} — ${s.description}`);
  }
  return lignes;
}

const aide = {
  data: new SlashCommandBuilder().setName('aide').setDescription('Toutes les commandes du bot, par catégorie'),
  async execute(interaction, ctx) {
    const modules = ctx.modules.filter((m) => (m.commandes || []).length);
    const accueil = embed()
      .setTitle(`📖 Aide — ${config.serveur.nom}`)
      .setDescription(`Choisis une catégorie dans le menu.\n🔒 = réservé au staff.\n\n🌍 IP du serveur : \`${config.serveur.ip}\``)
      .addFields(modules.map((m) => ({ name: m.categorie, value: `${lignesAide(m).length} commande(s)`, inline: true })));
    const menu = new StringSelectMenuBuilder()
      .setCustomId('aide:categorie')
      .setPlaceholder('Choisis une catégorie')
      .addOptions(modules.map((m) => ({ label: m.categorie.replace(/^\S+\s/, ''), value: m.categorie, emoji: m.categorie.split(' ')[0] })));
    const visuel = image('aide');
    if (visuel.url) accueil.setImage(visuel.url);
    await repondre(interaction, { embeds: [accueil], components: [new ActionRowBuilder().addComponents(menu)], files: visuel.fichiers });
  },
};

async function composantAide(interaction, ctx) {
  const module = ctx.modules.find((m) => m.categorie === interaction.values?.[0]);
  if (!module) return;
  const page = embed().setTitle(module.categorie).setDescription(couper(lignesAide(module).join('\n'), 4000));
  const visuel = image('aide'); // la pièce jointe reste sur le message : l'image garde sa place sur chaque page
  if (visuel.url) page.setImage(visuel.url);
  await interaction.update({ embeds: [page] });
}

const ping = {
  data: new SlashCommandBuilder().setName('ping').setDescription('Latence du bot'),
  async execute(interaction, ctx) {
    await repondre(interaction, { embeds: [embed('info').setDescription(`🏓 Pong ! Latence avec Discord : **${Math.round(ctx.client.ws.ping)} ms**`)] });
  },
};

const serveur = {
  data: new SlashCommandBuilder().setName('serveur').setDescription('Informations sur le serveur Discord'),
  async execute(interaction) {
    const g = interaction.guild;
    const salons = g.channels.cache;
    const fiche = embed()
      .setTitle(`🏰 ${g.name}`)
      .setThumbnail(g.iconURL({ size: 256 }))
      .addFields(
        { name: '👑 Propriétaire', value: `<@${g.ownerId}>`, inline: true },
        { name: '📅 Créé', value: time(g.createdAt, TimestampStyles.RelativeTime), inline: true },
        { name: '👥 Membres', value: String(g.memberCount), inline: true },
        { name: '💬 Salons', value: `${salons.filter((s) => s.isTextBased() && !s.isVoiceBased()).size} textuels • ${salons.filter((s) => s.isVoiceBased()).size} vocaux`, inline: true },
        { name: '🎭 Rôles', value: String(g.roles.cache.size - 1), inline: true },
        { name: '🚀 Boosts', value: `${g.premiumSubscriptionCount || 0} (niveau ${g.premiumTier})`, inline: true },
        { name: '⛏️ Serveur Minecraft', value: `\`${config.serveur.ip}\` — ${config.serveur.mode} (${config.serveur.edition})` },
      );
    await repondre(interaction, { embeds: [fiche] }, { ephemere: false });
  },
};

const membre = {
  data: new SlashCommandBuilder()
    .setName('membre')
    .setDescription('Fiche d\'un membre : arrivée, rôles, pseudo Minecraft, niveau')
    .addUserOption((o) => o.setName('membre').setDescription('Le membre (toi par défaut)')),
  async execute(interaction, ctx) {
    const utilisateur = interaction.options.getUser('membre') || interaction.user;
    const cible = await interaction.guild.members.fetch(utilisateur.id).catch(() => null);
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const profil = donnees.profils[utilisateur.id];
    const xp = donnees.xp[utilisateur.id]?.xp || 0;
    const fiche = embed()
      .setTitle(`👤 ${cible?.displayName || utilisateur.username}`)
      .setThumbnail(utilisateur.displayAvatarURL({ size: 256 }))
      .addFields(
        { name: 'Compte créé', value: time(utilisateur.createdAt, TimestampStyles.RelativeTime), inline: true },
        { name: 'Arrivé sur le serveur', value: cible?.joinedAt ? time(cible.joinedAt, TimestampStyles.RelativeTime) : '—', inline: true },
        { name: '⛏️ Pseudo Minecraft', value: profil ? `\`${profil.pseudo}\`` : 'non lié (`/lier`)', inline: true },
        { name: '⭐ Niveau', value: `${niveauDepuisXp(xp).niveau} (${xp} XP)`, inline: true },
      );
    if (cible) {
      const roles = cible.roles.cache.filter((r) => r.id !== interaction.guildId).sort((a, b) => b.position - a.position).map((r) => `${r}`);
      fiche.addFields({ name: `🎭 Rôles (${roles.length})`, value: couper(roles.slice(0, 20).join(' ') || 'aucun') });
    }
    if (estStaff(interaction.member, donnees)) {
      const avertissements = donnees.avertissements[utilisateur.id]?.length || 0;
      fiche.addFields({ name: '⚠️ Avertissements (visible par le staff)', value: String(avertissements), inline: true });
    }
    await repondre(interaction, { embeds: [fiche] });
  },
};

const sondage = {
  data: new SlashCommandBuilder()
    .setName('sondage')
    .setDescription('Crée un sondage Discord')
    .setDefaultMemberPermissions(PermissionFlagsBits.ManageMessages)
    .addStringOption((o) => o.setName('question').setDescription('La question').setRequired(true).setMaxLength(300))
    .addStringOption((o) => o.setName('reponses').setDescription('Les réponses séparées par | (ex. Oui | Non | Peut-être)').setRequired(true))
    .addIntegerOption((o) => o.setName('duree_heures').setDescription('Durée en heures (24 par défaut)').setMinValue(1).setMaxValue(768))
    .addBooleanOption((o) => o.setName('choix_multiple').setDescription('Plusieurs réponses possibles')),
  async execute(interaction) {
    const reponses = interaction.options.getString('reponses').split('|').map((r) => r.trim()).filter(Boolean);
    if (reponses.length < 2 || reponses.length > 10) return repondreErreur(interaction, 'Il faut entre 2 et 10 réponses, séparées par |.');
    if (reponses.some((r) => r.length > 55)) return repondreErreur(interaction, 'Chaque réponse fait 55 caractères au plus.');
    await interaction.reply({
      poll: {
        question: { text: interaction.options.getString('question') },
        answers: reponses.map((text) => ({ text })),
        duration: interaction.options.getInteger('duree_heures') || 24,
        allowMultiselect: interaction.options.getBoolean('choix_multiple') || false,
      },
    });
  },
};

const annonce = {
  data: new SlashCommandBuilder()
    .setName('annonce')
    .setDescription('Écrit une annonce mise en forme (un formulaire s\'ouvre)')
    .setDefaultMemberPermissions(PermissionFlagsBits.ManageMessages)
    .addChannelOption((o) => o.setName('salon').setDescription('Salon de l\'annonce').setRequired(true)
      .addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement))
    .addStringOption((o) => o.setName('mention').setDescription('Qui prévenir').addChoices(
      { name: 'Personne', value: 'aucune' }, { name: '@everyone', value: 'everyone' }, { name: '@here', value: 'here' }))
    .addRoleOption((o) => o.setName('role').setDescription('Rôle à mentionner'))
    .addAttachmentOption((o) => o.setName('image').setDescription('Image sous l\'annonce')),
  async execute(interaction) {
    const image = interaction.options.getAttachment('image');
    if (image && !image.contentType?.startsWith('image/')) return repondreErreur(interaction, 'Le fichier joint doit être une image.');
    annoncesEnAttente.set(interaction.user.id, {
      salon: interaction.options.getChannel('salon').id,
      mention: interaction.options.getString('mention') || 'aucune',
      role: interaction.options.getRole('role')?.id || null,
      image: image?.url || null,
    });
    const formulaire = new ModalBuilder().setCustomId('annonce:envoyer').setTitle('Nouvelle annonce').addLabelComponents(
      new LabelBuilder().setLabel('Titre').setTextInputComponent(
        new TextInputBuilder().setCustomId('titre').setStyle(TextInputStyle.Short).setMaxLength(256).setRequired(true)),
      new LabelBuilder().setLabel('Message').setDescription('Les retours à la ligne sont gardés.').setTextInputComponent(
        new TextInputBuilder().setCustomId('message').setStyle(TextInputStyle.Paragraph).setMaxLength(4000).setRequired(true)),
    );
    await interaction.showModal(formulaire);
  },
};

async function composantAnnonce(interaction) {
  const reglages = annoncesEnAttente.get(interaction.user.id);
  if (!reglages) return repondreErreur(interaction, 'Annonce expirée : relance /annonce.');
  annoncesEnAttente.delete(interaction.user.id);
  const salon = interaction.guild.channels.cache.get(reglages.salon);
  if (!salon) return repondreErreur(interaction, 'Ce salon n\'existe plus.');
  const carte = embed()
    .setTitle(interaction.fields.getTextInputValue('titre'))
    .setDescription(interaction.fields.getTextInputValue('message'))
    .setAuthor({ name: interaction.member.displayName, iconURL: interaction.user.displayAvatarURL() })
    .setTimestamp();
  if (reglages.image) carte.setImage(reglages.image);
  const mentions = [];
  if (reglages.mention !== 'aucune') mentions.push(`@${reglages.mention}`);
  if (reglages.role) mentions.push(`<@&${reglages.role}>`);
  const message = await salon.send({
    content: mentions.join(' ') || undefined,
    embeds: [carte],
    allowedMentions: { parse: reglages.mention !== 'aucune' ? ['everyone'] : [], roles: reglages.role ? [reglages.role] : [] },
  });
  await repondreSucces(interaction, `Annonce publiée : ${message.url}`);
}

module.exports = {
  categorie: 'ℹ️ Général',
  commandes: [aide, ping, serveur, membre, sondage, annonce],
  composants: { aide: composantAide, annonce: composantAnnonce },
};
