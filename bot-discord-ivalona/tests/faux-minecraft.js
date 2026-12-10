// Faux serveur Minecraft pour les tests : répond au « Server List Ping » (statut puis pong).
const net = require('node:net');
const mc = require('../src/outils/minecraft');

/** Faux serveur Minecraft qui répond au « Server List Ping ». */
function fauxServeurMinecraft(reponse) {
  const serveur = net.createServer((socket) => {
    let tampon = Buffer.alloc(0);
    socket.on('data', (morceau) => {
      tampon = Buffer.concat([tampon, morceau]);
      for (;;) {
        const longueur = mc.lireVarint(tampon);
        if (!longueur || tampon.length < longueur.taille + longueur.valeur) return;
        const corps = tampon.subarray(longueur.taille, longueur.taille + longueur.valeur);
        tampon = tampon.subarray(longueur.taille + longueur.valeur);
        const id = mc.lireVarint(corps).valeur;
        if (id === 0x00 && corps.length === 1) { // demande de statut
          const json = Buffer.from(JSON.stringify(reponse));
          const contenu = Buffer.concat([mc.varint(0), mc.varint(json.length), json]);
          socket.write(Buffer.concat([mc.varint(contenu.length), contenu]));
        } else if (id === 0x01) { // ping → pong identique
          socket.write(Buffer.concat([mc.varint(corps.length), corps]));
        }
      }
    });
  });
  return new Promise((ok) => serveur.listen(0, '127.0.0.1', () => ok(serveur)));
}

module.exports = { fauxServeurMinecraft };
