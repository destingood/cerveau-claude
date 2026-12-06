// Point d'entrée : c'est le fichier que lancent les hébergeurs de bots (Pterodactyl : « index.js »).
// Le superviseur lance le bot (src/bot.js) et le relance après une mise à jour faite avec /maj.
require('./src/superviseur').lancer();
