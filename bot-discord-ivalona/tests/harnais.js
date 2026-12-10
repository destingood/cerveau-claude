// Banc d'essai : un vrai client discord.js (vrais objets Guild, Member, Interaction…) dont chaque appel
// à l'API Discord est intercepté et simulé. On teste ainsi les parcours complets du bot (commande →
// bouton → formulaire → salon créé → fermeture) sans jeton ni connexion à Discord.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { Client, ClientUser, Events, GatewayIntentBits, PermissionFlagsBits: P, PermissionsBitField, SnowflakeUtil } = require('discord.js');
const { assembler, router, MODULES, PERMISSIONS_BOT } = require('../src/demarrage');
const { Stockage } = require('../src/stockage');
const { config } = require('../src/config');

// Identifiants datés de maintenant, comme ceux de Discord (sinon /clear les croirait vieux de plus de 14 jours).
const nouvelId = () => SnowflakeUtil.generate().toString();
// Discord ne renvoie jamais un champ « undefined » : on les retire des corps de requête avant de les renvoyer.
const sansVide = (objet) => Object.fromEntries(Object.entries(objet || {}).filter(([, v]) => v !== undefined));

const ID = {
  guilde: '1100000000000000001', bot: '1100000000000000002', proprio: '1100000000000000003',
  joueur: '1100000000000000004', staff: '1100000000000000005', autre: '1100000000000000006',
  roleBot: '1100000000000000010', roleStaff: '1100000000000000011', roleVerifie: '1100000000000000012',
  roleAuto: '1100000000000000013', roleNotif: '1100000000000000014', roleJava: '1100000000000000015',
  roleHaut: '1100000000000000016', general: '1100000000000000020', application: '1100000000000000030',
};

const bits = (...liste) => String(new PermissionsBitField(liste).bitfield);
const PERMS = {
  everyone: bits(P.ViewChannel, P.SendMessages, P.ReadMessageHistory, P.AddReactions, P.Connect),
  proprio: bits(P.Administrator),
  staff: bits(P.ViewChannel, P.SendMessages, P.ReadMessageHistory, P.ManageMessages, P.ModerateMembers, P.KickMembers, P.BanMembers),
  joueur: bits(P.ViewChannel, P.SendMessages, P.ReadMessageHistory),
};

const utilisateurBrut = (id, nom, bot = false) => ({ id, username: nom, global_name: null, discriminator: '0', avatar: null, bot });

function erreur404() {
  return Object.assign(new Error('Unknown (simulé)'), { status: 404, code: 10_008 });
}

class Harnais {
  constructor() {
    this.dossier = fs.mkdtempSync(path.join(os.tmpdir(), 'bot-ivalona-'));
    this.client = new Client({ intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMembers, GatewayIntentBits.GuildMessages] });
    this.client.user = new ClientUser(this.client, utilisateurBrut(ID.bot, 'Ivalona', true));
    this.appels = []; // toutes les requêtes à l'API : { methode, route, corps, fichiers }
    this.reponses = []; // réponses aux interactions : { type, data }
    this.messages = new Map(); // id du salon → [messages bruts]
    this.utilisateurs = new Map();
    this.membresBruts = new Map();
    this.client.rest.request = (options) => this.api(options);
    this.stockage = new Stockage(this.dossier);
    this.ctx = { client: this.client, stockage: this.stockage, config, modules: MODULES, ...assembler() };
    this.installerGuilde();
  }

  membreBrut(id, nom, roles, bot = false) {
    const user = utilisateurBrut(id, nom, bot);
    this.utilisateurs.set(id, user);
    const brut = { user, roles, joined_at: '2026-01-01T00:00:00.000Z', nick: null, deaf: false, mute: false, flags: 0, pending: false, communication_disabled_until: null };
    this.membresBruts.set(id, brut);
    return brut;
  }

  installerGuilde() {
    const role = (id, name, position, permissions = '0', managed = false) => ({ id, name, position, permissions, managed, color: 0, hoist: false, mentionable: false, flags: 0 });
    this.client.guilds._add({
      id: ID.guilde, name: 'Ivalona', owner_id: ID.proprio, icon: null, member_count: 6, premium_subscription_count: 0, premium_tier: 0,
      features: [], emojis: [], stickers: [], threads: [], presences: [], voice_states: [],
      roles: [
        role(ID.guilde, '@everyone', 0, PERMS.everyone),
        role(ID.roleHaut, 'Fondateur', 20, bits(P.Administrator)),
        role(ID.roleBot, 'Ivalona', 10, bits(...PERMISSIONS_BOT), true),
        role(ID.roleStaff, 'Staff', 5, PERMS.staff),
        role(ID.roleVerifie, 'Joueur', 3), role(ID.roleAuto, 'Visiteur', 2),
        role(ID.roleNotif, 'Annonces', 1), role(ID.roleJava, 'Java', 1),
      ],
      channels: [{ id: ID.general, type: 0, name: 'général', position: 0, permission_overwrites: [], parent_id: null }],
      members: [
        this.membreBrut(ID.bot, 'Ivalona', [ID.roleBot], true),
        this.membreBrut(ID.proprio, 'Proprio', [ID.roleHaut]),
        this.membreBrut(ID.joueur, 'Steve', [ID.roleAuto]),
        this.membreBrut(ID.staff, 'Alex', [ID.roleStaff]),
        this.membreBrut(ID.autre, 'Herobrine', [ID.roleVerifie]),
      ],
    });
    this.guilde = this.client.guilds.cache.get(ID.guilde);
  }

  // ---------------------------------------------------------------------------- API simulée
  messageBrut(salon, corps = {}, auteur = this.utilisateurs.get(ID.bot), id = nouvelId()) {
    return {
      id, channel_id: salon, guild_id: ID.guilde, author: auteur, content: corps.content || '', embeds: corps.embeds || [],
      components: corps.components || [], attachments: [], timestamp: new Date().toISOString(), edited_timestamp: null,
      tts: false, mention_everyone: false, mentions: [], mention_roles: [], pinned: false, type: 0, flags: 0, poll: corps.poll,
    };
  }

  async api(options) {
    const methode = options.method;
    const route = decodeURIComponent(options.fullRoute);
    const corps = options.body;
    this.appels.push({ methode, route, corps, fichiers: options.files || [] });
    let m;
    if ((m = route.match(/^\/interactions\/(\d+)\/[^/]+\/callback$/))) {
      this.reponses.push({ type: corps.type, data: corps.data, fichiers: options.files || [] });
      return undefined;
    }
    if ((m = route.match(/^\/webhooks\/\d+\/[^/]+\/messages\/@original$/)) && methode === 'PATCH') {
      this.reponses.push({ type: 'edition', data: corps, fichiers: options.files || [] });
      return this.messageBrut(ID.general, corps);
    }
    if (route.match(/^\/webhooks\/\d+\/[^/]+$/) && methode === 'POST') {
      this.reponses.push({ type: 'suivi', data: corps, fichiers: options.files || [] });
      return this.messageBrut(ID.general, corps);
    }
    if ((m = route.match(/^\/channels\/(\d+|dm-\d+)\/messages$/))) {
      const liste = this.messages.get(m[1]) || [];
      if (methode === 'POST') {
        const brut = { ...this.messageBrut(m[1], corps), ...sansVide(corps) };
        brut.fichiers = (options.files || []).map((f) => ({ nom: f.name, contenu: Buffer.from(f.data).toString('utf8') }));
        liste.push(brut);
        this.messages.set(m[1], liste);
        return brut;
      }
      const limite = Number(options.query?.get('limit') || 50);
      const avant = options.query?.get('before');
      let resultat = [...liste].reverse();
      if (avant) resultat = resultat.filter((x) => BigInt(x.id) < BigInt(avant));
      return resultat.slice(0, limite);
    }
    if ((m = route.match(/^\/channels\/(\d+)\/messages\/bulk-delete$/))) {
      this.messages.set(m[1], (this.messages.get(m[1]) || []).filter((x) => !corps.messages.includes(x.id)));
      return undefined;
    }
    if ((m = route.match(/^\/channels\/(\d+)\/messages\/(\d+)\/threads$/))) {
      return { id: nouvelId(), type: 11, name: corps.name, parent_id: m[1], guild_id: ID.guilde, owner_id: ID.bot, thread_metadata: { archived: false, auto_archive_duration: 10_080, archive_timestamp: new Date().toISOString(), locked: false } };
    }
    if ((m = route.match(/^\/channels\/(\d+)\/messages\/(\d+)$/))) {
      const liste = this.messages.get(m[1]) || [];
      const message = liste.find((x) => x.id === m[2]);
      if (!message) throw erreur404();
      if (methode === 'PATCH') Object.assign(message, sansVide(corps), { edited_timestamp: new Date().toISOString() });
      if (methode === 'DELETE') {
        this.messages.set(m[1], liste.filter((x) => x.id !== m[2]));
        return undefined;
      }
      return message;
    }
    if ((m = route.match(/^\/guilds\/\d+\/channels$/)) && methode === 'POST') {
      return { id: nouvelId(), guild_id: ID.guilde, position: 0, nsfw: false, rate_limit_per_user: 0, ...sansVide(corps), permission_overwrites: corps.permission_overwrites || [] };
    }
    if ((m = route.match(/^\/channels\/(\d+)\/permissions\/(\d+)$/))) return undefined;
    if ((m = route.match(/^\/channels\/(\d+)$/))) {
      const salon = this.client.channels.cache.get(m[1]);
      return { id: m[1], guild_id: ID.guilde, type: salon?.type ?? 0, name: salon?.name, position: 0, permission_overwrites: [], ...sansVide(corps) };
    }
    if ((m = route.match(/^\/guilds\/\d+\/members\/(\d+)\/roles\/(\d+)$/))) return undefined;
    if ((m = route.match(/^\/guilds\/\d+\/members\/(\d+)$/))) {
      const brut = this.membresBruts.get(m[1]);
      if (!brut || brut.parti) throw erreur404();
      if (methode === 'DELETE') {
        brut.parti = true;
        return undefined;
      }
      if (methode === 'PATCH') Object.assign(brut, sansVide(corps));
      return brut;
    }
    if ((m = route.match(/^\/guilds\/\d+\/bans\/(\d+)$/))) {
      if (methode === 'GET') throw erreur404();
      return undefined;
    }
    if (route === '/users/@me' && methode === 'PATCH') {
      return { ...this.utilisateurs.get(ID.bot), avatar: corps.avatar ? 'a1b2c3' : null };
    }
    if ((m = route.match(/^\/users\/(\d+)$/))) {
      const utilisateur = this.utilisateurs.get(m[1]);
      if (!utilisateur) throw erreur404();
      return utilisateur;
    }
    if (route === '/users/@me/channels') {
      return { id: `dm-${corps.recipient_id}`.replace('dm-', '9'), type: 1, recipients: [this.utilisateurs.get(corps.recipient_id)] };
    }
    throw new Error(`Appel à l'API non simulé : ${methode} ${route}`);
  }

  // ---------------------------------------------------------------------------- interactions
  membreInteraction(id) {
    const brut = this.membresBruts.get(id);
    const perms = id === ID.proprio ? PERMS.proprio : id === ID.staff ? PERMS.staff : PERMS.joueur;
    return { ...brut, permissions: perms };
  }

  base(type, id, salon) {
    return {
      id: nouvelId(), application_id: ID.application, type, token: `jeton-${nouvelId()}`, version: 1,
      guild_id: ID.guilde, channel_id: salon, channel: { id: salon, type: this.client.channels.cache.get(salon)?.type ?? 0 },
      member: this.membreInteraction(id), app_permissions: bits(...PERMISSIONS_BOT), locale: 'fr', guild_locale: 'fr',
      entitlements: [], authorizing_integration_owners: {}, context: 0, attachment_size_limit: 10_000_000,
    };
  }

  async executer(brut) {
    let interaction;
    const capter = (i) => { interaction = i; };
    this.client.once(Events.InteractionCreate, capter);
    this.client.actions.InteractionCreate.handle(brut);
    this.client.off(Events.InteractionCreate, capter);
    if (!interaction) throw new Error('Interaction non créée');
    await router(interaction, this.ctx);
    return interaction;
  }

  /** /commande ; `options` au format brut de Discord, `resolus` pour les membres, rôles, salons. */
  commande(nom, { par = ID.joueur, salon = ID.general, options = [], resolus } = {}) {
    const data = { id: nouvelId(), name: nom, type: 1, options };
    if (resolus) data.resolved = resolus;
    return this.executer({ ...this.base(2, par, salon), data });
  }

  bouton(customId, message, { par = ID.joueur } = {}) {
    return this.executer({ ...this.base(3, par, message.channel_id), message, data: { custom_id: customId, component_type: 2 } });
  }

  selection(customId, valeurs, message, { par = ID.joueur } = {}) {
    return this.executer({ ...this.base(3, par, message.channel_id), message, data: { custom_id: customId, component_type: 3, values: valeurs } });
  }

  formulaire(customId, champs, { par = ID.joueur, salon = ID.general } = {}) {
    const components = Object.entries(champs).map(([cle, valeur], i) => ({ type: 18, id: i + 1, component: { type: 4, id: i + 10, custom_id: cle, value: valeur } }));
    return this.executer({ ...this.base(5, par, salon), data: { custom_id: customId, components } });
  }

  // ---------------------------------------------------------------------------- outils
  resolusUtilisateur(id) {
    const brut = this.membresBruts.get(id);
    const { user, ...membre } = brut;
    return { users: { [id]: user }, members: { [id]: { ...membre, permissions: PERMS.joueur } } };
  }

  resolusRoles(ids) {
    const roles = {};
    for (const id of ids) {
      const r = this.guilde.roles.cache.get(id);
      roles[id] = { id, name: r.name, position: r.rawPosition, permissions: String(r.permissions.bitfield), managed: r.managed, color: 0, hoist: false, mentionable: false, flags: 0 };
    }
    return { roles };
  }

  resolusSalon(id) {
    const s = this.client.channels.cache.get(id);
    return { channels: { [id]: { id, name: s.name, type: s.type, permissions: bits(P.ViewChannel, P.SendMessages) } } };
  }

  /** Le dernier message envoyé dans un salon (brut). */
  dernierMessage(salon) {
    const liste = this.messages.get(salon) || [];
    return liste[liste.length - 1];
  }

  appelsVers(motif, methode) {
    return this.appels.filter((a) => motif.test(a.route) && (!methode || a.methode === methode));
  }

  derniereReponse() {
    return this.reponses[this.reponses.length - 1];
  }

  fermer() {
    this.stockage.sauverMaintenant();
    this.client.removeAllListeners();
    fs.rmSync(this.dossier, { recursive: true, force: true });
  }
}

const sous = (nom, options = []) => [{ type: 1, name: nom, options }];
const opt = (name, type, value) => ({ name, type, value });
const STRING = 3; const INTEGER = 4; const BOOLEAN = 5; const USER = 6; const CHANNEL = 7; const ROLE = 8;

/** Texte complet (description, titres, champs) d'une réponse ou d'un message brut, pour les vérifications. */
function texte(charge) {
  const data = charge?.data ?? charge ?? {};
  const morceaux = [data.content || ''];
  for (const e of data.embeds || []) {
    morceaux.push(e.title || '', e.description || '', ...(e.fields || []).flatMap((f) => [f.name, f.value]));
  }
  return morceaux.join('\n');
}

/** Règle des rôles et salons avec /config, comme le ferait un admin. */
async function configurer(h, reglages) {
  for (const [cle, valeur] of Object.entries(reglages.roles || {})) {
    await h.commande('config', { par: ID.proprio, options: sous('role', [opt('reglage', STRING, cle), opt('role', ROLE, valeur)]), resolus: h.resolusRoles([valeur]) });
    assert.match(texte(h.derniereReponse()), /✅/, `rôle ${cle}`);
  }
  for (const [cle, valeur] of Object.entries(reglages.salons || {})) {
    await h.commande('config', { par: ID.proprio, options: sous('salon', [opt('reglage', STRING, cle), opt('salon', CHANNEL, valeur)]), resolus: h.resolusSalon(valeur) });
    assert.match(texte(h.derniereReponse()), /✅/, `salon ${cle}`);
  }
}

module.exports = { Harnais, ID, texte, nouvelId, configurer, sous, opt, STRING, INTEGER, BOOLEAN, USER, CHANNEL, ROLE };
