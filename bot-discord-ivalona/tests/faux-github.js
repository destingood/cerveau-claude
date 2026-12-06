// Faux GitHub pour les tests des mises à jour : les quatre routes de l'API dont le bot se sert, sur un port local.
const crypto = require('node:crypto');
const http = require('node:http');
const { shaBlob } = require('../src/outils/maj');

function fauxGithub({ depot, jeton }) {
  const blobs = new Map();
  const arbres = new Map();
  const abimes = new Set();
  const requetes = [];
  let tete = null;
  let numero = 0;

  const serveur = http.createServer((req, res) => {
    requetes.push(req.url);
    const envoyer = (code, corps) => {
      const brut = Buffer.isBuffer(corps);
      res.writeHead(code, { 'Content-Type': brut ? 'application/octet-stream' : 'application/json' });
      res.end(brut ? corps : JSON.stringify(corps));
    };
    if (req.headers.authorization !== `Bearer ${jeton}`) return envoyer(401, { message: 'Bad credentials' });
    const prefixe = `/repos/${depot}`;
    if (!req.url.startsWith(`${prefixe}/`)) return envoyer(404, { message: 'Not Found' });
    const route = req.url.slice(prefixe.length);
    let m;
    if ((m = route.match(/^\/commits\/([\w.-]+)$/))) {
      return tete ? envoyer(200, { sha: tete.sha, commit: { message: tete.message } }) : envoyer(404, { message: 'Not Found' });
    }
    if ((m = route.match(/^\/git\/trees\/(\w+)\?recursive=1$/))) {
      return arbres.has(m[1]) ? envoyer(200, { sha: m[1], truncated: false, tree: arbres.get(m[1]) }) : envoyer(404, {});
    }
    if ((m = route.match(/^\/git\/blobs\/(\w+)$/))) {
      if (!blobs.has(m[1]) || req.headers.accept !== 'application/vnd.github.raw') return envoyer(404, {});
      return envoyer(200, abimes.has(m[1]) ? Buffer.concat([blobs.get(m[1]), Buffer.from('!')]) : blobs.get(m[1]));
    }
    return envoyer(404, { message: 'Not Found' });
  });

  return {
    requetes,
    /** Publie une version : { chemin: contenu }. Rend l'identifiant du commit. */
    publier(fichiers, message = 'nouvelle version') {
      const tree = [];
      const dossiers = new Set();
      for (const [chemin, contenu] of Object.entries(fichiers)) {
        const octets = Buffer.isBuffer(contenu) ? contenu : Buffer.from(contenu);
        const sha = shaBlob(octets);
        blobs.set(sha, octets);
        tree.push({ path: chemin, mode: '100644', type: 'blob', sha, size: octets.length });
        const morceaux = chemin.split('/');
        for (let i = 1; i < morceaux.length; i++) dossiers.add(morceaux.slice(0, i).join('/'));
      }
      for (const d of dossiers) tree.push({ path: d, mode: '040000', type: 'tree', sha: crypto.createHash('sha1').update(d).digest('hex') });
      const sha = crypto.createHash('sha1').update(`commit ${++numero}`).digest('hex');
      arbres.set(sha, tree);
      tete = { sha, message };
      return sha;
    },
    /** Le fichier de ce contenu arrivera abîmé (un octet de plus). */
    abimer(contenu) {
      abimes.add(shaBlob(Buffer.from(contenu)));
    },
    demarrer: () => new Promise((ok) => {
      serveur.listen(0, '127.0.0.1', () => ok(`http://127.0.0.1:${serveur.address().port}`));
    }),
    fermer: () => new Promise((ok) => {
      serveur.closeAllConnections?.();
      serveur.close(() => ok());
    }),
  };
}

module.exports = { fauxGithub };
