// Suggestions : chacun propose une idée, la communauté vote (un vote par personne, modifiable),
// un fil de discussion s'ouvre, le staff donne une réponse (acceptée, refusée, à l'étude, réalisée).
const {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, MessageFlags, SlashCommandBuilder, ThreadAutoArchiveDuration,
} = require('discord.js');
const { config } = require('../config');
const { embed, repondreErreur, repondreSucces, couper } = require('../outils/embeds');
const { estStaff } = require('../outils/permissions');

const STATUTS = {
  attente: { texte: '⏳ En attente des votes', couleur: 'principale', ouvert: true },
  etude: { texte: '🔎 À l\'étude par le staff', couleur: 'info', ouvert: true },
  acceptee: { texte: '✅ Acceptée', couleur: 'succes', ouvert: false },
  refusee: { texte: '❌ Refusée', couleur: 'erreur', ouvert: false },
  realisee: { texte: '🚀 Réalisée', couleur: 'succes', ouvert: false },
};
const derniereSuggestion = new Map(); // id du membre → heure de sa dernière suggestion

/** Vote d'un membre : ajoute, change de camp, ou retire s'il revote pareil. */
function voter(suggestion, idMembre, sens) {
  const autre = sens === 'pour' ? 'contre' : 'pour';
  suggestion[autre] = suggestion[autre].filter((id) => id !== idMembre);
  if (suggestion[sens].includes(idMembre)) {
    suggestion[sens] = suggestion[sens].filter((id) => id !== idMembre);
    return 'retire';
  }
  suggestion[sens].push(idMembre);
  return 'ajoute';
}

function carteSuggestion(numero, s) {
  const statut = STATUTS[s.statut] || STATUTS.attente;
  const total = s.pour.length + s.contre.length;
  const carte = embed(statut.couleur)
    .setTitle(`💡 Suggestion n°${numero}`)
    .setDescription(couper(s.texte, 4000))
    .addFields(
      { name: 'Proposée par', value: `<@${s.auteur}>`, inline: true },
      { name: 'Statut', value: statut.texte, inline: true },
      { name: 'Avis', value: total ? `👍 ${Math.round((s.pour.length / total) * 100)} % • 👎 ${Math.round((s.contre.length / total) * 100)} %` : 'aucun vote', inline: true },
    )
    .setTimestamp(s.date);
  if (s.reponse) carte.addFields({ name: '💬 Réponse du staff', value: couper(s.reponse) });
  return carte;
}

const boutonsSuggestion = (numero, s) => {
  const ferme = !(STATUTS[s.statut] || STATUTS.attente).ouvert;
  return new ActionRowBuilder().addComponents(
    new ButtonBuilder().setCustomId(`sugg:pour:${numero}`).setEmoji('👍').setLabel(String(s.pour.length)).setStyle(ButtonStyle.Success).setDisabled(ferme),
    new ButtonBuilder().setCustomId(`sugg:contre:${numero}`).setEmoji('👎').setLabel(String(s.contre.length)).setStyle(ButtonStyle.Danger).setDisabled(ferme),
  );
};

const commande = {
  data: new SlashCommandBuilder().setName('suggestion').setDescription('Suggestions pour le serveur')
    .addSubcommand((sc) => sc.setName('proposer').setDescription('Propose une idée pour le serveur')
      .addStringOption((o) => o.setName('idee').setDescription('Ton idée, avec le plus de détails possible').setRequired(true).setMinLength(10).setMaxLength(2000)))
    .addSubcommand((sc) => sc.setName('repondre').setDescription('Donne la réponse du staff à une suggestion (staff)')
      .addIntegerOption((o) => o.setName('numero').setDescription('Numéro de la suggestion').setRequired(true).setMinValue(1))
      .addStringOption((o) => o.setName('statut').setDescription('Nouveau statut').setRequired(true).addChoices(
        ...Object.entries(STATUTS).map(([value, s]) => ({ name: s.texte, value }))))
      .addStringOption((o) => o.setName('reponse').setDescription('Explication pour la communauté').setMaxLength(1000))),

  async execute(interaction, ctx) {
    const donnees = ctx.stockage.guilde(interaction.guildId);
    const salon = donnees.config.salons.suggestions && interaction.guild.channels.cache.get(donnees.config.salons.suggestions);
    if (!salon) return repondreErreur(interaction, 'Le salon des suggestions n\'est pas configuré : un admin doit lancer `/config salon reglage:Suggestions`.');

    if (interaction.options.getSubcommand() === 'proposer') {
      const attente = config.suggestions.delaiSecondes * 1000 - (Date.now() - (derniereSuggestion.get(interaction.user.id) || 0));
      if (attente > 0 && !estStaff(interaction.member, donnees)) {
        return repondreErreur(interaction, `Attends encore ${Math.ceil(attente / 1000)} secondes avant une nouvelle suggestion.`);
      }
      derniereSuggestion.set(interaction.user.id, Date.now());
      await interaction.deferReply({ flags: MessageFlags.Ephemeral });
      const numero = ++donnees.suggestions.compteur;
      const s = { auteur: interaction.user.id, texte: interaction.options.getString('idee'), statut: 'attente', pour: [], contre: [], date: Date.now(), reponse: null };
      const message = await salon.send({ embeds: [carteSuggestion(numero, s)], components: [boutonsSuggestion(numero, s)] });
      s.message = message.id;
      s.salon = salon.id;
      donnees.suggestions.items[numero] = s;
      ctx.stockage.sauver();
      await message.startThread({ name: `Suggestion n°${numero}`, autoArchiveDuration: ThreadAutoArchiveDuration.OneWeek }).catch(() => null);
      return repondreSucces(interaction, `Merci ! Ta suggestion n°${numero} est publiée : ${message.url}`);
    }

    if (!estStaff(interaction.member, donnees)) return repondreErreur(interaction, 'Réservé au staff.');
    const numero = interaction.options.getInteger('numero');
    const s = donnees.suggestions.items[numero];
    if (!s) return repondreErreur(interaction, `Pas de suggestion n°${numero}.`);
    s.statut = interaction.options.getString('statut');
    s.reponse = interaction.options.getString('reponse') ? `${interaction.options.getString('reponse')} — ${interaction.user}` : s.reponse;
    ctx.stockage.sauver();
    const message = await interaction.guild.channels.cache.get(s.salon)?.messages.fetch(s.message).catch(() => null);
    if (message) await message.edit({ embeds: [carteSuggestion(numero, s)], components: [boutonsSuggestion(numero, s)] });
    const auteur = await ctx.client.users.fetch(s.auteur).catch(() => null);
    await auteur?.send({ embeds: [carteSuggestion(numero, s).setTitle(`💡 Ta suggestion n°${numero} sur ${config.serveur.nom}`)] }).catch(() => null);
    return repondreSucces(interaction, `Suggestion n°${numero} : ${STATUTS[s.statut].texte}.`);
  },
};

async function composants(interaction, ctx, [sens, numero]) {
  if (sens !== 'pour' && sens !== 'contre') return null;
  const donnees = ctx.stockage.guilde(interaction.guildId);
  const s = donnees.suggestions.items[numero];
  if (!s) return repondreErreur(interaction, 'Cette suggestion n\'existe plus.');
  if (!(STATUTS[s.statut] || STATUTS.attente).ouvert) return repondreErreur(interaction, 'Les votes sont fermés pour cette suggestion.');
  const resultat = voter(s, interaction.user.id, sens);
  ctx.stockage.sauver();
  await interaction.update({ embeds: [carteSuggestion(numero, s)], components: [boutonsSuggestion(numero, s)] });
  const texte = resultat === 'retire' ? 'Vote retiré.' : `Vote ${sens === 'pour' ? '👍' : '👎'} enregistré.`;
  return interaction.followUp({ content: texte, flags: MessageFlags.Ephemeral });
}

module.exports = {
  categorie: '💡 Suggestions',
  commandes: [commande],
  composants: { sugg: composants },
  voter,
  STATUTS,
};
