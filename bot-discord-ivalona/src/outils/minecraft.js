// Statut du serveur Minecraft Java : ping direct (protocole « Server List Ping », avec l'enregistrement
// SRV que play.ivalona.fr utilise pour pointer vers son vrai port), puis l'API publique mcsrvstat.us en
// secours si l'hébergeur du bot bloque les connexions sortantes.
const net = require('node:net');
const dns = require('node:dns').promises;

const UA = 'bot-discord-ivalona/1.0';
const CACHE_MS = 20_000;
let cache = { cle: null, quand: 0, resultat: null };

// ---------------------------------------------------------------------------------------- protocole
function varint(valeur) {
  const octets = [];
  let v = valeur >>> 0;
  do {
    let octet = v & 0x7f;
    v >>>= 7;
    if (v !== 0) octet |= 0x80;
    octets.push(octet);
  } while (v !== 0);
  return Buffer.from(octets);
}

/** Lit un VarInt à `position` ; null si le tampon n'est pas encore complet. */
function lireVarint(tampon, position = 0) {
  let valeur = 0;
  for (let i = 0; i < 5; i++) {
    if (position + i >= tampon.length) return null;
    const octet = tampon[position + i];
    valeur |= (octet & 0x7f) << (7 * i);
    if (!(octet & 0x80)) return { valeur, taille: i + 1 };
  }
  throw new Error('VarInt trop long');
}

const paquet = (id, ...corps) => {
  const contenu = Buffer.concat([varint(id), ...corps]);
  return Buffer.concat([varint(contenu.length), contenu]);
};
const chaine = (texte) => {
  const octets = Buffer.from(texte, 'utf8');
  return Buffer.concat([varint(octets.length), octets]);
};

/** Ping direct : { reponse (JSON du serveur), latence (ms) }. */
function pingDirect(hote, port, { nomHandshake = hote, delai = 5000 } = {}) {
  return new Promise((resoudre, rejeter) => {
    const socket = net.createConnection({ host: hote, port });
    let tampon = Buffer.alloc(0);
    let reponse = null;
    let envoiPing = 0;
    const fin = (erreur, valeur) => {
      socket.destroy();
      clearTimeout(minuteur);
      if (erreur) rejeter(erreur);
      else resoudre(valeur);
    };
    const minuteur = setTimeout(() => fin(new Error('délai dépassé')), delai);

    socket.on('connect', () => {
      const portOctets = Buffer.alloc(2);
      portOctets.writeUInt16BE(port);
      socket.write(paquet(0x00, varint(-1), chaine(nomHandshake), portOctets, varint(1)));
      socket.write(paquet(0x00));
    });
    socket.on('data', (morceau) => {
      tampon = Buffer.concat([tampon, morceau]);
      try {
        for (;;) {
          const longueur = lireVarint(tampon);
          if (!longueur || tampon.length < longueur.taille + longueur.valeur) return;
          const corps = tampon.subarray(longueur.taille, longueur.taille + longueur.valeur);
          tampon = tampon.subarray(longueur.taille + longueur.valeur);
          const id = lireVarint(corps);
          if (id.valeur === 0x00 && !reponse) {
            const taille = lireVarint(corps, id.taille);
            const debut = id.taille + taille.taille;
            reponse = JSON.parse(corps.subarray(debut, debut + taille.valeur).toString('utf8'));
            const charge = Buffer.alloc(8);
            charge.writeBigInt64BE(BigInt(Date.now()));
            envoiPing = Date.now();
            socket.write(paquet(0x01, charge));
          } else if (id.valeur === 0x01 && reponse) {
            fin(null, { reponse, latence: Date.now() - envoiPing });
          }
        }
      } catch (erreur) {
        fin(erreur);
      }
    });
    socket.on('error', (erreur) => fin(erreur));
    socket.on('close', () => {
      if (reponse) fin(null, { reponse, latence: null });
      else fin(new Error('connexion fermée sans réponse'));
    });
  });
}

/** Hôte et port réels : enregistrement SRV _minecraft._tcp s'il existe, sinon le port 25565. */
async function resoudre(hote, port) {
  if (port) return { hote, port };
  if (net.isIP(hote)) return { hote, port: 25565 };
  try {
    const enregistrements = await dns.resolveSrv(`_minecraft._tcp.${hote}`);
    enregistrements.sort((a, b) => a.priority - b.priority || b.weight - a.weight);
    if (enregistrements[0]) return { hote: enregistrements[0].name, port: enregistrements[0].port };
  } catch {
    // Pas d'enregistrement SRV : le port par défaut.
  }
  return { hote, port: 25565 };
}

// ------------------------------------------------------------------------------------ mise en forme
/** Texte d'un MOTD (chaîne ou composant JSON avec « extra »), sans les codes couleur §. */
function texteMotd(description) {
  const aplatir = (c) => {
    if (c == null) return '';
    if (typeof c === 'string') return c;
    if (Array.isArray(c)) return c.map(aplatir).join('');
    return `${c.text ?? c.translate ?? ''}${(c.extra || []).map(aplatir).join('')}`;
  };
  return aplatir(description)
    .replace(/§[0-9a-fk-orx]/gi, '')
    .split('\n')
    .map((ligne) => ligne.trim())
    .filter(Boolean)
    .join('\n');
}

/** « 1.7.2-26.3 » (plage de versions acceptées par le proxy) → « 1.7.2 à 26.3 ». */
function versionLisible(nom) {
  const texte = String(nom || '').replace(/§[0-9a-fk-orx]/gi, '').trim();
  const plage = texte.match(/^(\d[\w.]*)\s*-\s*(\d[\w.]*)$/);
  return plage ? `${plage[1]} à ${plage[2]}` : texte || 'inconnue';
}

function depuisPing({ reponse, latence }) {
  return {
    enLigne: true,
    joueurs: {
      enLigne: reponse.players?.online ?? 0,
      max: reponse.players?.max ?? 0,
      liste: (reponse.players?.sample || []).map((j) => j.name).filter((n) => n && !n.includes('§')),
    },
    version: versionLisible(reponse.version?.name),
    motd: texteMotd(reponse.description),
    latence,
    source: 'direct',
  };
}

function depuisApi(json) {
  if (!json.online) return { enLigne: false, source: 'api' };
  return {
    enLigne: true,
    joueurs: {
      enLigne: json.players?.online ?? 0,
      max: json.players?.max ?? 0,
      liste: (json.players?.list || []).map((j) => j.name).filter(Boolean),
    },
    version: versionLisible(json.version),
    motd: (json.motd?.clean || []).map((l) => l.trim()).filter(Boolean).join('\n'),
    latence: null,
    source: 'api',
  };
}

async function pingApi(hote, port) {
  const adresse = port ? `${hote}:${port}` : hote;
  const reponse = await fetch(`https://api.mcsrvstat.us/3/${encodeURIComponent(adresse)}`, {
    headers: { 'User-Agent': UA },
    signal: AbortSignal.timeout(8000),
  });
  if (!reponse.ok) throw new Error(`mcsrvstat.us a répondu ${reponse.status}`);
  return depuisApi(await reponse.json());
}

/**
 * Statut du serveur : { enLigne, joueurs: { enLigne, max, liste }, version, motd, latence, source }.
 * Garde le résultat 20 secondes pour ne pas pinger à chaque commande.
 */
async function statutServeur({ ip, port = null, apiSecours = true, forcer = false } = {}) {
  const cle = `${ip}:${port}`;
  if (!forcer && cache.cle === cle && Date.now() - cache.quand < CACHE_MS) return cache.resultat;
  let resultat;
  try {
    const cible = await resoudre(ip, port);
    resultat = depuisPing(await pingDirect(cible.hote, cible.port, { nomHandshake: ip }));
  } catch (erreurDirecte) {
    resultat = { enLigne: false, source: 'direct', erreur: erreurDirecte.message };
    if (apiSecours) {
      try {
        resultat = await pingApi(ip, port);
      } catch (erreurApi) {
        resultat.erreur += ` ; API : ${erreurApi.message}`;
      }
    }
  }
  cache = { cle, quand: Date.now(), resultat };
  return resultat;
}

/** Icône du serveur, servie par mcsrvstat.us (Discord la met en cache). */
const urlIcone = (ip) => `https://api.mcsrvstat.us/icon/${encodeURIComponent(ip)}`;

module.exports = { statutServeur, pingDirect, resoudre, texteMotd, versionLisible, depuisApi, varint, lireVarint, urlIcone };
