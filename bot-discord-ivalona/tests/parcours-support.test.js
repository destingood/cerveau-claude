// Parcours complets avec de vrais objets discord.js et une API Discord simulée :
// configuration, tickets, rôles à boutons, vérification, arrivées et départs.
const test = require('node:test');
const assert = require('node:assert/strict');
const { ChannelType, PermissionFlagsBits: P } = require('discord.js');
const { Harnais, ID, texte, configurer, sous, opt, STRING, USER, CHANNEL, ROLE } = require('./harnais');
const { definirAvatar } = require('../src/demarrage');

test('config : installer crée les salons, voir les affiche, un mauvais type est refusé', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await configurer(h, { roles: { staff: ID.roleStaff } });
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  const donnees = h.stockage.guilde(ID.guilde).config;
  for (const cle of ['logs', 'transcripts', 'tickets', 'bienvenue', 'suggestions', 'niveaux', 'statut', 'compteur']) assert.ok(donnees.salons[cle], cle);
  assert.equal(h.client.channels.cache.get(donnees.salons.tickets).type, ChannelType.GuildCategory);
  assert.equal(h.client.channels.cache.get(donnees.salons.compteur).type, ChannelType.GuildVoice);
  const logs = h.client.channels.cache.get(donnees.salons.logs);
  assert.ok(logs.permissionOverwrites.cache.get(ID.guilde).deny.has(P.ViewChannel), 'les logs sont privés');
  assert.ok(logs.permissionOverwrites.cache.get(ID.roleStaff).allow.has(P.ViewChannel), 'le staff voit les logs');

  const avant = h.appelsVers(/\/guilds\/\d+\/channels$/, 'POST').length;
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  assert.equal(h.appelsVers(/\/guilds\/\d+\/channels$/, 'POST').length, avant, 'une 2e installation ne recrée rien');

  await h.commande('config', { par: ID.proprio, options: sous('salon', [opt('reglage', STRING, 'tickets'), opt('salon', CHANNEL, ID.general)]), resolus: h.resolusSalon(ID.general) });
  assert.match(texte(h.derniereReponse()), /choisis une catégorie/);

  await h.commande('config', { par: ID.proprio, options: sous('role', [opt('reglage', STRING, 'verifie'), opt('role', ROLE, ID.roleHaut)]), resolus: h.resolusRoles([ID.roleHaut]) });
  assert.match(texte(h.derniereReponse()), /au-dessus du mien/);

  await h.commande('config', { par: ID.proprio, options: sous('voir') });
  assert.match(texte(h.derniereReponse()), new RegExp(`<@&${ID.roleStaff}>`));
});

test('tickets : ouverture, limite, prise en charge, ajout, fermeture avec transcript', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await configurer(h, { roles: { staff: ID.roleStaff } });
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  const reglages = h.stockage.guilde(ID.guilde).config.salons;

  await h.commande('ticket', { par: ID.joueur, options: sous('panneau') });
  assert.match(texte(h.derniereReponse()), /Gérer le serveur/, 'un joueur ne publie pas le panneau');
  await h.commande('ticket', { par: ID.proprio, options: sous('panneau') });
  const panneau = h.dernierMessage(ID.general);
  assert.equal(panneau.components.flatMap((l) => l.components).length, 6);
  assert.equal(panneau.embeds[0].image.url, 'attachment://tickets.jpg', 'image « Besoin d\'aide ? » du pack');
  assert.equal(panneau.fichiers[0].nom, 'tickets.jpg');

  await h.bouton('ticket:ouvrir:signalement', panneau);
  const modal = h.derniereReponse();
  assert.equal(modal.type, 9, 'un formulaire s\'ouvre');
  assert.equal(modal.data.components.length, 4);

  await h.formulaire('ticket:creer:signalement', { pseudo: 'Steve', cible: 'Griefeur', faits: 'Il a cassé mon île <b>', preuves: '' });
  assert.match(texte(h.derniereReponse()), /Ton ticket est ouvert/);
  const creation = h.appelsVers(/\/guilds\/\d+\/channels$/, 'POST').at(-1).corps;
  assert.equal(creation.name, 'signalement-0001');
  assert.equal(creation.parent_id, reglages.tickets);
  const droits = Object.fromEntries(creation.permission_overwrites.map((o) => [o.id, o]));
  assert.ok(BigInt(droits[ID.guilde].deny) & P.ViewChannel, 'caché pour @everyone');
  assert.ok(BigInt(droits[ID.joueur].allow) & P.ViewChannel, 'visible pour l\'auteur');
  assert.ok(BigInt(droits[ID.roleStaff].allow) & P.ViewChannel, 'visible pour le staff');

  const [idTicket] = Object.keys(h.stockage.guilde(ID.guilde).tickets.ouverts);
  const accueil = h.dernierMessage(idTicket);
  assert.match(texte(accueil), /Griefeur/);
  assert.match(accueil.content, new RegExp(`<@&${ID.roleStaff}>`), 'le staff est mentionné');

  await h.bouton('ticket:ouvrir:support', panneau);
  assert.match(texte(h.derniereReponse()), /déjà un ticket ouvert/);

  await h.bouton('ticket:reclamer', accueil, { par: ID.joueur });
  assert.match(texte(h.derniereReponse()), /Seul le staff/);
  h.membresBruts.get(ID.staff).roles = [ID.roleStaff];
  await h.bouton('ticket:reclamer', accueil, { par: ID.staff });
  assert.equal(h.stockage.guilde(ID.guilde).tickets.ouverts[idTicket].reclamePar, ID.staff);

  await h.commande('ticket', { par: ID.staff, salon: idTicket, options: sous('ajouter', [opt('membre', USER, ID.autre)]), resolus: h.resolusUtilisateur(ID.autre) });
  assert.equal(h.appelsVers(new RegExp(`/channels/${idTicket}/permissions/${ID.autre}`), 'PUT').length, 1);
  await h.commande('ticket', { par: ID.staff, salon: idTicket, options: sous('retirer', [opt('membre', USER, ID.joueur)]), resolus: h.resolusUtilisateur(ID.joueur) });
  assert.match(texte(h.derniereReponse()), /ne peut pas en être retiré/);

  await h.bouton('ticket:fermer', accueil, { par: ID.autre });
  assert.match(texte(h.derniereReponse()), /Seuls l'auteur/);
  await h.bouton('ticket:fermer', accueil, { par: ID.joueur });
  const confirmation = h.derniereReponse().data;
  assert.deepEqual(confirmation.components[0].components.map((c) => c.custom_id), ['ticket:confirmer', 'ticket:annuler']);

  t.mock.timers.enable({ apis: ['setTimeout'] });
  await h.bouton('ticket:confirmer', { ...accueil, flags: 64 }, { par: ID.joueur });
  assert.deepEqual(h.stockage.guilde(ID.guilde).tickets.ouverts, {});
  const log = h.dernierMessage(reglages.transcripts);
  assert.match(texte(log), /Ticket n°1 fermé/);
  assert.equal(log.fichiers[0].nom, 'transcript-signalement-0001.html');
  assert.match(log.fichiers[0].contenu, /Il a cassé mon île &lt;b&gt;/);
  assert.ok(h.dernierMessage(`9${ID.joueur}`)?.fichiers.length, 'l\'auteur reçoit la copie en MP');
  assert.equal(h.appelsVers(new RegExp(`^/channels/${idTicket}$`), 'DELETE').length, 0);
  t.mock.timers.tick(5000);
  await new Promise((ok) => setImmediate(ok));
  assert.equal(h.appelsVers(new RegExp(`^/channels/${idTicket}$`), 'DELETE').length, 1, 'le salon est supprimé après 5 s');
});

test('rôles à boutons : panneau, ajout, retrait, mode « un seul »', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('roles', {
    par: ID.proprio,
    options: sous('panneau', [opt('titre', STRING, '🎮 Plateforme'), opt('role1', ROLE, ID.roleHaut)]),
    resolus: h.resolusRoles([ID.roleHaut]),
  });
  assert.match(texte(h.derniereReponse()), /au-dessus du mien/, 'un rôle trop haut est refusé');

  await h.commande('roles', {
    par: ID.proprio,
    options: sous('panneau', [opt('titre', STRING, '🎮 Plateforme'), opt('role1', ROLE, ID.roleJava), opt('role2', ROLE, ID.roleNotif), opt('mode', STRING, 'u')]),
    resolus: h.resolusRoles([ID.roleJava, ID.roleNotif]),
  });
  const panneau = h.dernierMessage(ID.general);
  const ids = panneau.components[0].components.map((c) => c.custom_id);
  assert.deepEqual(ids, [`roles:basculer:${ID.roleJava}:u`, `roles:basculer:${ID.roleNotif}:u`]);

  await h.bouton(ids[0], panneau);
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleJava}$`), 'PUT').length, 1);

  h.membresBruts.get(ID.joueur).roles = [ID.roleAuto, ID.roleJava];
  await h.bouton(ids[1], panneau);
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleNotif}$`), 'PUT').length, 1);
  assert.equal(h.appelsVers(/\/guilds\/\d+\/members\/\d+$/, 'PATCH').at(-1).corps.roles.includes(ID.roleJava), false, 'mode unique : l\'autre rôle est retiré');

  h.membresBruts.get(ID.joueur).roles = [ID.roleAuto, ID.roleNotif];
  await h.bouton(ids[1], panneau);
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleNotif}$`), 'DELETE').length, 1);
  assert.match(texte(h.derniereReponse()), /retiré/);
});

test('vérification : règlement, pseudo vérifié chez Mojang, rôles et surnom', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('verification', { par: ID.proprio, options: sous('panneau') });
  const panneau = h.dernierMessage(ID.general);
  assert.match(texte(panneau), /Pas de triche/);
  assert.equal(panneau.embeds[0].image.url, 'attachment://banniere.jpg');
  assert.equal(panneau.fichiers[0].nom, 'banniere.jpg');

  t.mock.method(globalThis, 'fetch', async (url) => {
    const pseudo = decodeURIComponent(String(url).split('/').pop());
    if (pseudo.toLowerCase() === 'steve_mc') return { ok: true, status: 200, json: async () => ({ id: 'abc123', name: 'Steve_MC' }) };
    return { ok: false, status: 404, json: async () => ({}) };
  });

  await h.bouton('verif:accepter', panneau);
  assert.equal(h.derniereReponse().type, 9, 'formulaire du pseudo');
  await h.formulaire('verif:pseudo', { pseudo: 'personne_xyz' });
  assert.match(texte(h.derniereReponse()), /Aucun compte Minecraft Java/);
  await h.formulaire('verif:pseudo', { pseudo: 'steve_mc' });
  assert.match(texte(h.derniereReponse()), /pas encore configurée/);

  await configurer(h, { roles: { verifie: ID.roleVerifie, auto: ID.roleAuto } });
  await h.bouton('verif:accepter', panneau);
  assert.match(texte(h.derniereReponse()), /Bienvenue sur Ivalona/, 'pseudo déjà lié : pas de 2e formulaire');
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleVerifie}$`), 'PUT').length, 1);
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleAuto}$`), 'DELETE').length, 1);
  assert.equal(h.stockage.guilde(ID.guilde).profils[ID.joueur].pseudo, 'Steve_MC');
  assert.ok(h.appelsVers(new RegExp(`/members/${ID.joueur}$`), 'PATCH').some((a) => a.corps.nick === 'Steve_MC'), 'surnom = pseudo Minecraft');

  h.membresBruts.get(ID.joueur).roles = [ID.roleVerifie];
  await h.bouton('verif:accepter', panneau);
  assert.match(texte(h.derniereReponse()), /déjà vérifié/);
});

test('arrivées et départs : rôle automatique, message de bienvenue, logs', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  await configurer(h, { roles: { auto: ID.roleAuto } });
  const salons = h.stockage.guilde(ID.guilde).config.salons;
  const nouveau = h.guilde.members._add(h.membreBrut('1100000000000000099', 'Nouveau', []));
  for (const gestionnaire of h.ctx.evenements.get('guildMemberAdd')) await gestionnaire(nouveau, h.ctx);
  assert.equal(h.appelsVers(new RegExp(`/members/${nouveau.id}/roles/${ID.roleAuto}$`), 'PUT').length, 1);
  const bienvenue = h.dernierMessage(salons.bienvenue);
  assert.match(texte(bienvenue), /Bienvenue <@1100000000000000099> sur \*\*Ivalona\*\*/);
  assert.match(texte(bienvenue), /play\.ivalona\.fr/);
  assert.equal(bienvenue.embeds[0].image.url, 'attachment://accueil.jpg', 'image « Bienvenue » du pack');
  assert.equal(bienvenue.embeds[0].color, 0x86CE0B, 'couleur du logo');
  assert.equal(bienvenue.fichiers[0].nom, 'accueil.jpg');
  assert.match(texte(h.dernierMessage(salons.logs)), /Arrivée/);

  for (const gestionnaire of h.ctx.evenements.get('guildMemberRemove')) await gestionnaire(nouveau, h.ctx);
  assert.match(texte(h.dernierMessage(salons.bienvenue)), /💀 \*\*Nouveau\*\*/);
  assert.match(texte(h.dernierMessage(salons.logs)), /Départ/);
});

test('le bot sans photo de profil prend le logo, une seule fois', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  t.mock.method(console, 'log', () => {});
  assert.equal(await definirAvatar(h.client), true);
  const envoi = h.appelsVers(/^\/users\/@me$/, 'PATCH');
  assert.equal(envoi.length, 1);
  assert.match(envoi[0].corps.avatar, /^data:image\/\w+;base64,iVBORw0KGgo/, 'le PNG du logo est envoyé');
  assert.equal(h.client.user.avatar, 'a1b2c3');
  assert.equal(await definirAvatar(h.client), false, 'un avatar déjà en place n\'est plus touché');
  assert.equal(h.appelsVers(/^\/users\/@me$/, 'PATCH').length, 1);
});

test('une erreur inattendue donne une réponse propre au membre', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  const ping = h.ctx.commandes.get('ping');
  t.mock.method(ping, 'execute', async () => { throw new Error('panne simulée'); });
  t.mock.method(console, 'error', () => {});
  await h.commande('ping');
  const reponse = h.derniereReponse();
  assert.equal(reponse.data.flags, 64, 'visible seulement par le membre');
  assert.match(texte(reponse), /Une erreur est survenue/);
});
