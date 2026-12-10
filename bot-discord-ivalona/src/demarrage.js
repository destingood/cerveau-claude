// Démarrage : lit le jeton, connecte le bot, enregistre les commandes slash et route chaque
// interaction (commande, bouton, menu, formulaire) vers le module qui la gère.
const fs = require('node:fs');
const path = require('node:path');
const {
  Client, Collection, Events, GatewayIntentBits, MessageFlags, OAuth2Scopes, PermissionFlagsBits,
} = require('discord.js');
const { config, verifierConfig } = require('./config');
const { Stockage } = require('./stockage');
const { erreur } = require('./outils/embeds');
const { cheminLocal } = require('./outils/images');
const { CODE_REDEMARRER } = require('./outils/maj');

const MODULES = [
  require('./modules/general'),
  require('./modules/minecraft'),
  require('./modules/tickets'),
  require('./modules/roles'),
  require('./modules/bienvenue'),
  require('./modules/moderation'),
  require('./modules/niveaux'),
  require('./modules/giveaways'),
  require('./modules/suggestions'),
  require('./modules/configuration'),
  require('./modules/maj'),
];

// Permissions demandées dans le lien d'invitation : juste ce dont le bot se sert.
const PERMISSIONS_BOT = [
  PermissionFlagsBits.ViewChannel, PermissionFlagsBits.SendMessages, PermissionFlagsBits.EmbedLinks,
  PermissionFlagsBits.AttachFiles, PermissionFlagsBits.ReadMessageHistory, PermissionFlagsBits.AddReactions,
  PermissionFlagsBits.UseExternalEmojis, PermissionFlagsBits.ManageMessages, PermissionFlagsBits.ManageChannels,
  PermissionFlagsBits.ManageRoles, PermissionFlagsBits.ManageNicknames, PermissionFlagsBits.KickMembers,
  PermissionFlagsBits.BanMembers, PermissionFlagsBits.ModerateMembers, PermissionFlagsBits.MentionEveryone,
  PermissionFlagsBits.CreatePublicThreads, PermissionFlagsBits.SendMessagesInThreads, PermissionFlagsBits.SendPolls,
];

/** Lit le fichier .env du dossier du bot (CLE=valeur). Une variable déjà définie par l'hébergeur gagne. */
function chargerEnv(fichier = path.join(__dirname, '..', '.env')) {
  if (!fs.existsSync(fichier)) return;
  for (const ligne of fs.readFileSync(fichier, 'utf8').split(/\r?\n/)) {
    const m = ligne.match(/^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$/);
    if (!m || ligne.trim().startsWith('#')) continue;
    const valeur = m[2].replace(/^(['"])(.*)\1$/, '$2');
    if (process.env[m[1]] === undefined) process.env[m[1]] = valeur;
  }
}

/** Rassemble commandes, gestionnaires de composants et événements de tous les modules. */
function assembler(modules = MODULES) {
  const commandes = new Collection();
  const composants = new Map();
  const evenements = new Map();
  for (const module of modules) {
    for (const commande of module.commandes || []) {
      if (commandes.has(commande.data.name)) throw new Error(`Commande /${commande.data.name} définie deux fois`);
      commandes.set(commande.data.name, commande);
    }
    for (const [prefixe, gestionnaire] of Object.entries(module.composants || {})) {
      if (composants.has(prefixe)) throw new Error(`Préfixe de bouton « ${prefixe} » défini deux fois`);
      composants.set(prefixe, gestionnaire);
    }
    for (const [nom, gestionnaire] of Object.entries(module.evenements || {})) {
      if (!evenements.has(nom)) evenements.set(nom, []);
      evenements.get(nom).push(gestionnaire);
    }
  }
  return { commandes, composants, evenements };
}

async function signalerErreur(interaction, e) {
  console.error(`Erreur sur ${interaction.isChatInputCommand?.() ? `/${interaction.commandName}` : interaction.customId} :`, e);
  if (!interaction.isRepliable?.()) return;
  const charge = { embeds: [erreur('Une erreur est survenue. Réessaie, et préviens le staff si ça continue.')], flags: MessageFlags.Ephemeral };
  try {
    if (interaction.deferred && !interaction.replied) await interaction.editReply({ embeds: charge.embeds });
    else if (interaction.replied) await interaction.followUp(charge);
    else await interaction.reply(charge);
  } catch {
    // L'interaction a expiré : rien à faire de plus.
  }
}

/** Traite une interaction : la commande ou le composant dont le customId commence par « prefixe: ». */
async function router(interaction, ctx) {
  try {
    if (interaction.isChatInputCommand()) {
      const commande = ctx.commandes.get(interaction.commandName);
      if (!commande) return;
      if (!interaction.inGuild()) {
        await interaction.reply({ embeds: [erreur('Les commandes marchent seulement sur le serveur Discord.')], flags: MessageFlags.Ephemeral });
        return;
      }
      await commande.execute(interaction, ctx);
    } else if (interaction.isAutocomplete()) {
      await ctx.commandes.get(interaction.commandName)?.autocomplete?.(interaction, ctx);
    } else if (interaction.isButton() || interaction.isAnySelectMenu() || interaction.isModalSubmit()) {
      const [prefixe, ...args] = interaction.customId.split(':');
      const gestionnaire = ctx.composants.get(prefixe);
      if (gestionnaire && interaction.inGuild()) await gestionnaire(interaction, ctx, args);
    }
  } catch (e) {
    await signalerErreur(interaction, e);
  }
}

/** Un bot sans photo de profil prend le logo du pack, une seule fois : ensuite son avatar n'est plus touché. */
async function definirAvatar(client) {
  const logo = config.images?.logo;
  if (client.user.avatar || !logo) return false;
  const chemin = cheminLocal(logo); // null pour une adresse https://
  if (chemin && !fs.existsSync(chemin)) return false;
  await client.user.setAvatar(chemin ?? logo);
  console.log(`🖼️ Photo de profil du bot : ${logo}`);
  return true;
}

async function enregistrerCommandes(guilde, ctx) {
  const donnees = [...ctx.commandes.values()].map((c) => c.data.toJSON());
  try {
    await guilde.commands.set(donnees);
    console.log(`  ✔ ${donnees.length} commandes slash sur « ${guilde.name} »`);
  } catch (e) {
    console.error(`  ✘ Commandes slash refusées sur « ${guilde.name} » : ${e.message}`);
    console.error('    Réinvite le bot avec le lien ci-dessus (il faut le scope « applications.commands »).');
  }
}

function creerClient() {
  return new Client({
    intents: [
      GatewayIntentBits.Guilds,
      GatewayIntentBits.GuildMembers, // arrivées, départs, rôles (intent privilégié)
      GatewayIntentBits.GuildMessages,
      GatewayIntentBits.MessageContent, // anti-pub et logs des messages (intent privilégié)
    ],
    allowedMentions: { parse: ['users'], repliedUser: false },
  });
}

function demarrer() {
  chargerEnv();
  const jeton = (process.env.DISCORD_TOKEN || process.env.DISCORD_BOT_TOKEN || '').trim();
  if (!jeton) {
    console.error('❌ Jeton du bot manquant.');
    console.error('   Crée un fichier nommé .env à côté de index.js, avec la ligne : DISCORD_TOKEN=ton_jeton');
    console.error('   (Discord Developer Portal → ton application → Bot → Reset Token).');
    process.exit(1);
  }
  const problemes = verifierConfig(config);
  if (problemes.length) {
    console.error('❌ config.json contient des erreurs :');
    for (const p of problemes) console.error(`   - ${p}`);
    process.exit(1);
  }

  const client = creerClient();
  const stockage = new Stockage();
  const ctx = { client, stockage, config, modules: MODULES, ...assembler() };
  if (process.env.IVALONA_SUPERVISEUR === '1') {
    // Après /maj : sauvegarde, déconnexion, puis le superviseur relance le bot avec la nouvelle version.
    ctx.redemarrer = () => {
      stockage.sauverMaintenant();
      client.destroy().finally(() => process.exit(CODE_REDEMARRER));
    };
  }

  client.once(Events.ClientReady, async () => {
    console.log(`✅ Connecté en tant que ${client.user.tag}`);
    const invitation = client.generateInvite({ scopes: [OAuth2Scopes.Bot, OAuth2Scopes.ApplicationsCommands], permissions: PERMISSIONS_BOT });
    console.log(`🔗 Lien d'invitation : ${invitation}`);
    if (client.guilds.cache.size === 0) console.log('   Le bot n\'est sur aucun serveur : ouvre ce lien pour l\'inviter.');
    await definirAvatar(client).catch((e) => console.warn(`Photo de profil non changée : ${e.message}`));
    for (const guilde of client.guilds.cache.values()) await enregistrerCommandes(guilde, ctx);
    for (const module of MODULES) {
      try {
        await module.demarrer?.(ctx);
      } catch (e) {
        console.error(`Démarrage du module ${module.categorie} :`, e);
      }
    }
  });
  client.on(Events.GuildCreate, (guilde) => enregistrerCommandes(guilde, ctx));
  client.on(Events.InteractionCreate, (interaction) => router(interaction, ctx));
  for (const [nom, gestionnaires] of ctx.evenements) {
    client.on(nom, async (...args) => {
      for (const gestionnaire of gestionnaires) {
        try {
          await gestionnaire(...args, ctx);
        } catch (e) {
          console.error(`Erreur sur l'événement ${nom} :`, e);
        }
      }
    });
  }

  const arreter = () => {
    console.log('Arrêt du bot, sauvegarde des données…');
    stockage.sauverMaintenant();
    client.destroy().finally(() => process.exit(0));
  };
  process.on('SIGINT', arreter);
  process.on('SIGTERM', arreter);
  process.on('unhandledRejection', (e) => console.error('Promesse rejetée :', e));

  client.login(jeton).catch((e) => {
    if (e.code === 'TokenInvalid') {
      console.error('❌ Jeton invalide : recopie-le depuis Discord Developer Portal → Bot → Reset Token.');
    } else if (e.code === 'DisallowedIntents' || /disallowed intents/i.test(e.message)) {
      console.error('❌ Intents privilégiés désactivés. Dans Discord Developer Portal → ton application → Bot,');
      console.error('   active « SERVER MEMBERS INTENT » et « MESSAGE CONTENT INTENT », enregistre, puis relance.');
    } else {
      console.error('❌ Connexion à Discord impossible :', e);
    }
    process.exit(1);
  });
}

module.exports = { demarrer, assembler, router, chargerEnv, definirAvatar, MODULES, PERMISSIONS_BOT };
