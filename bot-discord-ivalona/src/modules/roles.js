// Rôles à boutons : un panneau où chacun prend ou rend un rôle d'un clic
// (notifications, plateforme, couleur…). Mode « unique » : un seul rôle du panneau à la fois.
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, ChannelType, PermissionFlagsBits, SlashCommandBuilder,
} = require('discord.js');
const { embed, repondreErreur, repondreSucces } = require('../outils/embeds');
const { refusRole } = require('../outils/permissions');

const MAX_ROLES = 10;

const data = new SlashCommandBuilder()
  .setName('roles')
  .setDescription('Rôles à boutons')
  .setDefaultMemberPermissions(PermissionFlagsBits.ManageRoles)
  .addSubcommand((s) => {
    s.setName('panneau').setDescription('Publie un panneau de rôles à boutons')
      .addStringOption((o) => o.setName('titre').setDescription('Titre du panneau (ex. 🔔 Notifications)').setRequired(true).setMaxLength(200))
      .addRoleOption((o) => o.setName('role1').setDescription('Rôle 1').setRequired(true));
    for (let i = 2; i <= MAX_ROLES; i++) s.addRoleOption((o) => o.setName(`role${i}`).setDescription(`Rôle ${i}`));
    return s
      .addStringOption((o) => o.setName('description').setDescription('Texte sous le titre').setMaxLength(1000))
      .addStringOption((o) => o.setName('mode').setDescription('Plusieurs rôles ou un seul à la fois')
        .addChoices({ name: 'Plusieurs rôles possibles', value: 'm' }, { name: 'Un seul rôle à la fois', value: 'u' }))
      .addChannelOption((o) => o.setName('salon').setDescription('Salon du panneau (celui-ci par défaut)').addChannelTypes(ChannelType.GuildText));
  });

async function execute(interaction) {
  const roles = [];
  for (let i = 1; i <= MAX_ROLES; i++) {
    const role = interaction.options.getRole(`role${i}`);
    if (role && !roles.some((r) => r.id === role.id)) roles.push(role);
  }
  for (const role of roles) {
    const refus = refusRole(role);
    if (refus) return repondreErreur(interaction, refus);
  }
  const mode = interaction.options.getString('mode') || 'm';
  const salon = interaction.options.getChannel('salon') || interaction.channel;
  const description = interaction.options.getString('description') || (mode === 'u'
    ? 'Choisis **un** rôle en cliquant dessus. Reclique pour le retirer.'
    : 'Clique sur un bouton pour prendre le rôle, reclique pour le rendre.');
  const carte = embed()
    .setTitle(interaction.options.getString('titre'))
    .setDescription(`${description}\n\n${roles.map((r) => `• ${r}`).join('\n')}`);
  const lignes = [];
  for (let i = 0; i < roles.length; i += 5) {
    lignes.push(new ActionRowBuilder().addComponents(roles.slice(i, i + 5).map((r) => new ButtonBuilder()
      .setCustomId(`roles:basculer:${r.id}:${mode}`)
      .setLabel(r.name.slice(0, 80))
      .setStyle(ButtonStyle.Secondary))));
  }
  await salon.send({ embeds: [carte], components: lignes });
  return repondreSucces(interaction, `Panneau de rôles publié dans ${salon}.`);
}

/** Ids des rôles proposés par les boutons d'un message. */
function rolesDuPanneau(message) {
  const ids = [];
  for (const ligne of message.components || []) {
    for (const composant of ligne.components || []) {
      const [prefixe, action, id] = String(composant.customId || '').split(':');
      if (prefixe === 'roles' && action === 'basculer') ids.push(id);
    }
  }
  return ids;
}

async function composants(interaction, ctx, [action, idRole, mode]) {
  if (action !== 'basculer') return null;
  const role = interaction.guild.roles.cache.get(idRole);
  if (!role) return repondreErreur(interaction, 'Ce rôle n\'existe plus : préviens le staff.');
  const refus = refusRole(role);
  if (refus) return repondreErreur(interaction, refus);
  const membre = interaction.member;
  if (membre.roles.cache.has(role.id)) {
    await membre.roles.remove(role, 'Panneau de rôles');
    return repondreSucces(interaction, `Rôle ${role} retiré.`);
  }
  const retires = [];
  if (mode === 'u') {
    for (const id of rolesDuPanneau(interaction.message)) {
      if (id !== role.id && membre.roles.cache.has(id)) retires.push(id);
    }
    if (retires.length) await membre.roles.remove(retires, 'Panneau de rôles (un seul à la fois)');
  }
  await membre.roles.add(role, 'Panneau de rôles');
  return repondreSucces(interaction, `Rôle ${role} ajouté.${retires.length ? ` (retiré : ${retires.map((id) => `<@&${id}>`).join(', ')})` : ''}`);
}

module.exports = {
  categorie: '🎭 Rôles',
  commandes: [{ data, execute }],
  composants: { roles: composants },
  rolesDuPanneau,
};
