// Superviseur : lance le bot (src/bot.js) dans un second processus et le relance quand une mise à jour le
// demande (code de sortie 42). Le panneau de l'hébergeur ne voit donc jamais le serveur s'arrêter.
// Si une nouvelle version plante avant d'être prête, l'ancienne est remise en place et relancée.
const { fork, spawnSync } = require('node:child_process');
const path = require('node:path');
const maj = require('./outils/maj');

const RACINE = path.join(__dirname, '..');
const MAX_RELANCES = 5; // en 10 minutes : au-delà, quelque chose ne va pas, on s'arrête

function installerPaquets(racine) {
  console.log('📦 Nouvelles dépendances : npm install…');
  const windows = process.platform === 'win32';
  const r = spawnSync(windows ? 'npm.cmd' : 'npm', ['install', '--omit=dev', '--no-audit', '--no-fund'], { cwd: racine, stdio: 'inherit', shell: windows });
  return r.status === 0;
}

/**
 * Lance et surveille le bot. Options pour les tests : `script` (le processus à lancer), `racine`, `paquets`
 * (installe les dépendances, rend true si tout va bien), `quitter` (fin du superviseur), `signaux`.
 */
function lancer({
  script = path.join(__dirname, 'bot.js'), racine = RACINE, paquets = installerPaquets,
  quitter = (code) => process.exit(code), signaux = true,
} = {}) {
  let enfant = null;
  let arret = false;
  const relances = [];

  const preparerPaquets = () => {
    if (!maj.lireEtat(racine)?.npm) return;
    if (paquets(racine)) maj.noter(racine, { npm: false });
    else console.error('❌ npm install a échoué : le bot démarre avec les paquets déjà installés.');
  };

  const demarrer = () => {
    preparerPaquets();
    enfant = fork(script, [], { cwd: racine, env: { ...process.env, IVALONA_SUPERVISEUR: '1' }, stdio: 'inherit' });
    enfant.on('exit', (code) => {
      enfant = null;
      if (arret) return quitter(code ?? 0);
      if (code === maj.CODE_REDEMARRER) {
        const maintenant = Date.now();
        relances.push(maintenant);
        while (maintenant - relances[0] > 10 * 60_000) relances.shift();
        if (relances.length > MAX_RELANCES) {
          console.error(`❌ Plus de ${MAX_RELANCES} redémarrages en 10 minutes : arrêt du bot.`);
          return quitter(1);
        }
        console.log('🔄 Redémarrage du bot…');
        return demarrer();
      }
      if (maj.restaurer(racine)) {
        console.error('⚠️ La nouvelle version a planté au démarrage : retour à la version précédente.');
        return demarrer();
      }
      return quitter(code ?? 1);
    });
  };

  if (signaux) {
    for (const signal of ['SIGINT', 'SIGTERM']) {
      process.on(signal, () => {
        arret = true;
        if (enfant) enfant.kill(signal);
        else quitter(0);
      });
    }
  }
  demarrer();
}

module.exports = { lancer, installerPaquets };
