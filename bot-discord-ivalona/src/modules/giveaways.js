// Giveaways : un bouton pour participer, tirage au sort automatique à la fin (même après un
// redémarrage du bot), relance du tirage, rôle requis en option.
const crypto = require('node:crypto');
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, ChannelType, MessageFlags, PermissionFlagsBits, SlashCommandBuilder,
} = require('discord.js');
const { embed, repondreErreur, repondreSucces, repondre } = require('../outils/embeds');
const { lireDuree } = require('../outils/duree');
const { envoyerLog } = require('../outils/logs');

const VERIFICATION_MS = 15_000;
const tirages = new Set(); // giveaways en cours de tirage : pas deux tirages à la fois

/** Tire `nombre` gagnants au hasard, sans doublon. */
function tirer(participants, nombre) {
  const reste = [...new Set(participants)];
  for (let i = reste.length - 1; i > 0; i--) {
    const j = crypto.randomInt(i + 1);
    [reste[i], reste[j]] = [reste[j], reste[i]];
  }
  return reste.slice(0, nombre);
}

function carteGiveaway(gw) {
  const fin = Math.floor(gw.fin / 1000);
  const lignes = [
    gw.description || null,
    gw.termine
      ? `**Gagnant(s) :** ${gw.gagnantsTires.length ? gw.gagnantsTires.map((id) => `<@${id}>`).join(', ') : 'personne (aucun participant)'}`
      : `Clique sur 🎉 pour participer !\n**Fin :** <t:${fin}:R> (<t:${fin}:f>)`,
    `**Gagnants :** ${gw.gagnants} • **Participants :** ${gw.participants.length}`,
    gw.roleRequis ? `**Réservé au rôle :** <@&${gw.roleRequis}>` : null,
    `**Organisé par :** <@${gw.hote}>`,
  ];
  return embed(gw.termine ? 'neutre' : 'principale')
    .setTitle(`🎁 ${gw.prix}${gw.termine ? ' — terminé' : ''}`)
    .setDescription(lignes.filter(Boolean).join('\n'));
}

const boutonGiveaway = (gw) => new ActionRowBuilder().addComponents(new ButtonBuilder()
  .setCustomId('gw:participer').setEmoji('🎉').setStyle(gw.termine ? ButtonStyle.Secondary : ButtonStyle.Success)
  .setLabel(gw.termine ? 'Terminé' : `Participer (${gw.participants.length})`).setDisabled(Boolean(gw.termine)));

/** Termine un giveaway : tirage parmi les participants encore sur le serveur, annonce, log. */
async function terminer(ctx, guilde, idMessage, options = {}) {
  if (tirages.has(idMessage)) return [];
  tirages.add(idMessage);
  try {
    return await tirage(ctx, guilde, idMessage, options);
  } finally {
    tirages.delete(idMessage);
  }
}

async function tirage(ctx, guilde, idMessage, { nombre } = {}) {
  const donnees = ctx.stockage.guilde(guilde.id);
  const gw = donnees.giveaways[idMessage];
  if (!gw) return null;
  const candidats = tirer(gw.participants, gw.participants.length);
  const gagnants = [];
  for (const id of candidats) {
    if (gagnants.length >= (nombre || gw.gagnants)) break;
    if (await guilde.members.fetch(id).catch(() => null)) gagnants.push(id);
  }
  gw.termine = true;
  gw.gagnantsTires = gagnants;
  ctx.stockage.sauver();
  const salon = guilde.channels.cache.get(gw.salon);
  const message = await salon?.messages.fetch(idMessage).catch(() => null);
  await message?.edit({ embeds: [carteGiveaway(gw)], components: [boutonGiveaway(gw)] }).catch(() => null);
  if (salon) {
    const texte = gagnants.length
      ? `🎉 Félicitations ${gagnants.map((id) => `<@${id}>`).join(', ')} ! Vous gagnez **${gw.prix}** ! Ouvrez un ticket pour le récupérer.`
      : `😢 Personne n'a participé au giveaway **${gw.prix}**.`;
    await salon.send({ content: texte, allowedMentions: { users: gagnants }, ...(message ? { reply: { messageReference: message.id, failIfNotExists: false } } : {}) }).catch(() => null);
  }
  await envoyerLog(guilde, donnees, embed('info').setDescription(`🎁 Giveaway « ${gw.prix} » terminé. Gagnant(s) : ${gagnants.map((id) => `<@${id}>`).join(', ') || 'aucun'}`));
  return gagnants;
}

async function verifierFins(ctx) {
  for (const guilde of ctx.client.guilds.cache.values()) {
    const donnees = ctx.stockage.guilde(guilde.id);
    for (const [id, gw] of Object.entries(donnees.giveaways)) {
      if (!gw.termine && gw.fin <= Date.now()) await terminer(ctx, guilde, id).catch((e) => console.warn(`Giveaway ${id} : ${e.message}`));
    }
  }
}

const commande = {
  data: new SlashCommandBuilder().setName('giveaway').setDescription('Concours et cadeaux').setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
    .addSubcommand((s) => s.setName('lancer').setDescription('Lance un giveaway')
      .addStringOption((o) => o.setName('duree').setDescription('Durée : 30m, 2h, 1j, 1sem…').setRequired(true))
      .addStringOption((o) => o.setName('prix').setDescription('Ce qu\'on gagne (ex. Grade VIP 30 jours)').setRequired(true).setMaxLength(200))
      .addIntegerOption((o) => o.setName('gagnants').setDescription('Nombre de gagnants (1 par défaut)').setMinValue(1).setMaxValue(20))
      .addStringOption((o) => o.setName('description').setDescription('Détails').setMaxLength(1000))
      .addRoleOption((o) => o.setName('role_requis').setDescription('Seuls les membres avec ce rôle participent'))
      .addChannelOption((o) => o.setName('salon').setDescription('Salon du giveaway (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText, ChannelType.GuildAnnouncement)))
    .addSubcommand((s) => s.setName('terminer').setDescription('Termine un giveaway maintenant')
      .addStringOption((o) => o.setName('message_id').setDescription('Identifiant du message du giveaway').setRequired(true)))
    .addSubcommand((s) => s.setName('relancer').setDescription('Retire au sort de nouveaux gagnants')
      .addStringOption((o) => o.setName('message_id').setDescription('Identifiant du message du giveaway').setRequired(true))
      .addIntegerOption((o) => o.setName('gagnants').setDescription('Nombre de gagnants').setMinValue(1).setMaxValue(20)))
    .addSubcommand((s) => s.setName('liste').setDescription('Giveaways en cours')),

  async execute(interaction, ctx) {
    const sous = interaction.options.getSubcommand();
    const donnees = ctx.stockage.guilde(interaction.guildId);
    if (sous === 'lancer') {
      const duree = lireDuree(interaction.options.getString('duree'));
      if (!duree || duree < 30_000 || duree > 60 * 86_400_000) return repondreErreur(interaction, 'Durée invalide : entre 30 secondes et 60 jours (ex. 30m, 2h, 1j).');
      const salon = interaction.options.getChannel('salon') || interaction.channel;
      const gw = {
        salon: salon.id, prix: interaction.options.getString('prix'), description: interaction.options.getString('description'),
        gagnants: interaction.options.getInteger('gagnants') || 1, fin: Date.now() + duree, hote: interaction.user.id,
        roleRequis: interaction.options.getRole('role_requis')?.id || null, participants: [], termine: false, gagnantsTires: [],
      };
      const message = await salon.send({ embeds: [carteGiveaway(gw)], components: [boutonGiveaway(gw)] });
      donnees.giveaways[message.id] = gw;
      ctx.stockage.sauver();
      return repondreSucces(interaction, `Giveaway lancé : ${message.url}`);
    }
    if (sous === 'liste') {
      const enCours = Object.entries(donnees.giveaways).filter(([, gw]) => !gw.termine);
      if (!enCours.length) return repondreSucces(interaction, 'Aucun giveaway en cours.');
      const lignes = enCours.map(([id, gw]) => `🎁 **${gw.prix}** — fin <t:${Math.floor(gw.fin / 1000)}:R> — ${gw.participants.length} participant(s)\n<#${gw.salon}> • \`${id}\``);
      return repondre(interaction, { embeds: [embed().setTitle('🎁 Giveaways en cours').setDescription(lignes.join('\n\n'))] });
    }
    const id = interaction.options.getString('message_id').trim();
    const gw = donnees.giveaways[id];
    if (!gw) return repondreErreur(interaction, 'Aucun giveaway avec cet identifiant (clic droit sur le message → Copier l\'identifiant).');
    if (sous === 'terminer' && gw.termine) return repondreErreur(interaction, 'Ce giveaway est déjà terminé. Utilise `/giveaway relancer` pour retirer au sort.');
    if (sous === 'relancer' && !gw.termine) return repondreErreur(interaction, 'Ce giveaway n\'est pas encore terminé.');
    await interaction.deferReply({ flags: MessageFlags.Ephemeral });
    const gagnants = await terminer(ctx, interaction.guild, id, { nombre: interaction.options.getInteger('gagnants') || undefined });
    return repondreSucces(interaction, `Tirage fait : ${gagnants.length ? gagnants.map((g) => `<@${g}>`).join(', ') : 'aucun gagnant'}.`);
  },
};

async function composants(interaction, ctx, [action]) {
  if (action !== 'participer') return null;
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const gw = donnees.giveaways[interaction.message.id];
  if (!gw || gw.termine) return repondreErreur(interaction, 'Ce giveaway est terminé.');
  if (gw.roleRequis && !interaction.member.roles.cache.has(gw.roleRequis)) {
    return repondreErreur(interaction, `Ce giveaway est réservé au rôle <@&${gw.roleRequis}>.`);
  }
  const index = gw.participants.indexOf(interaction.user.id);
  if (index >= 0) gw.participants.splice(index, 1);
  else gw.participants.push(interaction.user.id);
  ctx.stockage.sauver();
  await interaction.update({ embeds: [carteGiveaway(gw)], components: [boutonGiveaway(gw)] });
  return interaction.followUp({
    embeds: [embed(index >= 0 ? 'neutre' : 'succes').setDescription(index >= 0 ? 'Tu ne participes plus à ce giveaway.' : '🎉 Participation enregistrée, bonne chance !')],
    flags: MessageFlags.Ephemeral,
  });
}

function demarrer(ctx) {
  verifierFins(ctx);
  setInterval(() => verifierFins(ctx), VERIFICATION_MS);
}

module.exports = {
  categorie: '🎁 Giveaways',
  commandes: [commande],
  composants: { gw: composants },
  demarrer,
  tirer,
  terminer,
  verifierFins,
};
