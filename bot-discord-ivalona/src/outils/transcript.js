// Transcript d'un ticket : une page HTML lisible dans n'importe quel navigateur, envoyée en pièce jointe.
const { AttachmentBuilder } = require('discord.js');
const { config } = require('../config');

const MAX_MESSAGES = 2000;

const echapper = (texte) => String(texte ?? '')
  .replace(/&/g, '&amp;')
  .replace(/</g, '&lt;')
  .replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;');

/** Tous les messages d'un salon, du plus ancien au plus récent (2 000 au plus). */
async function tousLesMessages(salon) {
  const messages = [];
  let avant;
  while (messages.length < MAX_MESSAGES) {
    const lot = await salon.messages.fetch({ limit: 100, ...(avant ? { before: avant } : {}) });
    if (lot.size === 0) break;
    messages.push(...lot.values());
    avant = lot.last().id;
    if (lot.size < 100) break;
  }
  return messages.sort((a, b) => a.createdTimestamp - b.createdTimestamp);
}

function htmlTranscript({ titre, sousTitre, messages }) {
  const lignes = messages.map((m) => {
    const morceaux = [];
    if (m.content) morceaux.push(`<div class="texte">${echapper(m.content)}</div>`);
    for (const e of m.embeds || []) {
      const titreEmbed = e.title ? `<b>${echapper(e.title)}</b><br>` : '';
      const champs = (e.fields || []).map((c) => `<br><b>${echapper(c.name)}</b><br>${echapper(c.value)}`).join('');
      morceaux.push(`<div class="embed">${titreEmbed}${echapper(e.description || '')}${champs}</div>`);
    }
    for (const a of m.attachments?.values?.() || []) {
      morceaux.push(`<div class="fichier">📎 <a href="${echapper(a.url)}">${echapper(a.name)}</a></div>`);
    }
    const auteur = m.author || {};
    const avatar = typeof auteur.displayAvatarURL === 'function' ? auteur.displayAvatarURL({ size: 64 }) : '';
    const date = new Date(m.createdTimestamp).toLocaleString('fr-FR', { timeZone: 'Europe/Paris' });
    return `<div class="message"><img class="avatar" src="${echapper(avatar)}" alt="">`
      + `<div><span class="auteur${auteur.bot ? ' bot' : ''}">${echapper(auteur.username || 'inconnu')}</span>`
      + `<span class="date">${echapper(date)}</span>${morceaux.join('')}</div></div>`;
  });
  return `<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>${echapper(titre)}</title>
<style>
body{background:#313338;color:#dbdee1;font-family:system-ui,sans-serif;margin:0;padding:24px}
h1{color:${config.couleurs.principale};margin:0 0 4px}p.info{color:#949ba4;margin:0 0 24px}
.message{display:flex;gap:12px;padding:8px 0;border-top:1px solid #3f4147}
.avatar{width:40px;height:40px;border-radius:50%;background:#1e1f22}
.auteur{font-weight:600;color:#f2f3f5}.auteur.bot{color:#55ffff}
.date{color:#949ba4;font-size:12px;margin-left:8px}
.texte{white-space:pre-wrap;margin-top:2px}
.embed{border-left:4px solid ${config.couleurs.principale};background:#2b2d31;padding:8px 12px;margin-top:4px;border-radius:4px;white-space:pre-wrap}
.fichier a{color:#00a8fc}
</style></head><body>
<h1>${echapper(titre)}</h1><p class="info">${echapper(sousTitre)}</p>
${lignes.join('\n')}
</body></html>`;
}

/** { fichier (pièce jointe Discord), nombre de messages } pour le salon d'un ticket. */
async function fabriquerTranscript(salon, sousTitre) {
  const messages = await tousLesMessages(salon);
  const html = htmlTranscript({ titre: `Ticket #${salon.name}`, sousTitre, messages });
  return {
    fichier: new AttachmentBuilder(Buffer.from(html, 'utf8'), { name: `transcript-${salon.name}.html` }),
    nombre: messages.length,
  };
}

module.exports = { fabriquerTranscript, htmlTranscript, echapper };
