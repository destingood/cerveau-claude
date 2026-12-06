// Comptes Minecraft Java (API publique de Mojang) et images de skin (mc-heads.net).
const UA = 'bot-discord-ivalona/1.0';

const pseudoValide = (pseudo) => /^[A-Za-z0-9_]{3,16}$/.test(pseudo || '');

/**
 * Profil Mojang { id, name } d'un pseudo Java, null s'il n'existe pas.
 * Lève une erreur si Mojang ne répond pas (le bot décide alors quoi faire).
 */
async function profilMojang(pseudo) {
  if (!pseudoValide(pseudo)) return null;
  const reponse = await fetch(`https://api.mojang.com/users/profiles/minecraft/${encodeURIComponent(pseudo)}`, {
    headers: { 'User-Agent': UA },
    signal: AbortSignal.timeout(6000),
  });
  if (reponse.status === 404 || reponse.status === 204) return null;
  if (!reponse.ok) throw new Error(`Mojang a répondu ${reponse.status}`);
  const json = await reponse.json();
  return json?.id ? { id: json.id, name: json.name } : null;
}

const images = (uuidOuPseudo) => ({
  tete: `https://mc-heads.net/avatar/${uuidOuPseudo}/128`,
  corps: `https://mc-heads.net/body/${uuidOuPseudo}/right`,
  telecharger: `https://mc-heads.net/download/${uuidOuPseudo}`,
  namemc: `https://namemc.com/profile/${uuidOuPseudo}`,
});

module.exports = { pseudoValide, profilMojang, images };
