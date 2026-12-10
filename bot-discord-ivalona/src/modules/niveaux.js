// Niveaux : de l'XP à chaque message (une fois par minute au plus), des phases OneBlock à débloquer,
// des rôles en récompense (/config recompense), /rang, /classement et /xp pour le staff.
const { PermissionFlagsBits, SlashCommandBuilder } = require('discord.js');
const { config } = require('../config');
const { embed, repondre, repondreErreur, repondreSucces, remplir } = require('../outils/embeds');
const { refusRole } = require('../outils/permissions');
const { niveauDepuisXp, phase, barre, classement } = require('../outils/niveaux');

const N = config.niveaux;
const PAR_PAGE = 10;
const profilXp = (donnees, id) => (donnees.xp[id] ||= { xp: 0, messages: 0, dernier: 0 });

/** Donne les rôles de récompense jusqu'à ce niveau (ceux qui manquent). */
async function recompenser(membre, niveau, donnees) {
  for (const [seuil, idRole] of Object.entries(donnees.config.recompenses)) {
    if (niveau < Number(seuil) || membre.roles.cache.has(idRole)) continue;
    const role = membre.guild.roles.cache.get(idRole);
    if (role && !refusRole(role)) await membre.roles.add(role, `Récompense du niveau ${seuil}`).catch(() => null);
  }
}

async function annoncerNiveau(message, donnees, avant, apres) {
  const lignes = [remplir(N.messageNiveau, { membre: `${message.author}`, niveau: apres })];
  const ancienne = phase(avant, N.phases);
  const nouvelle = phase(apres, N.phases);
  if (nouvelle && nouvelle !== ancienne) lignes.push(remplir(N.messagePhase, { phase: nouvelle.nom }));
  const salon = (donnees.config.salons.niveaux && message.guild.channels.cache.get(donnees.config.salons.niveaux)) || message.channel;
  await salon.send({ content: lignes.join('\n'), allowedMentions: { users: [message.author.id] } }).catch(() => null);
}

/** XP gagnée par un message. Exporté pour les tests. */
async function gagnerXp(message, ctx, maintenant = Date.now()) {
  if (!N.actif || !message.inGuild() || message.author.bot || N.salonsIgnores.includes(message.channelId)) return null;
  const donnees = ctx.stockage.guilde(message.guildId);
  const profil = profilXp(donnees, message.author.id);
  profil.messages += 1;
  if (maintenant - profil.dernier < N.delaiSecondes * 1000) {
    ctx.stockage.sauver();
    return null;
  }
  const avant = niveauDepuisXp(profil.xp).niveau;
  profil.xp += N.xpMin + Math.floor(Math.random() * (N.xpMax - N.xpMin + 1));
  profil.dernier = maintenant;
  ctx.stockage.sauver();
  const apres = niveauDepuisXp(profil.xp).niveau;
  if (apres > avant) {
    await annoncerNiveau(message, donnees, avant, apres);
    if (message.member) await recompenser(message.member, apres, donnees);
  }
  return { avant, apres };
}

const rang = {
  data: new SlashCommandBuilder().setName('rang').setDescription('Ton niveau, ta phase OneBlock et ta place au classement')
    .addUserOption((o) => o.setName('membre').setDescription('Un autre membre')),
  async execute(interaction, ctx) {
    const utilisateur = interaction.options.getUser('membre') || interaction.user;
    if (utilisateur.bot) return repondreErreur(interaction, 'Les bots ne gagnent pas d\'XP.');
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const profil = donnees.xp[utilisateur.id] || { xp: 0, messages: 0 };
    const { niveau, xpDansNiveau, xpRequis } = niveauDepuisXp(profil.xp);
    const place = classement(donnees.xp).find((c) => c.id === utilisateur.id)?.rang;
    const carte = embed()
      .setTitle(`⭐ ${utilisateur.displayName || utilisateur.username}`)
      .setThumbnail(utilisateur.displayAvatarURL({ size: 256 }))
      .addFields(
        { name: 'Niveau', value: `**${niveau}**`, inline: true },
        { name: 'Phase', value: phase(niveau, N.phases)?.nom || '—', inline: true },
        { name: 'Classement', value: place ? `#${place}` : '—', inline: true },
        { name: 'Progression', value: `${barre(xpDansNiveau / xpRequis)}\n${xpDansNiveau} / ${xpRequis} XP (total ${profil.xp} XP)` },
        { name: 'Messages', value: String(profil.messages || 0), inline: true },
      );
    return repondre(interaction, { embeds: [carte] }, { ephemere: false });
  },
};

const classementCmd = {
  data: new SlashCommandBuilder().setName('classement').setDescription('Les membres les plus actifs')
    .addIntegerOption((o) => o.setName('page').setDescription('Page du classement').setMinValue(1)),
  async execute(interaction, ctx) {
    const liste = classement(ctx.stockage.guilde(interaction.guildId).xp);
    if (!liste.length) return repondreErreur(interaction, 'Personne n\'a encore d\'XP. À vos claviers !');
    const pages = Math.ceil(liste.length / PAR_PAGE);
    const page = Math.min(interaction.options.getInteger('page') || 1, pages);
    const medailles = ['🥇', '🥈', '🥉'];
    const lignes = liste.slice((page - 1) * PAR_PAGE, page * PAR_PAGE).map((c) => {
      const { niveau } = niveauDepuisXp(c.xp);
      return `${medailles[c.rang - 1] || `**${c.rang}.**`} <@${c.id}> — niveau **${niveau}** (${c.xp} XP)`;
    });
    const carte = embed().setTitle(`🏆 Classement de ${config.serveur.nom}`).setDescription(lignes.join('\n'))
      .setFooter({ text: `Page ${page}/${pages} • ${config.serveur.nom}` });
    return repondre(interaction, { embeds: [carte] }, { ephemere: false });
  },
};

const xp = {
  data: new SlashCommandBuilder().setName('xp').setDescription('Gérer l\'XP des membres').setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
    .addSubcommand((s) => s.setName('donner').setDescription('Donne de l\'XP')
      .addUserOption((o) => o.setName('membre').setDescription('Le membre').setRequired(true))
      .addIntegerOption((o) => o.setName('quantite').setDescription('XP à donner').setRequired(true).setMinValue(1).setMaxValue(1_000_000)))
    .addSubcommand((s) => s.setName('retirer').setDescription('Retire de l\'XP')
      .addUserOption((o) => o.setName('membre').setDescription('Le membre').setRequired(true))
      .addIntegerOption((o) => o.setName('quantite').setDescription('XP à retirer').setRequired(true).setMinValue(1).setMaxValue(1_000_000)))
    .addSubcommand((s) => s.setName('reinitialiser').setDescription('Remet l\'XP d\'un membre à zéro')
      .addUserOption((o) => o.setName('membre').setDescription('Le membre').setRequired(true))),
  async execute(interaction, ctx) {
    const sous = interaction.options.getSubcommand();
    const utilisateur = interaction.options.getUser('membre');
    if (utilisateur.bot) return repondreErreur(interaction, 'Les bots ne gagnent pas d\'XP.');
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const profil = profilXp(donnees, utilisateur.id);
    const quantite = interaction.options.getInteger('quantite') || 0;
    if (sous === 'donner') profil.xp += quantite;
    else if (sous === 'retirer') profil.xp = Math.max(0, profil.xp - quantite);
    else profil.xp = 0;
    ctx.stockage.sauver();
    const { niveau } = niveauDepuisXp(profil.xp);
    const membre = await interaction.guild.members.fetch(utilisateur.id).catch(() => null);
    if (membre) await recompenser(membre, niveau, donnees);
    return repondreSucces(interaction, `${utilisateur} a maintenant **${profil.xp} XP** (niveau ${niveau}).`);
  },
};

module.exports = {
  categorie: '⭐ Niveaux',
  commandes: [rang, classementCmd, xp],
  evenements: { messageCreate: gagnerXp },
  gagnerXp,
};
