// Arrivées et départs (messages façon Minecraft, rôle automatique) et vérification : un bouton
// « J'accepte le règlement », avec pseudo Minecraft vérifié chez Mojang si on le souhaite.
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, ChannelType, LabelBuilder, MessageFlags, ModalBuilder,
  PermissionFlagsBits, SlashCommandBuilder, TextInputBuilder, TextInputStyle, time, TimestampStyles,
} = require('discord.js');
const { config } = require('../config');
const { embed, repondreErreur, repondreSucces, remplir } = require('../outils/embeds');
const { envoyerLog } = require('../outils/logs');
const { refusRole } = require('../outils/permissions');
const { pseudoValide, profilMojang, images } = require('../outils/mojang');
const { image } = require('../outils/images');

const V = config.verification;
const hasard = (liste) => liste[Math.floor(Math.random() * liste.length)];

// ------------------------------------------------------------------------- arrivées et départs
async function arrivee(membre, ctx) {
  const donnees = ctx.stockage.guilde(membre.guild.id);
  const { salons, roles } = donnees.config;
  if (roles.auto) {
    const role = membre.guild.roles.cache.get(roles.auto);
    if (role && !refusRole(role)) await membre.roles.add(role, 'Rôle automatique à l\'arrivée').catch(() => null);
  }
  const salon = salons.bienvenue && membre.guild.channels.cache.get(salons.bienvenue);
  if (salon?.isTextBased()) {
    const valeurs = { membre: `${membre}`, pseudo: membre.user.username, serveur: config.serveur.nom, ip: config.serveur.ip, nombre: membre.guild.memberCount };
    const carte = embed().setTitle(config.bienvenue.titre).setDescription(remplir(config.bienvenue.message, valeurs))
      .setThumbnail(membre.user.displayAvatarURL({ size: 256 })).setTimestamp();
    const visuel = image('accueil');
    if (visuel.url) carte.setImage(visuel.url);
    await salon.send({
      content: `${membre}`,
      embeds: [carte],
      files: visuel.fichiers,
      allowedMentions: { users: [membre.id] },
    }).catch((e) => console.warn(`Bienvenue : ${e.message}`));
  }
  await envoyerLog(membre.guild, donnees, embed('succes').setTitle('📥 Arrivée')
    .setDescription(`${membre} (${membre.user.tag})\nCompte créé ${time(membre.user.createdAt, TimestampStyles.RelativeTime)}`)
    .setThumbnail(membre.user.displayAvatarURL()));
}

async function depart(membre, ctx) {
  const donnees = ctx.stockage.guilde(membre.guild.id);
  const { salons } = donnees.config;
  const id = salons.depart || salons.bienvenue;
  const salon = id && membre.guild.channels.cache.get(id);
  if (salon?.isTextBased()) {
    const texte = remplir(hasard(config.bienvenue.messagesDepart), { pseudo: membre.user.username });
    await salon.send({ embeds: [embed('neutre').setDescription(`💀 ${texte}`)] }).catch(() => null);
  }
  await envoyerLog(membre.guild, donnees, embed('erreur').setTitle('📤 Départ')
    .setDescription(`${membre.user.tag} (${membre.id})${membre.joinedAt ? `\nArrivé ${time(membre.joinedAt, TimestampStyles.RelativeTime)}` : ''}`));
}

// ------------------------------------------------------------------------------- vérification
function panneauVerification() {
  const carte = embed()
    .setTitle(V.titre)
    .setDescription(`${V.regles.map((r, i) => `**${i + 1}.** ${r}`).join('\n')}\n\nClique sur le bouton pour accéder au serveur.`);
  const visuel = image('banniere');
  if (visuel.url) carte.setImage(visuel.url);
  const bouton = new ButtonBuilder().setCustomId('verif:accepter').setLabel(V.texteBouton).setEmoji('✅').setStyle(ButtonStyle.Success);
  return { embeds: [carte], components: [new ActionRowBuilder().addComponents(bouton)], files: visuel.fichiers };
}

const formulairePseudo = () => new ModalBuilder().setCustomId('verif:pseudo').setTitle('Vérification').addLabelComponents(
  new LabelBuilder().setLabel('Ton pseudo Minecraft').setDescription(`Celui avec lequel tu joues sur ${config.serveur.nom}`).setTextInputComponent(
    new TextInputBuilder().setCustomId('pseudo').setStyle(TextInputStyle.Short).setMinLength(3).setMaxLength(16).setRequired(true)),
);

/** Vérifie et enregistre un pseudo : { profil } ou { erreur }. */
async function lierPseudo(membre, pseudo, ctx) {
  if (!pseudoValide(pseudo)) return { erreur: 'Un pseudo Minecraft fait 3 à 16 caractères : lettres, chiffres et _.' };
  let profil = { name: pseudo, id: null };
  if (V.verifierPseudoMojang) {
    try {
      profil = await profilMojang(pseudo);
    } catch {
      profil = { name: pseudo, id: null }; // Mojang en panne : on accepte le pseudo tel quel.
    }
    if (!profil) return { erreur: `Aucun compte Minecraft Java ne s'appelle \`${pseudo}\`. Vérifie l'orthographe.` };
  }
  const donnees = ctx.stockage.guilde(membre.guild.id);
  donnees.profils[membre.id] = { pseudo: profil.name, uuid: profil.id, lieLe: Date.now() };
  ctx.stockage.sauver();
  if (V.renommerAvecPseudo && membre.manageable && membre.displayName !== profil.name) {
    await membre.setNickname(profil.name, 'Pseudo Minecraft lié').catch(() => null);
  }
  return { profil };
}

/** Donne le rôle vérifié (et retire le rôle d'arrivée) : null si c'est fait, sinon la raison de l'échec. */
async function verifier(interaction, ctx) {
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const { roles } = donnees.config;
  const role = roles.verifie && interaction.guild.roles.cache.get(roles.verifie);
  if (!role) return 'La vérification n\'est pas encore configurée : un admin doit lancer `/config role reglage:Vérifié`.';
  const refus = refusRole(role);
  if (refus) return refus;
  await interaction.member.roles.add(role, 'Règlement accepté');
  if (roles.auto && roles.auto !== role.id) await interaction.member.roles.remove(roles.auto, 'Vérifié').catch(() => null);
  await envoyerLog(interaction.guild, donnees, embed('succes').setDescription(`✅ ${interaction.user} a accepté le règlement.`));
  return null;
}

async function composants(interaction, ctx, [action]) {
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const idVerifie = donnees.config.roles.verifie;
  if (action === 'accepter') {
    if (idVerifie && interaction.member.roles.cache.has(idVerifie)) return repondreErreur(interaction, 'Tu es déjà vérifié 😉');
    if (V.demanderPseudo && !donnees.profils[interaction.user.id]) return interaction.showModal(formulairePseudo());
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const echec = await verifier(interaction, ctx);
    if (echec) return repondreErreur(interaction, echec);
    return repondreSucces(interaction, `Bienvenue sur ${config.serveur.nom} ! Tous les salons sont maintenant ouverts.`);
  }
  if (action === 'pseudo') {
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const { erreur } = await lierPseudo(interaction.member, interaction.fields.getTextInputValue('pseudo').trim(), ctx);
    if (erreur) return repondreErreur(interaction, erreur);
    const echec = await verifier(interaction, ctx);
    if (echec) return repondreErreur(interaction, `Pseudo enregistré, mais : ${echec}`);
    return repondreSucces(interaction, `Bienvenue sur ${config.serveur.nom}, **${donnees.profils[interaction.user.id].pseudo}** ! Tous les salons sont maintenant ouverts.`);
  }
  return null;
}

// ----------------------------------------------------------------------------------- commandes
const verification = {
  data: new SlashCommandBuilder()
    .setName('verification')
    .setDescription('Vérification des nouveaux membres')
    .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
    .addSubcommand((s) => s.setName('panneau').setDescription('Publie le règlement avec le bouton « J\'accepte »')
      .addChannelOption((o) => o.setName('salon').setDescription('Salon du règlement (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText))),
  async execute(interaction, ctx) {
    const salon = interaction.options.getChannel('salon') || interaction.channel;
    await salon.send(panneauVerification());
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const rappel = donnees.config.roles.verifie ? '' : '\n\nÀ faire ensuite : `/config role reglage:Vérifié` pour choisir le rôle donné.';
    return repondreSucces(interaction, `Règlement publié dans ${salon}.${rappel}`);
  },
};

const lier = {
  data: new SlashCommandBuilder()
    .setName('lier')
    .setDescription('Lie ton pseudo Minecraft à ton compte Discord')
    .addStringOption((o) => o.setName('pseudo').setDescription('Ton pseudo Minecraft Java').setRequired(true).setMinLength(3).setMaxLength(16)),
  async execute(interaction, ctx) {
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const { erreur, profil } = await lierPseudo(interaction.member, interaction.options.getString('pseudo').trim(), ctx);
    if (erreur) return repondreErreur(interaction, erreur);
    const carte = embed('succes').setDescription(`✅ Pseudo Minecraft lié : **${profil.name}**`);
    if (profil.id) carte.setThumbnail(images(profil.id).tete);
    return interaction.editReply({ embeds: [carte] });
  },
};

module.exports = {
  categorie: '👋 Bienvenue',
  commandes: [verification, lier],
  composants: { verif: composants },
  evenements: { guildMemberAdd: arrivee, guildMemberRemove: depart },
  panneauVerification,
};
