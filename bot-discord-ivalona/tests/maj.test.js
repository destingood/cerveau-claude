// Mises à jour par /maj : le moteur (src/outils/maj.js), le superviseur, la commande et l'alerte dans les logs.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const maj = require('../src/outils/maj');
const { lancer } = require('../src/superviseur');
const { config } = require('../src/config');
const moduleMaj = require('../src/modules/maj');
const { fauxGithub } = require('./faux-github');
const { Harnais, ID, texte, configurer } = require('./harnais');

const CONFIG = fs.readFileSync(path.join(__dirname, '..', 'config.json'), 'utf8');
const DEPOT = 'destingood/bot-ivalona';
const JETON = 'jeton-de-test';
const A1 = 'module.exports = 1;\n';

const V1 = {
  'index.js': 'require(\'./src/a\');\n',
  'src/a.js': A1,
  'images/x.png': 'image d\'origine',
  'config.json': CONFIG,
  'package.json': JSON.stringify({ name: 'bot', version: '1.0.0' }),
  'NOUVEAUTES.md': '# Nouveautés\n\n## 1.0.0\n- Première version.\n',
};

/** Version 1.1.0 du dépôt, avec des fichiers qui ne doivent jamais arriver sur l'hébergeur. */
function v2() {
  const reglages = JSON.parse(CONFIG);
  reglages.statut.intervalleSecondes = 90;
  reglages.nouveauReglage = { actif: true };
  return {
    ...V1,
    'src/a.js': 'module.exports = 2;\n',
    'src/b.js': 'module.exports = \'b\';\n',
    'config.json': `${JSON.stringify(reglages, null, 2)}\n`,
    'package.json': JSON.stringify({ name: 'bot', version: '1.1.0' }),
    'NOUVEAUTES.md': '# Nouveautés\n\n## 1.1.0\n- Mises à jour par /maj.\n\n## 1.0.0\n- Première version.\n',
    'tests/a.test.js': 'pas pour l\'hébergeur',
    '.env': 'DISCORD_TOKEN=pirate\n',
    'data/donnees.json': '{"pirate":true}',
  };
}

/** Dossier du bot sur l'hébergeur, installé à la main : la version 1.0.0, son .env, ses données, ses paquets. */
function dossierBot(t) {
  const racine = fs.mkdtempSync(path.join(os.tmpdir(), 'bot-maj-'));
  t.after(() => fs.rmSync(racine, { recursive: true, force: true }));
  const fichiers = {
    ...V1, '.env': 'DISCORD_TOKEN=secret\n', 'data/donnees.json': '{"guildes":{}}', 'node_modules/discord.js/index.js': '// paquet',
    '.npm/_cacache/index': 'cache npm de l\'hébergeur',
  };
  for (const [chemin, contenu] of Object.entries(fichiers)) {
    fs.mkdirSync(path.dirname(path.join(racine, chemin)), { recursive: true });
    fs.writeFileSync(path.join(racine, chemin), contenu);
  }
  return racine;
}

const lire = (racine, chemin) => fs.readFileSync(path.join(racine, chemin), 'utf8');
const existe = (racine, chemin) => fs.existsSync(path.join(racine, chemin));

async function contexte(t) {
  const gh = fauxGithub({ depot: DEPOT, jeton: JETON });
  const api = await gh.demarrer();
  t.after(() => gh.fermer());
  const racine = dossierBot(t);
  return { gh, racine, opts: { depot: DEPOT, jeton: JETON, api, racine } };
}

test('empreintes git, chemins acceptés, nouveautés et versions', () => {
  assert.equal(maj.shaBlob(Buffer.from('hello\n')), 'ce013625030ba8dba906f756967f9e9ca394464a', 'même empreinte que git hash-object');
  for (const chemin of ['src/a.js', 'images/logo.png', '.gitignore', 'config.json', 'docs/messages-discord.md']) {
    assert.ok(maj.cheminAccepte(chemin), chemin);
  }
  for (const chemin of ['.env', '.env.local', 'data', 'data/donnees.json', 'node_modules/x/index.js', '.git/config', 'tests/a.test.js',
    '.github/workflows/x.yml', '.npm/_cacache/index', '../index.js', 'src/../../x', '/etc/passwd', 'a//b', 'C:/x', 'src\\a.js', '']) {
    assert.ok(!maj.cheminAccepte(chemin), chemin);
  }
  const notes = maj.nouveautes('# N\n\n## 1.2.0\n- deux\n\n## 1.1.0 (juin)\n- un\n\n## 1.0.0\n- zéro\n', '1.0.0');
  assert.deepEqual(notes, [{ version: '1.2.0', texte: '- deux' }, { version: '1.1.0', texte: '- un' }]);
  assert.equal(maj.nouveautes('## 1.0.0\n- a', null).length, 1, 'version inconnue : tout est nouveau');
  assert.ok(maj.comparerVersions('1.10.0', '1.9.3') > 0);
});

test('config.json : fusion à trois, l\'hébergeur garde ses réglages', () => {
  const base = { a: 1, b: { c: 2, d: 3 }, liste: [1, 2], retire: true };
  const local = { a: 1, b: { c: 20, d: 3 }, liste: [1, 2], retire: true, perso: 'x' };
  const distant = { a: 5, b: { c: 2, d: 4, e: 6 }, liste: [1, 2, 3] };
  const { valeur, conflits } = maj.fusionner(base, local, distant);
  assert.deepEqual(valeur, { a: 5, b: { c: 20, d: 4, e: 6 }, liste: [1, 2, 3], perso: 'x' });
  assert.deepEqual(conflits, []);
  assert.deepEqual(maj.fusionner({ a: 1 }, { a: 2 }, { a: 3 }), { valeur: { a: 2 }, conflits: ['a'] }, 'changé des deux côtés : l\'hébergeur gagne');
});

test('la version de package.json a ses nouveautés et le bot suit son dépôt privé', () => {
  const paquet = require('../package.json');
  const verrou = require('../package-lock.json');
  assert.equal(verrou.version, paquet.version);
  assert.equal(verrou.packages[''].version, paquet.version);
  const notes = maj.nouveautes(fs.readFileSync(path.join(__dirname, '..', 'NOUVEAUTES.md'), 'utf8'), null);
  assert.equal(notes[0].version, paquet.version, 'la première section de NOUVEAUTES.md est la version de package.json');
  assert.equal(config.maj.depot, DEPOT);
});

test('première mise à jour : seuls les fichiers changés par le dépôt, réglages et fichiers protégés intacts', async (t) => {
  const { gh, racine, opts } = await contexte(t);
  maj.initialiser(racine); // premier démarrage de la version installée à la main
  assert.deepEqual(Object.keys(maj.lireEtat(racine).fichiers).sort(), Object.keys(V1).sort(), 'ni secrets, ni data, ni paquets, ni cache npm');
  const reglages = JSON.parse(CONFIG);
  reglages.couleurs.principale = '#123456';
  fs.writeFileSync(path.join(racine, 'config.json'), JSON.stringify(reglages, null, 2));
  fs.writeFileSync(path.join(racine, 'images/x.png'), 'image perso');
  const sha = gh.publier(v2(), 'v2');

  const plan = await maj.preparer(opts);
  assert.equal(plan.aJour, false);
  assert.equal(plan.versionLocale, '1.0.0');
  assert.equal(plan.versionDistante, '1.1.0');
  assert.deepEqual(plan.nouveautes, [{ version: '1.1.0', texte: '- Mises à jour par /maj.' }]);
  assert.deepEqual(plan.ecrire.map((f) => f.chemin).sort(), ['NOUVEAUTES.md', 'config.json', 'package.json', 'src/a.js', 'src/b.js']);
  assert.deepEqual(plan.gardes, ['images/x.png'], 'image remplacée sur l\'hébergeur et pas changée dans le dépôt : gardée');
  assert.deepEqual(plan.conflitsConfig, []);
  assert.deepEqual(plan.supprimer, []);
  assert.equal(plan.dependances, true);

  assert.deepEqual(await maj.installer(plan, { par: ID.proprio, guilde: ID.guilde }), { redemarrer: true, lanceur: false });
  assert.equal(lire(racine, 'src/a.js'), 'module.exports = 2;\n');
  assert.equal(lire(racine, 'src/b.js'), 'module.exports = \'b\';\n');
  const fusion = JSON.parse(lire(racine, 'config.json'));
  assert.equal(fusion.couleurs.principale, '#123456', 'réglage changé sur l\'hébergeur gardé');
  assert.equal(fusion.statut.intervalleSecondes, 90, 'réglage changé dans le dépôt appliqué');
  assert.deepEqual(fusion.nouveauReglage, { actif: true }, 'nouveau réglage ajouté');
  assert.equal(lire(racine, 'images/x.png'), 'image perso');
  assert.equal(lire(racine, '.env'), 'DISCORD_TOKEN=secret\n', '.env jamais touché');
  assert.equal(lire(racine, 'data/donnees.json'), '{"guildes":{}}', 'données jamais touchées');
  assert.ok(!existe(racine, 'tests/a.test.js'));
  assert.ok(!existe(racine, 'data/maj-attente'));
  assert.equal(lire(racine, 'data/maj-sauvegarde/src/a.js'), A1, 'ancienne version gardée de côté');
  const etat = maj.lireEtat(racine);
  assert.equal(etat.commit, sha);
  assert.equal(etat.version, '1.1.0');
  assert.equal(etat.npm, true, 'package.json a changé : npm install au redémarrage');
  assert.ok(etat.retour);

  // Le bot redémarre et tient : la sauvegarde part, l'annonce n'est rendue qu'une fois.
  const annonce = maj.confirmer(racine);
  assert.equal(annonce.type, 'installee');
  assert.equal(annonce.ancienne, '1.0.0');
  assert.equal(annonce.version, '1.1.0');
  assert.equal(annonce.par, ID.proprio);
  assert.ok(!existe(racine, 'data/maj-sauvegarde'));
  assert.equal(maj.confirmer(racine), null);
  assert.equal((await maj.preparer(opts)).aJour, true);
});

test('mise à jour suivante : fichier retiré par le dépôt supprimé, fichier changé des deux côtés remplacé avec copie', async (t) => {
  const { gh, racine, opts } = await contexte(t);
  gh.publier(v2());
  await maj.installer(await maj.preparer(opts));
  maj.confirmer(racine);
  fs.writeFileSync(path.join(racine, 'src/a.js'), 'module.exports = \'changé sur l\\\'hébergeur\';\n');
  fs.writeFileSync(path.join(racine, 'images/perso.png'), 'à moi');

  const v3 = { ...v2(), 'src/a.js': 'module.exports = 3;\n', 'package.json': JSON.stringify({ name: 'bot', version: '1.2.0' }) };
  delete v3['src/b.js'];
  gh.publier(v3, 'v3');
  const plan = await maj.preparer(opts);
  assert.deepEqual(plan.supprimer, ['src/b.js']);
  assert.deepEqual(plan.ecrases, ['src/a.js']);
  assert.equal(plan.dependances, true);
  await maj.installer(plan);
  assert.ok(!existe(racine, 'src/b.js'));
  assert.equal(lire(racine, 'src/a.js'), 'module.exports = 3;\n');
  assert.match(lire(racine, 'data/maj-sauvegarde/src/a.js'), /changé sur/);
  assert.equal(lire(racine, 'images/perso.png'), 'à moi', 'fichier ajouté sur l\'hébergeur : jamais supprimé');
});

test('fichier abîmé ou JavaScript cassé : la mise à jour s\'arrête et rien ne change', async (t) => {
  const { gh, racine, opts } = await contexte(t);
  maj.initialiser(racine);
  const avant = maj.inventaire(racine);
  const fichiers = v2();
  gh.publier(fichiers);
  gh.abimer(fichiers['src/b.js']);
  await assert.rejects(async () => maj.installer(await maj.preparer(opts)), (e) => e instanceof maj.MajErreur && /abîmé/.test(e.message));
  assert.deepEqual(maj.inventaire(racine), avant);

  gh.publier({ ...v2(), 'src/b.js': 'module.exports = (;\n' });
  await assert.rejects(async () => maj.installer(await maj.preparer(opts)), /erreur de syntaxe/);
  assert.deepEqual(maj.inventaire(racine), avant);
  assert.ok(!existe(racine, 'data/maj-attente'));
  assert.ok(!maj.lireEtat(racine).retour);
});

test('jeton absent ou refusé, dépôt inconnu, GitHub injoignable : erreurs claires, jamais le jeton', async (t) => {
  const { gh, opts } = await contexte(t);
  gh.publier(v2());
  await assert.rejects(maj.preparer({ ...opts, jeton: '' }), (e) => e.type === 'jeton' && /GITHUB_TOKEN/.test(e.message));
  await assert.rejects(maj.preparer({ ...opts, jeton: 'jeton-perime-123' }), (e) => e.type === 'jeton' && !e.message.includes('jeton-perime-123'));
  await assert.rejects(maj.preparer({ ...opts, depot: 'destingood/autre' }), (e) => e.type === 'depot' && /destingood\/autre/.test(e.message));
  await assert.rejects(maj.preparer({ ...opts, depot: 'pas un dépôt' }), (e) => e.type === 'depot');
  await assert.rejects(maj.preparer({ ...opts, api: 'http://127.0.0.1:9' }), (e) => e.type === 'reseau');
});

test('la nouvelle version plante avant d\'être prête : l\'ancienne revient', async (t) => {
  const { gh, racine, opts } = await contexte(t);
  const sha = gh.publier(v2());
  await maj.installer(await maj.preparer(opts), { guilde: ID.guilde });
  assert.equal(maj.restaurer(racine), true);
  assert.equal(lire(racine, 'src/a.js'), A1);
  assert.ok(!existe(racine, 'src/b.js'));
  assert.equal(lire(racine, 'config.json'), CONFIG);
  assert.ok(!existe(racine, 'data/maj-sauvegarde'));
  const etat = maj.lireEtat(racine);
  assert.equal(etat.commit, null);
  assert.equal(etat.version, '1.0.0');
  assert.equal(etat.refuse, sha);
  assert.equal(etat.npm, true, 'les anciens paquets sont remis aussi');
  assert.deepEqual(etat.annonce, { type: 'retour', version: '1.1.0', ancienne: '1.0.0', guilde: ID.guilde });
  assert.equal(maj.restaurer(racine), false);
  assert.equal((await maj.preparer(opts)).refuse, true, '/maj prévient que cette version a déjà planté');
});

// ---------------------------------------------------------------------------- superviseur
const ENFANT = `const fs = require('fs');
const n = Number(fs.existsSync('compte') ? fs.readFileSync('compte', 'utf8') : 0) + 1;
fs.writeFileSync('compte', String(n));
fs.appendFileSync('journal', n + ':' + process.env.IVALONA_SUPERVISEUR + ':' + fs.readFileSync('src/a.js', 'utf8').trim() + '\\n');
process.exit(JSON.parse(fs.readFileSync('codes.json', 'utf8'))[n - 1] ?? 0);
`;

/** Lance le superviseur sur un faux bot qui sort avec les codes donnés, un par démarrage. Rend le code final. */
function superviser(racine, codes, paquets = () => true) {
  fs.writeFileSync(path.join(racine, 'codes.json'), JSON.stringify(codes));
  fs.writeFileSync(path.join(racine, 'enfant.js'), ENFANT);
  return new Promise((ok) => {
    lancer({ script: path.join(racine, 'enfant.js'), racine, paquets, quitter: ok, signaux: false });
  });
}

test('superviseur : relance après /maj (code 42), npm install si demandé, sinon s\'arrête comme le bot', async (t) => {
  const journal = t.mock.method(console, 'log', () => {});
  const racine = dossierBot(t);
  maj.initialiser(racine);
  maj.noter(racine, { npm: true });
  let installations = 0;
  assert.equal(await superviser(racine, [42, 0], () => { installations++; return true; }), 0);
  assert.equal(lire(racine, 'journal'), '1:1:module.exports = 1;\n2:1:module.exports = 1;\n', 'relancé une fois, toujours supervisé');
  assert.equal(installations, 1);
  assert.equal(maj.lireEtat(racine).npm, false);
  assert.ok(journal.mock.calls.some((c) => /Redémarrage/.test(c.arguments[0])));

  const autre = dossierBot(t);
  assert.equal(await superviser(autre, [3]), 3, 'un plantage sans mise à jour en cours arrête tout, avec le même code');
  assert.equal(lire(autre, 'journal').trim().split('\n').length, 1);
});

test('superviseur : la nouvelle version plante, l\'ancienne est remise et relancée ; pas de relance sans fin', async (t) => {
  t.mock.method(console, 'log', () => {});
  t.mock.method(console, 'error', () => {});
  const { gh, racine, opts } = await contexte(t);
  gh.publier(v2());
  await maj.installer(await maj.preparer(opts)); // installée, pas encore confirmée
  assert.equal(await superviser(racine, [1, 0]), 0);
  assert.equal(lire(racine, 'journal'), '1:1:module.exports = 2;\n2:1:module.exports = 1;\n');
  assert.equal(maj.lireEtat(racine).annonce.type, 'retour');

  const boucle = dossierBot(t);
  assert.equal(await superviser(boucle, [42, 42, 42, 42, 42, 42, 42]), 1);
  assert.equal(lire(boucle, 'journal').trim().split('\n').length, 6, 'arrêt après 5 relances en 10 minutes');
});

// ---------------------------------------------------------------------------- sur Discord
test('/maj : l\'admin voit les nouveautés, installe, le bot redémarre et le confirme dans les logs', async (t) => {
  const { gh, racine, opts } = await contexte(t);
  const h = new Harnais();
  t.after(() => h.fermer());
  h.ctx.maj = opts;
  let redemarrages = 0;
  h.ctx.redemarrer = () => { redemarrages++; };
  await configurer(h, { salons: { logs: ID.general } });

  await h.commande('maj', { par: ID.joueur });
  assert.match(texte(h.derniereReponse()), /administrateurs/);

  const sha = gh.publier(v2(), 'v2');
  await h.commande('maj', { par: ID.proprio });
  const carte = h.derniereReponse();
  assert.match(texte(carte), /Mise à jour disponible[\s\S]*1\.0\.0\*\* → \*\*1\.1\.0[\s\S]*Mises à jour par \/maj/);
  assert.match(texte(carte), /4 modifié\(s\), 1 ajouté\(s\), 0 supprimé\(s\)[\s\S]*📦/);
  assert.deepEqual(carte.data.components[0].components.map((b) => b.custom_id), [`maj:installer:${sha}`, 'maj:annuler']);
  assert.equal(lire(racine, 'src/a.js'), A1, 'rien n\'est installé sans confirmation');

  const message = { ...h.messageBrut(ID.general, carte.data), flags: 64 };
  await h.bouton(`maj:installer:${sha}`, message, { par: ID.staff });
  assert.match(texte(h.derniereReponse()), /administrateurs/);
  assert.equal(lire(racine, 'src/a.js'), A1);

  await h.bouton(`maj:installer:${sha}`, message, { par: ID.proprio });
  assert.equal(lire(racine, 'src/a.js'), 'module.exports = 2;\n');
  assert.match(texte(h.derniereReponse()), /installée\. Le bot redémarre/);
  assert.equal(redemarrages, 1);
  assert.match(texte(h.dernierMessage(ID.general)), /Mise à jour .*installée par <@/);

  await moduleMaj.annoncer(h.ctx, maj.confirmer(racine)); // au redémarrage
  assert.match(texte(h.dernierMessage(ID.general)), /Bot mis à jour : version \*\*1\.0\.0\*\* → \*\*1\.1\.0\*\*/);

  await h.commande('maj', { par: ID.proprio });
  assert.match(texte(h.derniereReponse()), /Le bot est à jour : version \*\*1\.1\.0\*\*/);

  const v3 = { ...v2(), 'package.json': JSON.stringify({ name: 'bot', version: '1.2.0' }) };
  const sha3 = gh.publier(v3);
  await h.commande('maj', { par: ID.proprio });
  await h.bouton('maj:annuler', { ...h.messageBrut(ID.general, h.derniereReponse().data), flags: 64 }, { par: ID.proprio });
  assert.match(texte(h.derniereReponse()), /annulée/);
  assert.notEqual(maj.lireEtat(racine).commit, sha3);
});

test('alerte : une nouvelle version est signalée une fois dans les logs, un jeton refusé aussi', async (t) => {
  const { gh, opts } = await contexte(t);
  const h = new Harnais();
  t.after(() => h.fermer());
  h.ctx.maj = opts;
  await configurer(h, { salons: { logs: ID.general } });
  const messages = () => (h.messages.get(ID.general) || []).length;

  assert.equal(await moduleMaj.verifierEtSignaler(h.ctx), null, 'rien de publié');
  gh.publier(v2());
  const avant = messages();
  assert.ok(await moduleMaj.verifierEtSignaler(h.ctx));
  assert.match(texte(h.dernierMessage(ID.general)), /\/maj[\s\S]*Mise à jour disponible[\s\S]*1\.1\.0/);
  assert.equal(await moduleMaj.verifierEtSignaler(h.ctx), null, 'pas deux fois la même version');
  assert.equal(messages(), avant + 1);

  h.ctx.maj = { ...opts, jeton: 'jeton-perime' };
  await moduleMaj.verifierEtSignaler(h.ctx);
  await moduleMaj.verifierEtSignaler(h.ctx);
  assert.equal(messages(), avant + 2, 'un jeton refusé est signalé une seule fois');
  assert.match(texte(h.dernierMessage(ID.general)), /GITHUB_TOKEN/);
  assert.doesNotMatch(texte(h.dernierMessage(ID.general)), /jeton-perime/);

  h.ctx.maj = { ...opts, jeton: '' };
  assert.equal(await moduleMaj.verifierEtSignaler(h.ctx), null, 'sans jeton, aucune vérification');
});
