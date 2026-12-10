// Tests sans Discord : configuration, commandes, durées, niveaux, ping Minecraft, stockage, transcript.
// Lancer : npm test (ou node --test tests/)
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');

const { config, verifierConfig } = require('../src/config');
const { assembler, chargerEnv, MODULES, PERMISSIONS_BOT } = require('../src/demarrage');
const { lireDuree, ecrireDuree } = require('../src/outils/duree');
const niv = require('../src/outils/niveaux');
const mc = require('../src/outils/minecraft');
const { Stockage } = require('../src/stockage');
const { htmlTranscript } = require('../src/outils/transcript');
const { voter } = require('../src/modules/suggestions');
const { tirer } = require('../src/modules/giveaways');
const { INVITATION } = require('../src/modules/moderation');
const { fauxServeurMinecraft } = require('./faux-minecraft');
const { image } = require('../src/outils/images');

// ------------------------------------------------------------------------------------ config
test('config.json est valide et vise play.ivalona.fr', () => {
  assert.deepEqual(verifierConfig(config), []);
  assert.equal(config.serveur.ip, 'play.ivalona.fr');
});

test('verifierConfig repère les erreurs courantes', () => {
  const casse = JSON.parse(JSON.stringify(config));
  casse.couleurs.principale = 'orange';
  casse.tickets.types[0].questions.push(...Array(5).fill({ label: 'x', style: 'court' }));
  casse.tickets.types[1].id = casse.tickets.types[0].id;
  casse.moderation.sanctionsAuto.push({ avertissements: 9, action: 'exil' });
  casse.images.accueil = 'images/absente.png';
  casse.images.aide = 'images/aide.bmp';
  const erreurs = verifierConfig(casse).join('\n');
  for (const attendu of ['couleurs.principale', '5 questions au plus', 'id déjà utilisé', 'exil', 'images.accueil : fichier', 'images.aide : format']) {
    assert.match(erreurs, new RegExp(attendu));
  }
});

test('le pack d\'images est en place et le bot est aux couleurs du logo', () => {
  for (const nom of ['logo', 'banniere', 'accueil', 'tickets', 'aide']) {
    const visuel = image(nom);
    assert.match(visuel.url, new RegExp(`^attachment://${nom}\\.(png|jpg)$`), nom);
    assert.equal(visuel.fichiers.length, 1);
    assert.ok(fs.statSync(visuel.fichiers[0].attachment).size < 300_000, `${nom} reste léger à envoyer`);
  }
  assert.equal(config.couleurs.principale, '#86CE0B');
  const sauvegarde = config.images;
  config.images = { aide: 'https://exemple.fr/aide.png', tickets: '' };
  try {
    assert.deepEqual(image('aide'), { url: 'https://exemple.fr/aide.png', fichiers: [] });
    assert.deepEqual(image('tickets'), { url: null, fichiers: [] });
    assert.deepEqual(image('inconnue'), { url: null, fichiers: [] });
  } finally {
    config.images = sauvegarde;
  }
});

// ---------------------------------------------------------------------------------- commandes
test('les messages Discord prêts à envoyer tiennent dans Discord et citent de vraies commandes', () => {
  const doc = fs.readFileSync(path.join(__dirname, '..', 'docs', 'messages-discord.md'), 'utf8');
  const messages = [...doc.matchAll(/^````\n([\s\S]*?)\n````$/gm)].map((m) => m[1]);
  assert.equal(messages.length, 10, '3 messages de présentation et 7 d\'installation');
  const { commandes } = assembler();
  const existe = (nom, sous) => {
    const json = commandes.get(nom)?.data.toJSON();
    return Boolean(json) && (!sous || (json.options || []).some((o) => o.type === 1 && o.name === sous));
  };
  for (const [i, message] of messages.entries()) {
    assert.ok(message.length <= 2000, `message ${i + 1} : ${message.length} caractères (2 000 au plus sans Nitro)`);
    for (const [, nom, sous] of message.matchAll(/`\/([a-z]+)(?: ([a-z]+))?/g)) {
      assert.ok(existe(nom, sous), `message ${i + 1} : /${nom}${sous ? ` ${sous}` : ''} n'existe pas`);
    }
  }
  assert.match(messages[0], /play\.ivalona\.fr/);
  assert.match(messages.join('\n'), /permissions=564359105866838/, 'le lien d\'invitation donne les permissions du bot');
  assert.equal(PERMISSIONS_BOT.reduce((a, b) => a | b, 0n), 564359105866838n);
  assert.match(messages[5], new RegExp(`${commandes.size} commandes slash`), 'la console annoncée compte les vraies commandes');
});

test('les commandes slash respectent les limites de Discord', () => {
  const { commandes, composants } = assembler();
  assert.ok(commandes.size >= 25 && commandes.size <= 100, `${commandes.size} commandes`);
  const tailleTexte = (o) => (o.name?.length || 0) + (o.description?.length || 0) + (o.value ? String(o.value).length : 0)
    + (o.options || []).reduce((n, x) => n + tailleTexte(x), 0) + (o.choices || []).reduce((n, x) => n + x.name.length + String(x.value).length, 0);
  for (const commande of commandes.values()) {
    const json = commande.data.toJSON(); // lève une erreur si une option obligatoire suit une facultative
    assert.match(json.name, /^[a-z0-9_-]{1,32}$/);
    assert.ok(json.description.length <= 100, `/${json.name}`);
    assert.ok(tailleTexte(json) <= 4000, `/${json.name} : ${tailleTexte(json)} caractères (4 000 au plus)`);
    assert.ok((json.options || []).length <= 25, `/${json.name} : trop d'options`);
  }
  for (const attendu of ['ticket', 'roles', 'verif', 'gw', 'sugg', 'aide', 'annonce']) assert.ok(composants.has(attendu), attendu);
});

test('chaque module a une catégorie et l\'aide tient dans un menu', () => {
  const categories = MODULES.map((m) => m.categorie);
  assert.equal(new Set(categories).size, categories.length);
  assert.ok(MODULES.filter((m) => (m.commandes || []).length).length <= 25);
});

// ---------------------------------------------------------------------------------- durées
test('lireDuree comprend les écritures courantes', () => {
  assert.equal(lireDuree('10m'), 600_000);
  assert.equal(lireDuree('1h30'), 5_400_000);
  assert.equal(lireDuree('1h 30min'), 5_400_000);
  assert.equal(lireDuree('2j'), 172_800_000);
  assert.equal(lireDuree('1sem'), 604_800_000);
  assert.equal(lireDuree('45s'), 45_000);
  for (const faux of ['', 'abc', '10x', '0m', 'h1', '10']) assert.equal(lireDuree(faux), null, faux);
});

test('ecrireDuree donne un texte lisible', () => {
  assert.equal(ecrireDuree(5_400_000), '1 h 30 min');
  assert.equal(ecrireDuree(90_061_000), '1 j 1 h');
  assert.equal(ecrireDuree(0), '0 s');
});

// --------------------------------------------------------------------------------- niveaux
test('niveaux : formule, aller-retour et phases', () => {
  assert.equal(niv.xpPourPasser(0), 100);
  assert.deepEqual(niv.niveauDepuisXp(99), { niveau: 0, xpDansNiveau: 99, xpRequis: 100 });
  assert.equal(niv.niveauDepuisXp(100).niveau, 1);
  for (let n = 0; n <= 60; n++) {
    const total = niv.xpTotalPourNiveau(n);
    assert.equal(niv.niveauDepuisXp(total).niveau, n);
    assert.equal(niv.niveauDepuisXp(total - 1).niveau, Math.max(0, n - 1));
  }
  assert.equal(niv.phase(0, config.niveaux.phases).nom, '🌱 Plaines');
  assert.equal(niv.phase(42, config.niveaux.phases).nom, '🔥 Nether');
  assert.equal(niv.barre(0.5), '🟩🟩🟩🟩🟩⬛⬛⬛⬛⬛');
  const c = niv.classement({ a: { xp: 10 }, b: { xp: 300 }, c: { xp: 0 } });
  assert.deepEqual(c.map((x) => [x.id, x.rang]), [['b', 1], ['a', 2]]);
});

// --------------------------------------------------------------------------- serveur Minecraft
const REPONSE_IVALONA = {
  version: { name: '1.7.2-26.3', protocol: 777 },
  players: { online: 3, max: 500, sample: [{ name: 'Steve', id: 'x' }, { name: '§aAnnonce', id: 'y' }] },
  description: { text: '', extra: [{ text: '§6§lIvalona', extra: [{ text: ' • OneBlock 26.2' }] }, { text: '\n  Casse des blocs !' }] },
};

test('ping direct d\'un serveur Minecraft (protocole Server List Ping)', async () => {
  const serveur = await fauxServeurMinecraft(REPONSE_IVALONA);
  try {
    const { port } = serveur.address();
    const brut = await mc.pingDirect('127.0.0.1', port);
    assert.equal(brut.reponse.players.online, 3);
    assert.ok(brut.latence >= 0);
    const etat = await mc.statutServeur({ ip: '127.0.0.1', port, apiSecours: false, forcer: true });
    assert.equal(etat.enLigne, true);
    assert.deepEqual(etat.joueurs, { enLigne: 3, max: 500, liste: ['Steve'] });
    assert.equal(etat.version, '1.7.2 à 26.3');
    assert.equal(etat.motd, 'Ivalona • OneBlock 26.2\nCasse des blocs !');
    assert.equal(etat.source, 'direct');
  } finally {
    serveur.close();
  }
});

test('serveur éteint : hors ligne, puis l\'API de secours prend le relais', async (t) => {
  const libre = await new Promise((ok) => { const s = net.createServer().listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => ok(port)); }); });
  const horsLigne = await mc.statutServeur({ ip: '127.0.0.1', port: libre, apiSecours: false, forcer: true });
  assert.equal(horsLigne.enLigne, false);

  t.mock.method(globalThis, 'fetch', async (url) => {
    assert.match(String(url), /api\.mcsrvstat\.us\/3\/127\.0\.0\.1/);
    return { ok: true, json: async () => ({ online: true, players: { online: 7, max: 500, list: [{ name: 'Alex' }] }, version: '1.7.2-26.3', motd: { clean: ['  Ivalona • OneBlock 26.2', ' Casse des blocs ! '] } }) };
  });
  const secours = await mc.statutServeur({ ip: '127.0.0.1', port: libre, apiSecours: true, forcer: true });
  assert.equal(secours.enLigne, true);
  assert.equal(secours.source, 'api');
  assert.equal(secours.joueurs.enLigne, 7);
  assert.equal(secours.motd, 'Ivalona • OneBlock 26.2\nCasse des blocs !');
});

test('l\'enregistrement SRV de play.ivalona.fr donne le vrai port', async (t) => {
  const dns = require('node:dns').promises;
  t.mock.method(dns, 'resolveSrv', async (nom) => {
    assert.equal(nom, '_minecraft._tcp.play.ivalona.fr');
    return [{ name: 'play.ivalona.fr', port: 25003, priority: 0, weight: 5 }];
  });
  assert.deepEqual(await mc.resoudre('play.ivalona.fr', null), { hote: 'play.ivalona.fr', port: 25003 });
  assert.deepEqual(await mc.resoudre('play.ivalona.fr', 25570), { hote: 'play.ivalona.fr', port: 25570 });
  t.mock.method(dns, 'resolveSrv', async () => { throw new Error('ENOTFOUND'); });
  assert.deepEqual(await mc.resoudre('autre.fr', null), { hote: 'autre.fr', port: 25565 });
});

test('VarInt : aller-retour, y compris -1 du handshake', () => {
  for (const n of [0, 1, 127, 128, 255, 25_565, 2_097_151, -1]) {
    const lu = mc.lireVarint(mc.varint(n));
    assert.equal(lu.valeur, n);
  }
  assert.equal(mc.varint(-1).length, 5);
});

// --------------------------------------------------------------------------------- stockage
test('stockage : sauvegarde atomique, champs complétés, fichier abîmé gardé de côté', () => {
  const dossier = fs.mkdtempSync(path.join(os.tmpdir(), 'stockage-'));
  try {
    const s = new Stockage(dossier);
    s.guilde('1').xp.a = { xp: 50 };
    s.sauverMaintenant();
    const ancien = JSON.parse(fs.readFileSync(path.join(dossier, 'donnees.json'), 'utf8'));
    delete ancien.guildes['1'].giveaways; // fichier d'une version plus ancienne
    fs.writeFileSync(path.join(dossier, 'donnees.json'), JSON.stringify(ancien));
    const relu = new Stockage(dossier).guilde('1');
    assert.equal(relu.xp.a.xp, 50);
    assert.deepEqual(relu.giveaways, {});
    fs.writeFileSync(path.join(dossier, 'donnees.json'), '{ abîmé');
    const neuf = new Stockage(dossier);
    assert.deepEqual(neuf.donnees.guildes, {});
    assert.ok(fs.readdirSync(dossier).some((f) => f.includes('illisible')));
  } finally {
    fs.rmSync(dossier, { recursive: true, force: true });
  }
});

test('chargerEnv lit CLE=valeur sans écraser les variables de l\'hébergeur', () => {
  const dossier = fs.mkdtempSync(path.join(os.tmpdir(), 'variables-'));
  const fichier = path.join(dossier, 'variables');
  fs.writeFileSync(fichier, '# commentaire\nTEST_IVALONA_A="avec guillemets"\nexport TEST_IVALONA_B=simple\r\nTEST_IVALONA_C=fichier\n');
  process.env.TEST_IVALONA_C = 'hebergeur';
  try {
    chargerEnv(fichier);
    assert.equal(process.env.TEST_IVALONA_A, 'avec guillemets');
    assert.equal(process.env.TEST_IVALONA_B, 'simple');
    assert.equal(process.env.TEST_IVALONA_C, 'hebergeur');
  } finally {
    for (const cle of ['A', 'B', 'C']) delete process.env[`TEST_IVALONA_${cle}`];
    fs.rmSync(dossier, { recursive: true, force: true });
  }
});

// ------------------------------------------------------------------------------- divers
test('transcript : le HTML échappe le contenu des messages', () => {
  const html = htmlTranscript({
    titre: 'Ticket #support-0001', sousTitre: 'essai',
    messages: [{ content: '<script>alert(1)</script>', createdTimestamp: Date.now(), author: { username: 'Steve' }, embeds: [], attachments: new Map() }],
  });
  assert.ok(!html.includes('<script>'));
  assert.ok(html.includes('&lt;script&gt;'));
});

test('suggestions : un vote par membre, qu\'on peut changer ou retirer', () => {
  const s = { pour: [], contre: [] };
  assert.equal(voter(s, 'a', 'pour'), 'ajoute');
  voter(s, 'b', 'contre');
  voter(s, 'a', 'contre'); // change de camp
  assert.deepEqual(s, { pour: [], contre: ['b', 'a'] });
  assert.equal(voter(s, 'a', 'contre'), 'retire');
  assert.deepEqual(s.contre, ['b']);
});

test('giveaways : tirage sans doublon et jamais plus que les participants', () => {
  const gagnants = tirer(['a', 'b', 'b', 'c', 'd'], 3);
  assert.equal(gagnants.length, 3);
  assert.equal(new Set(gagnants).size, 3);
  assert.deepEqual(tirer(['a'], 5), ['a']);
  assert.deepEqual(tirer([], 2), []);
});

test('anti-pub : repère les invitations Discord', () => {
  for (const pub of ['viens sur discord.gg/abc', 'https://discord.com/invite/xYz-1', 'discordapp.com/invite/test']) assert.ok(INVITATION.test(pub), pub);
  for (const ok of ['discord est cool', 'play.ivalona.fr', 'https://ivalona.fr/discord']) assert.ok(!INVITATION.test(ok), ok);
});
