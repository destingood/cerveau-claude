// /config : les salons et rôles de ton Discord que le bot utilise, réglés sans toucher aux fichiers.
// « /config installer » crée d'un coup les salons qui manquent.
const { ChannelType, MessageFlags, OverwriteType, PermissionFlagsBits, SlashCommandBuilder } = require('discord.js');
const { config } = require('../config');
const { embed, repondre, repondreErreur, repondreSucces } = require('../outils/embeds');
const { refusRole } = require('../outils/permissions');

const P = PermissionFlagsBits;
const TEXTE = [ChannelType.GuildText, ChannelType.GuildAnnouncement];

// Chaque salon réglable : son nom dans /config, les types acceptés, et comment /config installer le crée.
const SALONS = {
  logs: { nom: 'Logs (modération, messages, arrivées)', types: TEXTE, creation: { nom: '📜・logs', groupe: 'staff' } },
  transcripts: { nom: 'Transcripts des tickets', types: TEXTE, creation: { nom: '📁・transcripts', groupe: 'staff' } },
  tickets: { nom: 'Catégorie des tickets', types: [ChannelType.GuildCategory], creation: { nom: '🎫 Tickets', categorie: true } },
  bienvenue: { nom: 'Bienvenue', types: TEXTE, creation: { nom: '👋・bienvenue', groupe: 'public', lectureSeule: true } },
  depart: { nom: 'Départs (sinon le salon de bienvenue)', types: TEXTE },
  suggestions: { nom: 'Suggestions', types: TEXTE, creation: { nom: '💡・suggestions', groupe: 'public', lectureSeule: true } },
  niveaux: { nom: 'Annonces de niveau (sinon le salon du message)', types: TEXTE, creation: { nom: '🆙・niveaux', groupe: 'public', lectureSeule: true } },
  statut: { nom: 'Statut du serveur en direct', types: TEXTE, creation: { nom: '📊・statut', groupe: 'public', lectureSeule: true } },
  compteur: { nom: 'Compteur de joueurs (salon vocal)', types: [ChannelType.GuildVoice], creation: { nom: '🟢 En ligne : …', groupe: 'public', vocal: true } },
};
const ROLES = {
  staff: 'Staff (tickets, modération)',
  auto: 'Donné à l\'arrivée',
  verifie: 'Vérifié (après le règlement)',
};

const data = new SlashCommandBuilder()
  .setName('config')
  .setDescription('Réglages du bot sur ce serveur (admin)')
  .setDefaultMemberPermissions(P.ManageGuild)
  .addSubcommand((s) => s.setName('voir').setDescription('Affiche tous les réglages'))
  .addSubcommand((s) => s.setName('installer').setDescription('Crée automatiquement les salons qui manquent'))
  .addSubcommand((s) => s.setName('salon').setDescription('Choisit un salon utilisé par le bot')
    .addStringOption((o) => o.setName('reglage').setDescription('À quoi sert le salon').setRequired(true)
      .addChoices(...Object.entries(SALONS).map(([value, s]) => ({ name: s.nom, value }))))
    .addChannelOption((o) => o.setName('salon').setDescription('Le salon').setRequired(true)
      .addChannelTypes(...new Set(Object.values(SALONS).flatMap((s) => s.types)))))
  .addSubcommand((s) => s.setName('role').setDescription('Choisit un rôle utilisé par le bot')
    .addStringOption((o) => o.setName('reglage').setDescription('À quoi sert le rôle').setRequired(true)
      .addChoices(...Object.entries(ROLES).map(([value, name]) => ({ name, value }))))
    .addRoleOption((o) => o.setName('role').setDescription('Le rôle').setRequired(true)))
  .addSubcommand((s) => s.setName('recompense').setDescription('Rôle donné en atteignant un niveau (sans rôle : retire la récompense)')
    .addIntegerOption((o) => o.setName('niveau').setDescription('Niveau à atteindre').setRequired(true).setMinValue(1).setMaxValue(500))
    .addRoleOption((o) => o.setName('role').setDescription('Rôle donné')))
  .addSubcommand((s) => s.setName('effacer').setDescription('Retire un réglage de salon ou de rôle')
    .addStringOption((o) => o.setName('reglage').setDescription('Le réglage à retirer').setRequired(true).addChoices(
      ...Object.entries(SALONS).map(([value, s]) => ({ name: `Salon : ${s.nom}`.slice(0, 100), value: `salon:${value}` })),
      ...Object.entries(ROLES).map(([value, name]) => ({ name: `Rôle : ${name}`, value: `role:${value}` })),
    )));

function resume(donnees) {
  const { salons, roles, recompenses } = donnees.config;
  const lignesSalons = Object.entries(SALONS).map(([cle, s]) => `${salons[cle] ? '✅' : '▫️'} **${s.nom}** : ${salons[cle] ? `<#${salons[cle]}>` : 'non réglé'}`);
  const lignesRoles = Object.entries(ROLES).map(([cle, nom]) => `${roles[cle] ? '✅' : '▫️'} **${nom}** : ${roles[cle] ? `<@&${roles[cle]}>` : 'non réglé'}`);
  const lignesRecompenses = Object.entries(recompenses).sort((a, b) => a[0] - b[0]).map(([n, id]) => `Niveau **${n}** → <@&${id}>`);
  return embed()
    .setTitle(`⚙️ Réglages de ${config.serveur.nom}`)
    .addFields(
      { name: '💬 Salons', value: lignesSalons.join('\n') },
      { name: '🎭 Rôles', value: lignesRoles.join('\n') },
      { name: '⭐ Récompenses de niveau', value: lignesRecompenses.join('\n') || 'aucune (`/config recompense`)' },
      { name: '⛏️ Serveur Minecraft (config.json)', value: `\`${config.serveur.ip}\` — ${config.serveur.mode}` },
    );
}

/** Crée les salons non réglés ; renvoie la liste de ce qui a été créé. */
async function installer(guilde, donnees) {
  const moi = guilde.members.me;
  const staff = donnees.config.roles.staff;
  const prive = [
    { id: guilde.roles.everyone.id, type: OverwriteType.Role, deny: [P.ViewChannel] },
    { id: moi.id, type: OverwriteType.Member, allow: [P.ViewChannel, P.SendMessages, P.EmbedLinks, P.AttachFiles, P.ManageChannels] },
    ...(staff ? [{ id: staff, type: OverwriteType.Role, allow: [P.ViewChannel, P.ReadMessageHistory] }] : []),
  ];
  const lectureSeule = [
    { id: guilde.roles.everyone.id, type: OverwriteType.Role, deny: [P.SendMessages], allow: [P.ViewChannel, P.ReadMessageHistory] },
    { id: moi.id, type: OverwriteType.Member, allow: [P.ViewChannel, P.SendMessages, P.EmbedLinks, P.CreatePublicThreads] },
  ];
  const groupes = {};
  const groupe = async (cle) => {
    groupes[cle] ??= await guilde.channels.create({
      name: cle === 'staff' ? '🛡️ Staff' : `⛏️ ${config.serveur.nom}`,
      type: ChannelType.GuildCategory,
      permissionOverwrites: cle === 'staff' ? prive : [],
    });
    return groupes[cle];
  };
  const crees = [];
  for (const [cle, s] of Object.entries(SALONS)) {
    if (!s.creation || (donnees.config.salons[cle] && guilde.channels.cache.has(donnees.config.salons[cle]))) continue;
    const c = s.creation;
    let options;
    if (c.categorie) options = { name: c.nom, type: ChannelType.GuildCategory, permissionOverwrites: prive };
    else if (c.vocal) {
      options = {
        name: c.nom, type: ChannelType.GuildVoice, parent: (await groupe(c.groupe)).id,
        permissionOverwrites: [
          { id: guilde.roles.everyone.id, type: OverwriteType.Role, deny: [P.Connect], allow: [P.ViewChannel] },
          { id: moi.id, type: OverwriteType.Member, allow: [P.ViewChannel, P.Connect, P.ManageChannels] },
        ],
      };
    } else {
      options = { name: c.nom, type: ChannelType.GuildText, parent: (await groupe(c.groupe)).id, permissionOverwrites: c.lectureSeule ? lectureSeule : prive };
    }
    const salon = await guilde.channels.create(options);
    donnees.config.salons[cle] = salon.id;
    crees.push(`${salon} — ${s.nom}`);
  }
  return crees;
}

async function execute(interaction, ctx) {
  const sous = interaction.options.getSubcommand();
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const cfg = donnees.config;

  if (sous === 'voir') return repondre(interaction, { embeds: [resume(donnees)] });

  if (sous === 'installer') {
    if (!interaction.guild.members.me.permissions.has(P.ManageChannels)) return repondreErreur(interaction, 'Il me manque la permission « Gérer les salons ».');
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const crees = await installer(interaction.guild, donnees);
    ctx.stockage.sauver();
    const suite = [
      cfg.roles.staff ? null : '`/config role reglage:Staff` : ton rôle staff (à faire **avant** /config installer pour qu\'il voie les salons privés)',
      cfg.roles.verifie ? null : '`/config role reglage:Vérifié` : le rôle donné après le règlement',
      '`/ticket panneau`, `/verification panneau`, `/roles panneau` dans les salons de ton choix',
    ].filter(Boolean);
    return repondre(interaction, {
      embeds: [embed('succes').setTitle('🛠️ Installation')
        .setDescription(`${crees.length ? `Créé :\n${crees.map((c) => `• ${c}`).join('\n')}` : 'Tous les salons étaient déjà réglés.'}\n\n**Ensuite :**\n${suite.map((s) => `• ${s}`).join('\n')}`)],
    });
  }

  if (sous === 'salon') {
    const cle = interaction.options.getString('reglage');
    const salon = interaction.options.getChannel('salon');
    if (!SALONS[cle].types.includes(salon.type)) {
      const attendu = SALONS[cle].types.includes(ChannelType.GuildCategory) ? 'une catégorie' : SALONS[cle].types.includes(ChannelType.GuildVoice) ? 'un salon vocal' : 'un salon textuel';
      return repondreErreur(interaction, `Pour « ${SALONS[cle].nom} », choisis ${attendu}.`);
    }
    cfg.salons[cle] = salon.id;
    if (cle === 'statut') donnees.statut = { message: null, salon: null };
    ctx.stockage.sauver();
    return repondreSucces(interaction, `**${SALONS[cle].nom}** : ${salon}`);
  }

  if (sous === 'role') {
    const cle = interaction.options.getString('reglage');
    const role = interaction.options.getRole('role');
    if (role.id === interaction.guildId) return repondreErreur(interaction, 'Choisis un vrai rôle, pas @everyone.');
    if (cle !== 'staff') {
      const refus = refusRole(role);
      if (refus) return repondreErreur(interaction, refus);
    }
    cfg.roles[cle] = role.id;
    ctx.stockage.sauver();
    return repondreSucces(interaction, `**${ROLES[cle]}** : ${role}`);
  }

  if (sous === 'recompense') {
    const niveau = interaction.options.getInteger('niveau');
    const role = interaction.options.getRole('role');
    if (!role) {
      delete cfg.recompenses[niveau];
      ctx.stockage.sauver();
      return repondreSucces(interaction, `Plus de récompense au niveau ${niveau}.`);
    }
    const refus = refusRole(role);
    if (refus) return repondreErreur(interaction, refus);
    cfg.recompenses[niveau] = role.id;
    ctx.stockage.sauver();
    return repondreSucces(interaction, `Au niveau **${niveau}**, les membres recevront ${role}.`);
  }

  if (sous === 'effacer') {
    const [type, cle] = interaction.options.getString('reglage').split(':');
    delete cfg[type === 'salon' ? 'salons' : 'roles'][cle];
    ctx.stockage.sauver();
    return repondreSucces(interaction, 'Réglage retiré.');
  }
  return null;
}

module.exports = {
  categorie: '⚙️ Configuration',
  commandes: [{ data, execute }],
  SALONS,
  ROLES,
  installer,
};
