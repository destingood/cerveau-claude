// Mises à jour du bot depuis son dépôt GitHub privé (config.json → maj), avec le jeton GITHUB_TOKEN du .env.
// Seuls les fichiers que le dépôt a changés sont téléchargés, et chacun est vérifié par son empreinte git.
// Jamais touchés : .env, data/ (tout ce que le bot retient), node_modules/. config.json est fusionné : un réglage
// changé sur l'hébergeur garde sa valeur, les nouveaux réglages du dépôt s'ajoutent. Un fichier changé sur
// l'hébergeur que le dépôt ne change pas (une image remplacée, par exemple) reste tel quel.
// Avant d'écrire, l'ancienne version est copiée dans data/maj-sauvegarde : si la nouvelle plante avant d'être
// prête, le superviseur (src/superviseur.js) remet l'ancienne en place tout seul.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const RACINE = path.join(__dirname, '..', '..');
const ETAT = path.join('data', 'maj.json');
const ATTENTE = path.join('data', 'maj-attente');
const SAUVEGARDE = path.join('data', 'maj-sauvegarde');
const PROTEGES = /^(\.env(\..*)?|data|node_modules|\.git)(\/|$)/;
const IGNORES = /^(tests|\.github)(\/|$)/; // dans le dépôt, inutiles sur l'hébergeur
const DEPENDANCES = ['package.json', 'package-lock.json'];
const LANCEUR = ['index.js', 'src/superviseur.js'];
const CODE_REDEMARRER = 42; // code de sortie du bot : « relance-moi », compris par le superviseur

/** Erreur à montrer telle quelle à l'admin. `type` : jeton, depot, acces, reseau, fichier ou config. */
class MajErreur extends Error {
  constructor(message, type = 'fichier') {
    super(message);
    this.type = type;
  }
}

/** Empreinte git d'un fichier (celle que GitHub donne dans l'arbre du dépôt). */
const shaBlob = (contenu) => crypto.createHash('sha1').update(`blob ${contenu.length}\0`).update(contenu).digest('hex');

/**
 * Un chemin du dépôt qu'on peut écrire sur l'hébergeur : relatif, sans « .. », hors des dossiers cachés (cache
 * npm de l'hébergeur, par exemple), ni protégé ni ignoré.
 */
function cheminAccepte(chemin) {
  if (typeof chemin !== 'string' || !chemin || chemin.startsWith('/') || chemin.includes('\\') || chemin.includes(':')) return false;
  const morceaux = chemin.split('/');
  if (morceaux.some((morceau) => morceau === '' || morceau === '.' || morceau === '..')) return false;
  if (morceaux.slice(0, -1).some((dossier) => dossier.startsWith('.'))) return false;
  return !PROTEGES.test(chemin) && !IGNORES.test(chemin);
}

function lireFichier(racine, chemin) {
  try {
    return fs.readFileSync(path.join(racine, chemin));
  } catch {
    return null;
  }
}

function ecrireAtomique(fichier, contenu) {
  fs.mkdirSync(path.dirname(fichier), { recursive: true });
  const tmp = `${fichier}.tmp-${process.pid}`;
  fs.writeFileSync(tmp, contenu);
  fs.renameSync(tmp, fichier);
}

function lireEtat(racine = RACINE) {
  try {
    return JSON.parse(fs.readFileSync(path.join(racine, ETAT), 'utf8'));
  } catch {
    return null;
  }
}

const ecrireEtat = (racine, etat) => ecrireAtomique(path.join(racine, ETAT), `${JSON.stringify(etat, null, 2)}\n`);
const noter = (racine, champs) => ecrireEtat(racine, { ...lireEtat(racine), ...champs });

const lireVersion = (contenu) => {
  try {
    return JSON.parse(contenu).version || null;
  } catch {
    return null;
  }
};

/** Fichiers du bot sur l'hébergeur (hors .env, data, node_modules, tests) : { chemin: empreinte }. */
function inventaire(racine) {
  const fichiers = {};
  const parcourir = (dossier) => {
    for (const entree of fs.readdirSync(path.join(racine, dossier), { withFileTypes: true })) {
      const chemin = dossier ? `${dossier}/${entree.name}` : entree.name;
      if (!cheminAccepte(chemin) || /\.tmp-\d+$/.test(chemin)) continue;
      if (entree.isDirectory()) {
        if (!entree.name.startsWith('.')) parcourir(chemin);
      } else if (entree.isFile()) fichiers[chemin] = shaBlob(fs.readFileSync(path.join(racine, chemin)));
    }
  };
  parcourir('');
  return fichiers;
}

/** État de départ d'une version installée à la main (zip) : ses fichiers servent de référence. */
function initialiser(racine = RACINE) {
  const existant = lireEtat(racine);
  if (existant) return existant;
  const config = lireFichier(racine, 'config.json');
  const etat = {
    commit: null,
    version: lireVersion(lireFichier(racine, 'package.json')),
    fichiers: inventaire(racine),
    configBase: config ? JSON.parse(config) : null,
  };
  ecrireEtat(racine, etat);
  return etat;
}

const egal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const objet = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

/**
 * Fusion à trois de config.json. base = version du dépôt déjà installée, local = celle de l'hébergeur,
 * distant = la nouvelle. Un réglage changé d'un seul côté prend ce côté ; changé des deux côtés, l'hébergeur gagne
 * et le chemin du réglage va dans `conflits`.
 */
function fusionner(base, local, distant, chemin = '', conflits = []) {
  if (egal(local, base)) return { valeur: distant, conflits };
  if (egal(distant, base) || egal(distant, local)) return { valeur: local, conflits };
  if (objet(local) && objet(distant)) {
    const b = objet(base) ? base : {};
    const valeur = {};
    for (const cle of new Set([...Object.keys(distant), ...Object.keys(local)])) {
      const resultat = fusionner(b[cle], local[cle], distant[cle], chemin ? `${chemin}.${cle}` : cle, conflits).valeur;
      if (resultat !== undefined) valeur[cle] = resultat;
    }
    return { valeur, conflits };
  }
  conflits.push(chemin || 'config.json');
  return { valeur: local, conflits };
}

const comparerVersions = (a, b) => {
  const x = String(a).split('.').map(Number);
  const y = String(b).split('.').map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
  return 0;
};

/** Sections « ## x.y.z » de NOUVEAUTES.md plus récentes que la version `depuis` (toutes si elle est inconnue). */
function nouveautes(texte, depuis) {
  const sections = [];
  for (const m of String(texte || '').matchAll(/^## +(\d+\.\d+\.\d+)[^\n]*\n([\s\S]*?)(?=^## |(?![\s\S]))/gm)) {
    if (!depuis || comparerVersions(m[1], depuis) > 0) sections.push({ version: m[1], texte: m[2].trim() });
  }
  return sections;
}

/** Appels à l'API GitHub du dépôt, avec des erreurs en clair. Le jeton n'apparaît dans aucun message. */
function clientGithub({ depot, jeton, api = 'https://api.github.com', fetch = globalThis.fetch }) {
  if (!jeton) throw new MajErreur('Pas de jeton GitHub : ajoute la ligne GITHUB_TOKEN=… dans le fichier .env du bot, puis redémarre-le.', 'jeton');
  if (!/^[\w.-]+\/[\w.-]+$/.test(depot || '')) throw new MajErreur(`maj.depot de config.json doit être « propriétaire/dépôt » (là : « ${depot} »).`, 'depot');
  return async (route, { brut = false } = {}) => {
    let reponse;
    try {
      reponse = await fetch(`${api}/repos/${depot}${route}`, {
        headers: {
          Authorization: `Bearer ${jeton}`,
          Accept: brut ? 'application/vnd.github.raw' : 'application/vnd.github+json',
          'X-GitHub-Api-Version': '2022-11-28',
          'User-Agent': 'bot-ivalona',
        },
        signal: AbortSignal.timeout(30_000),
      });
    } catch (e) {
      throw new MajErreur(`GitHub injoignable depuis l'hébergeur (${e.cause?.code || e.name}). Réessaie plus tard.`, 'reseau');
    }
    if (reponse.status === 401) throw new MajErreur('GitHub refuse le jeton GITHUB_TOKEN : il est faux ou a expiré. Crée-en un nouveau et remplace-le dans .env.', 'jeton');
    if (reponse.status === 404) throw new MajErreur(`Dépôt « ${depot} » introuvable avec ce jeton : vérifie maj.depot dans config.json et que le jeton a accès à ce dépôt.`, 'depot');
    if (reponse.status === 403 || reponse.status === 429) {
      throw new MajErreur('GitHub refuse la demande : le jeton n\'a pas le droit « Contents : Read-only » sur ce dépôt, ou trop de demandes (réessaie dans une heure).', 'acces');
    }
    if (!reponse.ok) throw new MajErreur(`GitHub a répondu ${reponse.status}. Réessaie plus tard.`, 'reseau');
    return brut ? Buffer.from(await reponse.arrayBuffer()) : reponse.json();
  };
}

/**
 * Compare l'hébergeur à la dernière version du dépôt, sans rien écrire (à part l'état de départ).
 * Le plan dit quoi écrire, quoi supprimer, ce qui reste tel quel, et ce que la version apporte.
 */
async function preparer(options) {
  const { racine = RACINE, branche = 'main' } = options;
  const gh = clientGithub(options);
  const etat = initialiser(racine);
  const dernier = await gh(`/commits/${encodeURIComponent(branche)}`);
  const commit = { sha: dernier.sha, message: String(dernier.commit?.message || '').split('\n')[0] };
  const plan = {
    options, racine, etat, commit, aJour: commit.sha === etat.commit, refuse: etat.refuse === commit.sha,
    versionLocale: etat.version, versionDistante: etat.version, nouveautes: [],
    ecrire: [], supprimer: [], gardes: [], ecrases: [], conflitsConfig: [], dependances: false, lanceur: false,
  };
  if (plan.aJour) return plan;

  const arbre = await gh(`/git/trees/${commit.sha}?recursive=1`);
  if (arbre.truncated) throw new MajErreur('Le dépôt est trop gros pour être lu en une fois.', 'depot');
  const distant = {};
  for (const e of arbre.tree || []) if (e.type === 'blob' && e.mode !== '120000' && cheminAccepte(e.path)) distant[e.path] = e.sha;
  plan.distant = distant;

  const telecharges = new Map();
  plan.blob = async (sha) => {
    if (!telecharges.has(sha)) {
      const contenu = await gh(`/git/blobs/${sha}`, { brut: true });
      if (shaBlob(contenu) !== sha) throw new MajErreur('Un fichier téléchargé est abîmé (empreinte différente) : mise à jour annulée, rien n\'a changé.');
      telecharges.set(sha, contenu);
    }
    return telecharges.get(sha);
  };

  for (const [chemin, sha] of Object.entries(distant)) {
    const contenu = lireFichier(racine, chemin);
    const local = contenu && shaBlob(contenu);
    const ancien = etat.fichiers?.[chemin];
    if (local === sha) continue;
    if (local && ancien === sha) { // le dépôt n'y a pas touché : la version de l'hébergeur reste
      plan.gardes.push(chemin);
      continue;
    }
    const fusion = chemin === 'config.json' && Boolean(local) && local !== ancien;
    if (local && local !== ancien && !fusion) plan.ecrases.push(chemin);
    plan.ecrire.push({ chemin, sha, nouveau: !local, fusion });
  }
  if (etat.commit) { // fichiers que le dépôt a retirés, s'ils n'ont pas été changés sur l'hébergeur
    for (const [chemin, ancien] of Object.entries(etat.fichiers || {})) {
      if (chemin in distant || !cheminAccepte(chemin)) continue;
      const contenu = lireFichier(racine, chemin);
      if (contenu && shaBlob(contenu) === ancien) plan.supprimer.push(chemin);
    }
  }

  const touches = [...plan.ecrire.map((f) => f.chemin), ...plan.supprimer];
  plan.dependances = touches.some((c) => DEPENDANCES.includes(c));
  plan.lanceur = touches.some((c) => LANCEUR.includes(c));
  if (distant['package.json']) plan.versionDistante = lireVersion(await plan.blob(distant['package.json'])) || etat.version;
  if (distant['NOUVEAUTES.md']) plan.nouveautes = nouveautes((await plan.blob(distant['NOUVEAUTES.md'])).toString('utf8'), etat.version);
  const fusion = plan.ecrire.find((f) => f.fusion);
  if (fusion) plan.conflitsConfig = (await configFusionnee(plan, fusion)).conflits;
  return plan;
}

async function configFusionnee(plan, fichier) {
  let local;
  try {
    local = JSON.parse(lireFichier(plan.racine, 'config.json'));
  } catch {
    throw new MajErreur('config.json de l\'hébergeur n\'est pas du JSON valide : corrige-le d\'abord.', 'config');
  }
  const distant = JSON.parse(await plan.blob(fichier.sha));
  return fusionner(plan.etat.configBase ?? {}, local, distant);
}

/** Vérifie un fichier téléchargé avant de l'utiliser : JavaScript lisible, JSON valide. */
function verifierFichier(chemin, fichier, contenu) {
  if (chemin.endsWith('.json')) {
    try {
      JSON.parse(contenu);
    } catch {
      throw new MajErreur(`${chemin} n'est pas du JSON valide : mise à jour annulée, rien n'a changé.`);
    }
  }
  if (chemin.endsWith('.js')) {
    const r = spawnSync(process.execPath, ['--check', fichier], { encoding: 'utf8' });
    if (r.status !== 0) throw new MajErreur(`${chemin} contient une erreur de syntaxe : mise à jour annulée, rien n'a changé.`);
  }
}

/**
 * Installe le plan : télécharge et vérifie tout à l'écart (data/maj-attente), copie l'ancienne version dans
 * data/maj-sauvegarde, puis met les fichiers en place. Une erreur avant la mise en place ne change rien.
 * `infos` : { par, guilde } pour l'annonce après le redémarrage.
 */
async function installer(plan, infos = {}) {
  const { racine, etat } = plan;
  const configDistante = plan.distant?.['config.json'] ? JSON.parse(await plan.blob(plan.distant['config.json'])) : etat.configBase;
  const nouvelEtat = {
    ...etat, commit: plan.commit.sha, version: plan.versionDistante, fichiers: plan.distant ?? etat.fichiers, configBase: configDistante,
  };
  if (plan.aJour || plan.ecrire.length + plan.supprimer.length === 0) {
    ecrireEtat(racine, nouvelEtat);
    return { redemarrer: false, lanceur: false };
  }

  const attente = path.join(racine, ATTENTE);
  fs.rmSync(attente, { recursive: true, force: true });
  try {
    for (const f of plan.ecrire) {
      let contenu = await plan.blob(f.sha);
      if (f.fusion) {
        const { valeur } = await configFusionnee(plan, f);
        const erreurs = (plan.options.verifier ?? require('../config').verifierConfig)(valeur);
        if (erreurs.length) throw new MajErreur(`config.json fusionné n'est pas valide : ${erreurs.join(' ; ')}`, 'config');
        contenu = Buffer.from(`${JSON.stringify(valeur, null, 2)}\n`);
      }
      const fichier = path.join(attente, f.chemin);
      fs.mkdirSync(path.dirname(fichier), { recursive: true });
      fs.writeFileSync(fichier, contenu);
      verifierFichier(f.chemin, fichier, contenu);
    }
  } catch (e) {
    fs.rmSync(attente, { recursive: true, force: true });
    throw e;
  }

  const sauvegarde = path.join(racine, SAUVEGARDE);
  fs.rmSync(sauvegarde, { recursive: true, force: true });
  const retour = {
    depuis: Date.now(), commit: plan.commit.sha, version: plan.versionDistante, dependances: plan.dependances, fichiers: [],
    ancien: { commit: etat.commit, version: etat.version, fichiers: etat.fichiers, configBase: etat.configBase },
  };
  for (const chemin of [...plan.ecrire.map((f) => f.chemin), ...plan.supprimer]) {
    const contenu = lireFichier(racine, chemin);
    retour.fichiers.push({ chemin, existait: contenu !== null });
    if (contenu !== null) ecrireAtomique(path.join(sauvegarde, chemin), contenu);
  }
  ecrireEtat(racine, { ...etat, retour }); // si l'écriture s'arrête au milieu, le superviseur sait quoi remettre

  for (const f of plan.ecrire) {
    const cible = path.join(racine, f.chemin);
    fs.mkdirSync(path.dirname(cible), { recursive: true });
    fs.renameSync(path.join(attente, f.chemin), cible);
  }
  for (const chemin of plan.supprimer) fs.rmSync(path.join(racine, chemin), { force: true });
  fs.rmSync(attente, { recursive: true, force: true });

  ecrireEtat(racine, {
    ...nouvelEtat, retour, npm: Boolean(etat.npm || plan.dependances),
    annonce: {
      type: 'installee', version: plan.versionDistante, ancienne: etat.version, par: infos.par ?? null, guilde: infos.guilde ?? null,
      conflits: plan.conflitsConfig, ecrases: plan.ecrases,
    },
  });
  return { redemarrer: true, lanceur: plan.lanceur };
}

/** Le bot a démarré : la nouvelle version tient, sa sauvegarde part. Rend l'annonce à faire (ou null). */
function confirmer(racine = RACINE) {
  const etat = lireEtat(racine);
  if (!etat || (!etat.retour && !etat.annonce)) return null;
  if (etat.retour) fs.rmSync(path.join(racine, SAUVEGARDE), { recursive: true, force: true });
  ecrireEtat(racine, { ...etat, retour: null, annonce: null });
  return etat.annonce || null;
}

/** La nouvelle version a planté avant d'être prête : l'ancienne revient. Rend true si quelque chose a été remis. */
function restaurer(racine = RACINE) {
  const etat = lireEtat(racine);
  const retour = etat?.retour;
  if (!retour) return false;
  const sauvegarde = path.join(racine, SAUVEGARDE);
  for (const { chemin, existait } of retour.fichiers) {
    if (!cheminAccepte(chemin)) continue;
    const cible = path.join(racine, chemin);
    if (existait) ecrireAtomique(cible, fs.readFileSync(path.join(sauvegarde, chemin)));
    else fs.rmSync(cible, { force: true });
  }
  fs.rmSync(sauvegarde, { recursive: true, force: true });
  ecrireEtat(racine, {
    ...etat, ...retour.ancien, retour: null, refuse: retour.commit, npm: Boolean(etat.npm || retour.dependances),
    annonce: { type: 'retour', version: retour.version, ancienne: retour.ancien.version, guilde: etat.annonce?.guilde ?? null },
  });
  return true;
}

module.exports = {
  MajErreur, CODE_REDEMARRER, RACINE, shaBlob, cheminAccepte, inventaire, initialiser, lireEtat, ecrireEtat, noter,
  fusionner, nouveautes, comparerVersions, preparer, installer, confirmer, restaurer,
};
