// Qui est staff, et qui peut sanctionner qui.
const { PermissionFlagsBits } = require('discord.js');

/** Staff = rôle staff réglé avec /config, ou permission « Gérer le serveur ». */
function estStaff(membre, donnees) {
  if (!membre) return false;
  if (membre.permissions?.has(PermissionFlagsBits.ManageGuild)) return true;
  const roleStaff = donnees.config.roles.staff;
  return Boolean(roleStaff && membre.roles?.cache?.has(roleStaff));
}

/**
 * Raison pour laquelle `moderateur` ne peut pas viser `cible` avec `action`, ou null si c'est permis.
 * `action` : « ban », « kick », « mute » ou « warn » (un avertissement ne demande rien au bot).
 */
function refusSanction(moderateur, cible, action) {
  const guilde = moderateur.guild;
  if (cible.id === moderateur.id) return 'Tu ne peux pas te sanctionner toi-même.';
  if (cible.id === guilde.ownerId) return 'Impossible de sanctionner le propriétaire du serveur.';
  if (cible.id === guilde.members.me?.id) return 'Je ne vais pas me sanctionner moi-même 😅';
  if (moderateur.id !== guilde.ownerId && moderateur.roles.highest.comparePositionTo(cible.roles.highest) <= 0) {
    return 'Ce membre a un rôle égal ou supérieur au tien.';
  }
  if (action === 'warn') return null;
  const possible = { ban: cible.bannable, kick: cible.kickable, mute: cible.moderatable }[action];
  if (!possible) return 'Je ne peux pas : mon rôle doit être placé au-dessus du sien dans les réglages du serveur.';
  if (action === 'mute' && cible.permissions.has(PermissionFlagsBits.Administrator)) {
    return 'Discord ne permet pas de rendre muet un administrateur.';
  }
  return null;
}

/** Raison pour laquelle le bot ne peut pas donner `role`, ou null. */
function refusRole(role) {
  const moi = role.guild.members.me;
  if (role.id === role.guild.id) return 'Le rôle @everyone ne se donne pas.';
  if (role.managed) return `Le rôle ${role.name} est géré par une intégration (bot, boost) : je ne peux pas le donner.`;
  if (!moi?.permissions.has(PermissionFlagsBits.ManageRoles)) return 'Il me manque la permission « Gérer les rôles ».';
  if (moi.roles.highest.comparePositionTo(role) <= 0) {
    return `Le rôle ${role.name} est au-dessus du mien : place mon rôle plus haut dans Paramètres du serveur → Rôles.`;
  }
  return null;
}

module.exports = { estStaff, refusSanction, refusRole };
