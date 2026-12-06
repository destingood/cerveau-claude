// Envoi dans les salons de logs réglés avec /config. Sans salon réglé, rien n'est envoyé.

/** `type` : « logs » (modération, messages, arrivées) ou « transcripts » (tickets fermés, sinon les logs). */
async function envoyerLog(guilde, donnees, charge, type = 'logs') {
  const salons = donnees.config.salons;
  const id = type === 'transcripts' ? (salons.transcripts || salons.logs) : salons.logs;
  if (!id) return null;
  const salon = guilde.channels.cache.get(id);
  if (!salon?.isTextBased()) return null;
  const message = typeof charge.toJSON === 'function' ? { embeds: [charge] } : charge;
  return salon.send({ allowedMentions: { parse: [] }, ...message }).catch((e) => {
    console.warn(`Log impossible dans #${salon.name} : ${e.message}`);
    return null;
  });
}

module.exports = { envoyerLog };
