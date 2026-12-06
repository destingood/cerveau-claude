// Serveur Minecraft : /statut, /ip, /skin, et en tâche de fond le statut du bot (« 3/500 joueurs »),
// un message de statut tenu à jour et un salon vocal qui affiche le nombre de joueurs.
const {
  ActionRowBuilder, ActivityType, ButtonBuilder, ButtonStyle, SlashCommandBuilder,
} = require('discord.js');
const { config } = require('../config');
const { embed, repondreErreur, couper, remplir } = require('../outils/embeds');
const { statutServeur, urlIcone } = require('../outils/minecraft');
const { profilMojang, pseudoValide, images } = require('../outils/mojang');
const { image } = require('../outils/images');

const reglagesPing = () => ({ ip: config.serveur.ip, port: config.serveur.port, apiSecours: config.statut.apiSecours });
const version = (etat) => config.serveur.versionAffichee || etat.version || 'inconnue';

function embedStatut(etat) {
  const s = config.serveur;
  if (!etat.enLigne) {
    return embed('erreur')
      .setTitle(`🔴 ${s.nom} est hors ligne`)
      .setDescription(`Le serveur ne répond pas pour le moment. Réessaie dans quelques minutes.\n\n🌍 IP : \`${s.ip}\``)
      .setThumbnail(urlIcone(s.ip))
      .setTimestamp();
  }
  const carte = embed('succes')
    .setTitle(`🟢 ${s.nom} est en ligne`)
    .setDescription(etat.motd ? `\`\`\`\n${couper(etat.motd, 500)}\n\`\`\`` : null)
    .setThumbnail(urlIcone(s.ip))
    .addFields(
      { name: '🌍 IP', value: `\`${s.ip}\``, inline: true },
      { name: '👥 Joueurs', value: `**${etat.joueurs.enLigne}** / ${etat.joueurs.max}`, inline: true },
      { name: '🧱 Version', value: version(etat), inline: true },
    )
    .setTimestamp();
  if (etat.latence != null) carte.addFields({ name: '📶 Latence', value: `${etat.latence} ms`, inline: true });
  if (etat.joueurs.liste.length) {
    carte.addFields({ name: '🎮 En jeu', value: couper(etat.joueurs.liste.slice(0, 20).map((n) => `\`${n}\``).join(' ')) });
  }
  return carte;
}

function boutonsLiens() {
  const libelles = { site: '🌐 Site', boutique: '💎 Boutique', vote: '🗳️ Voter', wiki: '📚 Wiki' };
  const boutons = Object.entries(config.serveur.liens || {})
    .filter(([, url]) => /^https?:\/\//.test(url || ''))
    .map(([cle, url]) => new ButtonBuilder().setStyle(ButtonStyle.Link).setURL(url).setLabel(libelles[cle] || cle));
  return boutons.length ? [new ActionRowBuilder().addComponents(boutons.slice(0, 5))] : [];
}

const statut = {
  data: new SlashCommandBuilder().setName('statut').setDescription(`Le serveur ${config.serveur.nom} est-il en ligne ? Joueurs, version, latence`),
  async execute(interaction) {
    await interaction.deferReply();
    const etat = await statutServeur(reglagesPing());
    await interaction.editReply({ embeds: [embedStatut(etat)], components: boutonsLiens() });
  },
};

const ip = {
  data: new SlashCommandBuilder().setName('ip').setDescription(`Adresse du serveur ${config.serveur.nom} et comment le rejoindre`),
  async execute(interaction) {
    const s = config.serveur;
    await interaction.deferReply(); // le ping peut dépasser les 3 secondes que Discord laisse pour répondre
    const etat = await statutServeur(reglagesPing());
    const carte = embed()
      .setTitle(`⛏️ Rejoindre ${s.nom}`)
      .setThumbnail(urlIcone(s.ip))
      .setDescription([
        `🌍 **IP :** \`${s.ip}\`${s.port ? `\n🔌 **Port :** \`${s.port}\`` : ''}`,
        `🧱 **Version :** ${etat.enLigne ? version(etat) : (s.versionAffichee || 'voir /statut')} (${s.edition})`,
        `🎮 **Mode :** ${s.mode}`,
        '',
        '**Comment se connecter**',
        `1. Lance Minecraft ${s.edition}`,
        '2. Multijoueur → Ajouter un serveur',
        `3. Adresse du serveur : \`${s.ip}\``,
        `4. Rejoins-nous ! ${etat.enLigne ? `(${etat.joueurs.enLigne} joueurs en ligne)` : ''}`,
      ].join('\n'));
    const visuel = image('banniere');
    if (visuel.url) carte.setImage(visuel.url);
    await interaction.editReply({ embeds: [carte], components: boutonsLiens(), files: visuel.fichiers });
  },
};

const skin = {
  data: new SlashCommandBuilder()
    .setName('skin')
    .setDescription('Affiche le skin d\'un joueur Minecraft Java')
    .addStringOption((o) => o.setName('pseudo').setDescription('Pseudo Minecraft').setRequired(true).setMinLength(3).setMaxLength(16)),
  async execute(interaction) {
    const pseudo = interaction.options.getString('pseudo').trim();
    if (!pseudoValide(pseudo)) return repondreErreur(interaction, 'Un pseudo Minecraft fait 3 à 16 caractères : lettres, chiffres et _.');
    await interaction.deferReply();
    let profil;
    try {
      profil = await profilMojang(pseudo);
    } catch {
      return interaction.editReply({ embeds: [embed('erreur').setDescription('❌ Mojang ne répond pas, réessaie dans un instant.')] });
    }
    if (!profil) return interaction.editReply({ embeds: [embed('erreur').setDescription(`❌ Aucun compte Minecraft Java ne s'appelle \`${pseudo}\`.`)] });
    const img = images(profil.id);
    const carte = embed().setTitle(`🧍 Skin de ${profil.name}`).setImage(img.corps).setThumbnail(img.tete)
      .addFields({ name: 'UUID', value: `\`${profil.id}\`` });
    const liens = new ActionRowBuilder().addComponents(
      new ButtonBuilder().setStyle(ButtonStyle.Link).setURL(img.telecharger).setLabel('Télécharger le skin'),
      new ButtonBuilder().setStyle(ButtonStyle.Link).setURL(img.namemc).setLabel('NameMC'),
    );
    await interaction.editReply({ embeds: [carte], components: [liens] });
  },
};

// ------------------------------------------------------------------------------- tâches de fond
const dernierCompteur = new Map(); // id du serveur Discord → heure du dernier renommage

async function mettreAJourMessageStatut(guilde, donnees, etat, ctx) {
  const idSalon = donnees.config.salons.statut;
  if (!idSalon) return;
  const salon = guilde.channels.cache.get(idSalon);
  if (!salon?.isTextBased()) return;
  const charge = { embeds: [embedStatut(etat).setFooter({ text: `Mis à jour automatiquement • ${config.serveur.ip}` })], components: boutonsLiens() };
  if (donnees.statut.message && donnees.statut.salon === idSalon) {
    const message = await salon.messages.fetch(donnees.statut.message).catch(() => null);
    if (message) {
      await message.edit(charge);
      return;
    }
  }
  const message = await salon.send(charge);
  donnees.statut = { message: message.id, salon: idSalon };
  ctx.stockage.sauver();
}

async function mettreAJourCompteur(guilde, donnees, etat) {
  const salon = guilde.channels.cache.get(donnees.config.salons.compteur || '');
  if (!salon) return;
  const nom = etat.enLigne
    ? remplir(config.statut.nomCompteurEnLigne, { joueurs: etat.joueurs.enLigne, max: etat.joueurs.max })
    : config.statut.nomCompteurHorsLigne;
  const precedent = dernierCompteur.get(guilde.id);
  // Discord limite les renommages de salon à 2 toutes les 10 minutes.
  if (salon.name === nom || (precedent && Date.now() - precedent < config.statut.compteurMinutes * 60_000)) return;
  dernierCompteur.set(guilde.id, Date.now());
  await salon.setName(nom.slice(0, 100));
}

async function tache(ctx) {
  const etat = await statutServeur({ ...reglagesPing(), forcer: true });
  const valeurs = { joueurs: etat.joueurs?.enLigne ?? 0, max: etat.joueurs?.max ?? 0, ip: config.serveur.ip };
  ctx.client.user?.setPresence({
    activities: [{ name: remplir(etat.enLigne ? config.statut.presence : config.statut.presenceHorsLigne, valeurs), type: ActivityType.Watching }],
    status: etat.enLigne ? 'online' : 'idle',
  });
  for (const guilde of ctx.client.guilds.cache.values()) {
    const donnees = ctx.stockage.guilde(guilde.id);
    await mettreAJourMessageStatut(guilde, donnees, etat, ctx).catch((e) => console.warn(`Statut en direct (${guilde.name}) : ${e.message}`));
    await mettreAJourCompteur(guilde, donnees, etat).catch((e) => console.warn(`Compteur de joueurs (${guilde.name}) : ${e.message}`));
  }
}

function demarrer(ctx) {
  const lancer = () => tache(ctx).catch((e) => console.warn(`Statut Minecraft : ${e.message}`));
  lancer();
  setInterval(lancer, Math.max(30, config.statut.intervalleSecondes) * 1000);
}

module.exports = {
  categorie: '⛏️ Minecraft',
  commandes: [statut, ip, skin],
  demarrer,
  embedStatut,
  tache,
};
