// Parcours complets (vrais objets discord.js, API Discord simulée) : modération, anti-pub, logs,
// niveaux, giveaways, suggestions, statut Minecraft et commandes générales.
const test = require('node:test');
const assert = require('node:assert/strict');
const { Harnais, ID, texte, nouvelId, configurer, sous, opt, STRING, INTEGER, BOOLEAN, USER } = require('./harnais');
const { config } = require('../src/config');
const { fauxServeurMinecraft } = require('./faux-minecraft');
const giveaways = require('../src/modules/giveaways');
const minecraft = require('../src/modules/minecraft');

/** Un vrai message discord.js, comme reçu de Discord. */
function message(h, auteur, contenu, salon = ID.general) {
  const brut = h.messageBrut(salon, { content: contenu }, h.utilisateurs.get(auteur));
  h.messages.set(salon, [...(h.messages.get(salon) || []), brut]);
  return h.client.channels.cache.get(salon).messages._add(brut);
}

async function evenement(h, nom, ...args) {
  for (const gestionnaire of h.ctx.evenements.get(nom)) await gestionnaire(...args, h.ctx);
}

test('modération : avertissements avec sanction automatique, ban, kick, mute, clear, verrou', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  const logs = h.stockage.guilde(ID.guilde).config.salons.logs;
  const membre = (id) => ({ options: [opt('membre', USER, id)], resolus: h.resolusUtilisateur(id) });

  await h.commande('warn', { par: ID.staff, options: sous('ajouter', [opt('membre', USER, ID.proprio), opt('raison', STRING, 'test')]), resolus: h.resolusUtilisateur(ID.proprio) });
  assert.match(texte(h.derniereReponse()), /propriétaire/);

  for (let i = 1; i <= 3; i++) {
    await h.commande('warn', { par: ID.staff, options: sous('ajouter', [opt('membre', USER, ID.joueur), opt('raison', STRING, `spam ${i}`)]), resolus: h.resolusUtilisateur(ID.joueur) });
  }
  assert.match(texte(h.derniereReponse()), /\*\*3\*\* au total[\s\S]*Sanction automatique : 🔇 muet pour 1 h/);
  const timeout = h.appelsVers(new RegExp(`/members/${ID.joueur}$`), 'PATCH').at(-1).corps;
  assert.ok(Date.parse(timeout.communication_disabled_until) > Date.now() + 3_500_000, 'mute d\'une heure');
  assert.match(texte(h.dernierMessage(logs)), /Mute/);
  assert.ok(h.dernierMessage(`9${ID.joueur}`), 'le membre est prévenu en MP');

  await h.commande('warn', { par: ID.staff, options: sous('liste', membre(ID.joueur).options), resolus: membre(ID.joueur).resolus });
  assert.match(texte(h.derniereReponse()), /Avertissements de Steve \(3\)/);
  const numero = h.stockage.guilde(ID.guilde).avertissements[ID.joueur][0].numero;
  await h.commande('warn', { par: ID.staff, options: sous('retirer', [opt('membre', USER, ID.joueur), opt('numero', INTEGER, numero)]), resolus: h.resolusUtilisateur(ID.joueur) });
  assert.equal(h.stockage.guilde(ID.guilde).avertissements[ID.joueur].length, 2);

  await h.commande('mute', { par: ID.staff, options: [opt('membre', USER, ID.joueur), opt('duree', STRING, '99 ans')], resolus: h.resolusUtilisateur(ID.joueur) });
  assert.match(texte(h.derniereReponse()), /Durée invalide/);

  await h.commande('kick', { par: ID.staff, options: [opt('membre', USER, ID.autre), opt('raison', STRING, 'grief')], resolus: h.resolusUtilisateur(ID.autre) });
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.autre}$`), 'DELETE').length, 1);

  await h.commande('ban', { par: ID.staff, options: [opt('membre', USER, ID.joueur), opt('raison', STRING, 'triche')], resolus: h.resolusUtilisateur(ID.joueur) });
  assert.equal(h.appelsVers(new RegExp(`/bans/${ID.joueur}$`), 'PUT').length, 1);
  assert.match(texte(h.derniereReponse()), /a été banni/);
  assert.match(texte(h.dernierMessage(logs)), /Bannissement[\s\S]*triche/);

  await h.commande('unban', { par: ID.staff, options: [opt('id', STRING, '123456789012345678')] });
  assert.match(texte(h.derniereReponse()), /Aucun bannissement/);

  for (let i = 0; i < 3; i++) message(h, ID.autre, `message ${i}`);
  await h.commande('clear', { par: ID.staff, options: [opt('nombre', INTEGER, 2)] });
  assert.equal(h.appelsVers(/bulk-delete$/, 'POST').at(-1).corps.messages.length, 2);

  await h.commande('verrouiller', { par: ID.proprio, options: [] });
  const verrou = h.appelsVers(new RegExp(`/channels/${ID.general}/permissions/${ID.guilde}$`), 'PUT').at(-1).corps;
  assert.ok(BigInt(verrou.deny) & 2048n, 'Envoyer des messages refusé à @everyone');
});

test('anti-pub et logs des messages supprimés ou modifiés', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  await configurer(h, { roles: { staff: ID.roleStaff } });
  const logs = h.stockage.guilde(ID.guilde).config.salons.logs;

  const pub = message(h, ID.joueur, 'rejoignez discord.gg/autreserveur');
  await evenement(h, 'messageCreate', pub);
  assert.equal(h.appelsVers(new RegExp(`/messages/${pub.id}$`), 'DELETE').length, 1);
  assert.match(texte(h.dernierMessage(logs)), /Invitation supprimée/);

  const pubStaff = message(h, ID.staff, 'partenaire : discord.gg/partenaire');
  await evenement(h, 'messageCreate', pubStaff);
  assert.equal(h.appelsVers(new RegExp(`/messages/${pubStaff.id}$`), 'DELETE').length, 0, 'le staff peut poster des invitations');

  const supprime = message(h, ID.joueur, 'message effacé');
  await evenement(h, 'messageDelete', supprime);
  assert.match(texte(h.dernierMessage(logs)), /Message supprimé[\s\S]*message effacé/);

  const avant = message(h, ID.joueur, 'avant');
  const apres = h.client.channels.cache.get(ID.general).messages._add({ ...h.messageBrut(ID.general, { content: 'après' }, h.utilisateurs.get(ID.joueur), avant.id) }, false);
  await evenement(h, 'messageUpdate', avant, apres);
  assert.match(texte(h.dernierMessage(logs)), /Message modifié[\s\S]*avant[\s\S]*après/);
});

test('niveaux : XP par message, délai, montée de niveau, phase, récompense, classement', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  await h.commande('config', { par: ID.proprio, options: sous('recompense', [opt('niveau', INTEGER, 1), opt('role', 8, ID.roleJava)]), resolus: h.resolusRoles([ID.roleJava]) });
  const salonNiveaux = h.stockage.guilde(ID.guilde).config.salons.niveaux;
  t.mock.method(Math, 'random', () => 0.999); // 25 XP par message
  const niveaux = require('../src/modules/niveaux');
  let maintenant = 1_000_000;
  for (let i = 0; i < 3; i++) {
    await niveaux.gagnerXp(message(h, ID.joueur, 'salut'), h.ctx, (maintenant += 61_000));
  }
  assert.equal(await niveaux.gagnerXp(message(h, ID.joueur, 'trop vite'), h.ctx, maintenant + 1000), null, 'délai d\'une minute');
  const montee = await niveaux.gagnerXp(message(h, ID.joueur, 'level up ?'), h.ctx, (maintenant += 61_000));
  assert.deepEqual(montee, { avant: 0, apres: 1 });
  assert.match(texte(h.dernierMessage(salonNiveaux)), /GG <@1100000000000000004>, tu passes \*\*niveau 1\*\*/);
  assert.equal(h.appelsVers(new RegExp(`/members/${ID.joueur}/roles/${ID.roleJava}$`), 'PUT').length, 1, 'récompense du niveau 1');
  assert.equal(h.stockage.guilde(ID.guilde).xp[ID.joueur].messages, 5);

  await niveaux.gagnerXp(message(h, ID.bot, 'je suis un bot'), h.ctx, maintenant + 120_000);
  assert.equal(h.stockage.guilde(ID.guilde).xp[ID.bot], undefined, 'les bots ne gagnent rien');

  await h.commande('xp', { par: ID.proprio, options: sous('donner', [opt('membre', USER, ID.autre), opt('quantite', INTEGER, 1200)]), resolus: h.resolusUtilisateur(ID.autre) });
  assert.match(texte(h.derniereReponse()), /1200 XP\*\* \(niveau 5\)/);
  await h.commande('rang', { options: [opt('membre', USER, ID.autre)], resolus: h.resolusUtilisateur(ID.autre) });
  assert.match(texte(h.derniereReponse()), /⛏️ Souterrain[\s\S]*#1/);
  await h.commande('classement');
  assert.match(texte(h.derniereReponse()), /🥇 <@1100000000000000006>[\s\S]*🥈 <@1100000000000000004>/);
});

test('giveaways : participation, rôle requis, fin automatique, relance', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('giveaway', { par: ID.proprio, options: sous('lancer', [opt('duree', STRING, '2 jours et demi')]) });
  assert.match(texte(h.derniereReponse()), /Durée invalide/);
  await h.commande('giveaway', { par: ID.proprio, options: sous('lancer', [opt('duree', STRING, '1h'), opt('prix', STRING, 'Grade VIP'), opt('role_requis', 8, ID.roleVerifie)]), resolus: h.resolusRoles([ID.roleVerifie]) });
  const annonce = h.dernierMessage(ID.general);
  assert.match(texte(annonce), /Grade VIP/);

  await h.bouton('gw:participer', annonce, { par: ID.joueur });
  assert.match(texte(h.derniereReponse()), /réservé au rôle/);
  h.membresBruts.get(ID.joueur).roles = [ID.roleVerifie];
  await h.bouton('gw:participer', annonce, { par: ID.joueur });
  await h.bouton('gw:participer', annonce, { par: ID.autre });
  const miseAJour = h.reponses.filter((r) => r.type === 7).at(-1).data;
  assert.equal(miseAJour.components[0].components[0].label, 'Participer (2)');
  await h.bouton('gw:participer', annonce, { par: ID.joueur });
  assert.match(texte(h.derniereReponse()), /ne participes plus/);

  const gw = h.stockage.guilde(ID.guilde).giveaways[annonce.id];
  assert.deepEqual(gw.participants, [ID.autre]);
  gw.fin = Date.now() - 1;
  await giveaways.verifierFins(h.ctx);
  assert.ok(gw.termine);
  assert.deepEqual(gw.gagnantsTires, [ID.autre]);
  assert.match(texte(h.dernierMessage(ID.general)), /Félicitations <@1100000000000000006>/);
  assert.match(texte(annonce), /terminé/, 'le message du giveaway est mis à jour');

  await h.bouton('gw:participer', annonce, { par: ID.joueur });
  assert.match(texte(h.derniereReponse()), /est terminé/);
  await h.commande('giveaway', { par: ID.proprio, options: sous('relancer', [opt('message_id', STRING, annonce.id)]) });
  assert.match(texte(h.derniereReponse()), /Tirage fait : <@1100000000000000006>/);
});

test('suggestions : publication, fil, votes, réponse du staff, votes fermés', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  const idee = [opt('idee', STRING, 'Ajouter une phase « Cerisiers » au OneBlock')];
  await h.commande('suggestion', { options: sous('proposer', idee) });
  assert.match(texte(h.derniereReponse()), /pas configuré/);
  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  await configurer(h, { roles: { staff: ID.roleStaff } });
  const salon = h.stockage.guilde(ID.guilde).config.salons.suggestions;

  await h.commande('suggestion', { options: sous('proposer', idee) });
  const publication = h.dernierMessage(salon);
  assert.match(texte(publication), /Suggestion n°1[\s\S]*Cerisiers/);
  assert.equal(h.appelsVers(new RegExp(`/messages/${publication.id}/threads$`), 'POST').length, 1);
  await h.commande('suggestion', { options: sous('proposer', idee) });
  assert.match(texte(h.derniereReponse()), /Attends encore/);

  await h.bouton('sugg:pour:1', publication, { par: ID.joueur });
  await h.bouton('sugg:contre:1', publication, { par: ID.autre });
  await h.bouton('sugg:pour:1', publication, { par: ID.autre });
  const boutons = h.reponses.filter((r) => r.type === 7).at(-1).data.components[0].components;
  assert.deepEqual(boutons.map((b) => b.label), ['2', '0']);

  const reponse = sous('repondre', [opt('numero', INTEGER, 1), opt('statut', STRING, 'acceptee'), opt('reponse', STRING, 'Prévu pour la 26.3')]);
  await h.commande('suggestion', { par: ID.joueur, options: reponse });
  assert.match(texte(h.derniereReponse()), /Réservé au staff/);
  await h.commande('suggestion', { par: ID.staff, options: reponse });
  assert.match(texte(publication), /✅ Acceptée[\s\S]*Prévu pour la 26\.3/);
  assert.ok(publication.components[0].components.every((b) => b.disabled), 'votes fermés');
  assert.ok(h.dernierMessage(`9${ID.joueur}`), 'l\'auteur est prévenu');
  await h.bouton('sugg:contre:1', publication, { par: ID.proprio });
  assert.match(texte(h.derniereReponse()), /votes sont fermés/);
});

test('Minecraft : /statut, /ip, statut en direct, compteur de joueurs, /skin', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  const serveur = await fauxServeurMinecraft({ version: { name: '1.7.2-26.3' }, players: { online: 3, max: 500 }, description: '§6Ivalona • OneBlock 26.2' });
  const reglagesInitiaux = { ...config.serveur };
  Object.assign(config.serveur, { ip: '127.0.0.1', port: serveur.address().port });
  t.after(() => { Object.assign(config.serveur, reglagesInitiaux); serveur.close(); });

  await h.commande('statut');
  const statut = h.reponses.filter((r) => r.type === 'edition').at(-1);
  assert.match(texte(statut), /🟢 Ivalona est en ligne[\s\S]*\*\*3\*\* \/ 500[\s\S]*1\.7\.2 à 26\.3/);
  await h.commande('ip');
  assert.match(texte(h.derniereReponse()), /Rejoindre Ivalona[\s\S]*3 joueurs en ligne/);
  assert.equal(h.derniereReponse().data.embeds[0].image.url, 'attachment://banniere.jpg');
  assert.equal(h.derniereReponse().fichiers[0].name, 'banniere.jpg');

  await h.commande('config', { par: ID.proprio, options: sous('installer') });
  const salons = h.stockage.guilde(ID.guilde).config.salons;
  await minecraft.tache(h.ctx);
  const enDirect = h.dernierMessage(salons.statut);
  assert.match(texte(enDirect), /en ligne/);
  await minecraft.tache(h.ctx);
  assert.equal(h.messages.get(salons.statut).length, 1, 'le même message est modifié, pas un nouveau');
  assert.ok(h.appelsVers(new RegExp(`/messages/${enDirect.id}$`), 'PATCH').length >= 1);
  const renommage = h.appelsVers(new RegExp(`^/channels/${salons.compteur}$`), 'PATCH');
  assert.equal(renommage.length, 1, 'renommé une seule fois (limite de Discord)');
  assert.equal(renommage[0].corps.name, '🟢 En ligne : 3');

  t.mock.method(globalThis, 'fetch', async () => ({ ok: true, status: 200, json: async () => ({ id: '069a79f444e94726a5befca90e38aaf5', name: 'Notch' }) }));
  await h.commande('skin', { options: [opt('pseudo', STRING, 'notch')] });
  const skin = h.reponses.filter((r) => r.type === 'edition').at(-1).data;
  assert.equal(skin.embeds[0].image.url, 'https://mc-heads.net/body/069a79f444e94726a5befca90e38aaf5/right');
  await h.commande('skin', { options: [opt('pseudo', STRING, 'pas un pseudo!')] });
  assert.match(texte(h.derniereReponse()), /3 à 16 caractères/);
});

test('général : /aide par catégorie, /membre, /sondage, /annonce', async (t) => {
  const h = new Harnais();
  t.after(() => h.fermer());
  await h.commande('aide');
  const aide = h.derniereReponse().data;
  assert.equal(aide.embeds[0].image.url, 'attachment://aide.jpg', 'image « Aide & commandes » du pack');
  assert.equal(h.derniereReponse().fichiers[0].name, 'aide.jpg');
  const valeur = aide.components[0].components[0].options.find((o) => o.value.includes('Modération')).value;
  await h.selection('aide:categorie', [valeur], { ...h.messageBrut(ID.general, aide), flags: 64 });
  assert.match(texte(h.derniereReponse()), /\/ban\*\* 🔒/);
  assert.equal(h.derniereReponse().data.embeds[0].image.url, 'attachment://aide.jpg', 'l\'image reste sur chaque page');

  await configurer(h, { roles: { staff: ID.roleStaff } });
  h.stockage.guilde(ID.guilde).profils[ID.autre] = { pseudo: 'Herobrine' };
  await h.commande('membre', { par: ID.staff, options: [opt('membre', USER, ID.autre)], resolus: h.resolusUtilisateur(ID.autre) });
  assert.match(texte(h.derniereReponse()), /`Herobrine`[\s\S]*Avertissements/);
  await h.commande('membre', { par: ID.joueur, options: [opt('membre', USER, ID.autre)], resolus: h.resolusUtilisateur(ID.autre) });
  assert.doesNotMatch(texte(h.derniereReponse()), /Avertissements/, 'seul le staff voit les avertissements');

  await h.commande('sondage', { par: ID.staff, options: [opt('question', STRING, 'Prochaine phase ?'), opt('reponses', STRING, 'Cerisiers | Champignons'), opt('choix_multiple', BOOLEAN, true)] });
  const sondage = h.derniereReponse().data.poll;
  assert.deepEqual(sondage.answers.map((a) => a.poll_media.text), ['Cerisiers', 'Champignons']);
  assert.equal(sondage.allow_multiselect, true);

  await h.commande('annonce', { par: ID.proprio, options: [opt('salon', 7, ID.general), opt('mention', STRING, 'everyone')], resolus: h.resolusSalon(ID.general) });
  assert.equal(h.derniereReponse().type, 9);
  await h.formulaire('annonce:envoyer', { titre: 'Mise à jour 26.3', message: 'Nouvelle phase !\nVenez tester.' }, { par: ID.proprio });
  const publiee = h.dernierMessage(ID.general);
  assert.equal(publiee.content, '@everyone');
  assert.deepEqual(publiee.allowed_mentions.parse, ['everyone']);
  assert.match(texte(publiee), /Mise à jour 26\.3[\s\S]*Venez tester/);
  assert.ok(nouvelId());
});
