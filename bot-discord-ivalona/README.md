# Bot Discord d'Ivalona

Bot Discord sur mesure pour le serveur Minecraft **Ivalona** (`play.ivalona.fr`, OneBlock). Il est écrit en
JavaScript avec discord.js 14 et n'a besoin d'aucune base de données : tout est gardé dans `data/donnees.json`.

## Ce qu'il fait

| Catégorie | Fonctions |
|---|---|
| 🎫 Tickets | Panneau à boutons (support, signalement, boutique, bug, contestation, candidature), formulaire adapté à chaque demande, salon privé membre + staff, « Prendre en charge », ajout/retrait de membres, fermeture avec **transcript HTML** envoyé aux logs et en MP |
| ⛏️ Minecraft | `/statut` (joueurs, version, latence, MOTD), `/ip`, `/skin`, statut du bot « 3/500 joueurs », message de statut tenu à jour, salon vocal compteur « 🟢 En ligne : 3 » |
| 🎭 Rôles | Panneaux de rôles à boutons, mode « plusieurs rôles » ou « un seul à la fois » |
| 👋 Bienvenue | Message d'arrivée, départs façon messages de mort Minecraft, rôle automatique, règlement avec bouton « J'accepte », pseudo Minecraft vérifié chez Mojang et mis en surnom |
| 🛡️ Modération | ban, unban, kick, mute (durée), avertissements avec sanctions automatiques (3 → mute 1 h, 5 → kick, 7 → ban), clear, slowmode, verrouillage de salon, anti-invitations Discord, logs des sanctions et des messages supprimés ou modifiés |
| ⭐ Niveaux | XP par message (une fois par minute), phases OneBlock (Plaines → Nether → End), rôles de récompense, `/rang`, `/classement` |
| 🎁 Giveaways | Bouton de participation, rôle requis, tirage automatique (même après un redémarrage), relance |
| 💡 Suggestions | Votes 👍/👎 (un par personne), fil de discussion, réponse du staff (acceptée, refusée…) envoyée à l'auteur |
| ℹ️ Général | `/aide` par catégorie, `/membre`, `/serveur`, `/sondage` (sondage natif de Discord), `/annonce` (formulaire avec mise en forme) |

Le bot porte les visuels du pack Ivalona (dossier `images/`) : la bannière « Bienvenue » sur chaque arrivée, le
visuel « Besoin d'aide ? » sur le panneau des tickets, « Aide & commandes » sur `/aide`, la bannière du serveur
sur `/ip` et le règlement. Ses messages sont au vert du logo, et le logo devient sa photo de profil au premier
démarrage s'il n'en a pas encore.

Le statut du serveur passe par un ping direct (avec l'enregistrement SRV qui envoie `play.ivalona.fr` vers le
port 25003). Si ton hébergeur bloque ce ping, le bot passe tout seul par l'API publique mcsrvstat.us.

Pour présenter le bot aux membres ou guider la personne qui l'installe, des messages prêts à coller dans
Discord sont dans [`docs/messages-discord.md`](docs/messages-discord.md).

## 1. Créer le bot sur Discord

1. Va sur <https://discord.com/developers/applications> → **New Application** → nomme-la « Ivalona ».
2. Onglet **Bot** :
   - la photo de profil peut rester vide : au premier démarrage, le bot prend le logo `images/logo.png` ;
   - **Reset Token**, puis copie le jeton (garde-le secret : il donne le contrôle total du bot) ;
   - désactive **Public Bot** : le bot reste privé, seul le propriétaire de l'application peut l'inviter ;
   - active **SERVER MEMBERS INTENT** et **MESSAGE CONTENT INTENT**, puis **Save Changes**.
3. Onglet **General Information** : copie l'**Application ID**.
4. Invite le bot en remplaçant `ID_APPLICATION` dans ce lien :

   `https://discord.com/oauth2/authorize?client_id=ID_APPLICATION&scope=bot+applications.commands&permissions=564359105866838`

   (Le bot affiche aussi ce lien dans sa console à chaque démarrage.)

## 2. Le mettre chez ton hébergeur (panneau Pterodactyl)

1. Crée un serveur **Node.js** (souvent appelé « Node.js », « Discord.js » ou « Generic Node »). Dans
   **Startup**, choisis l'image **Node 22** (18.17 au minimum) et laisse le fichier de démarrage sur `index.js`.
2. Dans **Files**, envoie le contenu de ce dossier (`index.js`, `package.json`, `package-lock.json`,
   `config.json`, `NOUVEAUTES.md`, les dossiers `src` et `images`), ou le zip du bot puis **Unarchive**. Pas
   besoin d'envoyer `tests` ni `node_modules`. C'est la seule fois : ensuite, `/maj` fait les mises à jour.
3. Toujours dans **Files**, **New File**, nomme-le `.env` et écris dedans :

   ```
   DISCORD_TOKEN=colle_ton_jeton_ici
   ```

4. **Start**. Le panneau installe discord.js (`npm install`) puis lance le bot. La console doit afficher :

   ```
   ✅ Connecté en tant que Ivalona#1234
   🔗 Lien d'invitation : https://discord.com/oauth2/authorize?...
     ✔ 30 commandes slash sur « Ivalona »
   ```

   Si la console dit `Cannot find module 'discord.js'`, active l'installation automatique des paquets dans
   **Startup** (ou mets `discord.js` dans « Additional Node packages ») et redémarre.

## 3. Le régler sur ton Discord (5 minutes)

Dans l'ordre, avec un compte qui a la permission « Gérer le serveur » :

1. **Paramètres du serveur → Rôles** : glisse le rôle du bot **au-dessus** des rôles qu'il doit donner
   (Joueur, Visiteur, récompenses) et des membres qu'il doit pouvoir sanctionner.
2. `/config role reglage:Staff (tickets, modération) role:@Staff` — ton rôle staff.
3. `/config installer` — crée les catégories et salons qui manquent : logs et transcripts (privés, visibles
   par le staff), catégorie des tickets, bienvenue, suggestions, niveaux, statut en direct, compteur vocal.
   Tu peux aussi choisir tes propres salons avec `/config salon`.
4. `/config role reglage:Vérifié role:@Joueur` — le rôle donné quand on accepte le règlement.
   En option, `/config role reglage:Donné à l'arrivée role:@Visiteur` : donné à l'arrivée, retiré à la
   vérification. Règle alors tes salons pour que @Visiteur ne voie que #règlement.
5. Publie les panneaux, chacun dans son salon :
   - `/ticket panneau` dans #support ;
   - `/verification panneau` dans #règlement ;
   - `/roles panneau titre:🔔 Notifications role1:@Annonces role2:@Events` dans #rôles.
6. En option : `/config recompense niveau:10 role:@Mineur confirmé` pour récompenser l'activité.
7. `/config voir` résume tous les réglages.

## 4. Les mises à jour par `/maj`

Le bot se met à jour depuis son dépôt GitHub privé, **destingood/bot-ivalona** (`maj.depot` dans
`config.json`), sans renvoyer de fichier :

- toutes les 6 heures, il regarde s'il y a une nouvelle version et le dit dans le salon des logs ;
- un administrateur tape `/maj` : le bot montre la version, les nouveautés (tirées de `NOUVEAUTES.md`) et les
  fichiers touchés, puis **Installer et redémarrer** ;
- il télécharge seulement les fichiers qui ont changé, vérifie chacun (empreinte git, syntaxe), garde
  l'ancienne version dans `data/maj-sauvegarde`, met la nouvelle en place et redémarre tout seul en quelques
  secondes (`npm install` d'abord si les dépendances ont changé), puis confirme dans les logs ;
- si la nouvelle version plante avant d'être prête, il remet l'ancienne et le dit dans les logs.

Jamais touchés : `.env`, `data/` (tout ce que le bot retient), `node_modules/`. Dans `config.json`, un réglage
changé sur l'hébergeur garde sa valeur et les nouveaux réglages du dépôt s'ajoutent. Un fichier changé sur
l'hébergeur que le dépôt ne change pas (une image remplacée, par exemple) reste tel quel.

**Une seule fois, le propriétaire du dépôt crée le jeton GitHub** qui permet au bot de lire son dépôt :

1. <https://github.com/settings/personal-access-tokens/new> (GitHub → Settings → Developer settings →
   Personal access tokens → **Fine-grained tokens** → **Generate new token**).
2. Nom : `bot Ivalona` ; expiration : la plus longue proposée (note la date, il faudra le renouveler).
3. **Repository access** → **Only select repositories** → `bot-ivalona`.
4. **Permissions** → **Repository permissions** → **Contents** : **Read-only**. Rien d'autre.
5. **Generate token**, copie-le, puis dans le panneau de l'hébergeur ajoute une ligne au fichier `.env` et
   fais **Restart** :

   ```
   GITHUB_TOKEN=github_pat_…
   ```

Comme le jeton du bot, il ne passe jamais par Discord. Il ne donne que la lecture de `bot-ivalona`, rien
d'autre de ton compte GitHub. Pour couper les mises à jour automatiques sans couper `/maj`, mets
`maj.verificationHeures` à `0`.

**Publier une version** : change le code dans ce dossier, monte `version` dans `package.json` (et
`package-lock.json`), écris ce qu'elle apporte en tête de `NOUVEAUTES.md` (un test vérifie les deux), puis pousse
le dossier sur une branche `claude/version-x.y.z` de `bot-ivalona` et ouvre une PR vers `main`. Le
propriétaire du dépôt la relit et la fusionne : c'est ce qui publie la version. Le bot la signale dans les logs ;
elle s'installe quand un admin tape `/maj`.

## Toutes les commandes

🔒 = réservé au staff (Discord les cache aux autres ; tu peux changer qui les voit dans
**Paramètres du serveur → Intégrations → Ivalona**).

| Commande | Rôle |
|---|---|
| `/aide` | Toutes les commandes, par catégorie |
| `/statut`, `/ip`, `/skin pseudo` | Serveur Minecraft, comment le rejoindre, skin d'un joueur |
| `/lier pseudo` | Lie ton pseudo Minecraft à ton compte Discord |
| `/rang`, `/classement` | Niveau, phase OneBlock, classement |
| `/suggestion proposer` | Proposer une idée |
| `/membre`, `/serveur`, `/ping` | Fiches et latence |
| `/ticket fermer` | Ferme le ticket (son auteur ou le staff) |
| `/ticket panneau` 🔒, `/ticket ajouter`, `/ticket retirer`, `/ticket renommer` | Tickets (staff) |
| `/ban`, `/unban`, `/kick`, `/mute`, `/unmute` 🔒 | Sanctions, avec message privé au membre et log |
| `/warn ajouter / liste / retirer / effacer` 🔒 | Avertissements et sanctions automatiques |
| `/clear`, `/slowmode`, `/verrouiller`, `/deverrouiller` 🔒 | Gestion des salons |
| `/giveaway lancer / terminer / relancer / liste` 🔒 | Giveaways |
| `/suggestion repondre` 🔒 | Réponse du staff à une suggestion |
| `/sondage`, `/annonce` 🔒 | Sondage et annonce mise en forme |
| `/roles panneau`, `/verification panneau` 🔒 | Panneaux à boutons |
| `/xp donner / retirer / reinitialiser` 🔒 | Gérer l'XP |
| `/config voir / installer / salon / role / recompense / effacer` 🔒 | Réglages |
| `/maj` 🔒 | Installe la dernière version du bot (administrateurs) |

## Personnaliser (`config.json`)

Modifie `config.json` dans le panneau puis redémarre le bot :

- `serveur` : nom, IP (`port: null` = automatique), mode, `versionAffichee` (vide = version lue au ping),
  liens `site`, `boutique`, `vote`, `wiki` (des boutons apparaissent sous `/ip` et `/statut` dès qu'un lien est rempli) ;
- `couleurs` : couleurs des messages (format `#86CE0B`, le vert du logo pour `principale`) ;
- `images` : les visuels du pack, chemins dans le dossier du bot (`images/accueil.jpg`) ou adresses `https://`.
  `logo` (photo de profil, prise seulement si le bot n'en a pas), `banniere` (`/ip`, règlement), `accueil`
  (arrivées), `tickets` (panneau des tickets), `aide` (`/aide`). Mets `""` pour enlever une image. Pour en
  changer une, remplace le fichier dans `images/` (PNG, JPG, GIF ou WebP, idéalement moins de 300 Ko : il est
  envoyé avec chaque message d'arrivée). Un panneau déjà posté garde son ancienne image : relance
  `/ticket panneau` ou `/verification panneau` ;
- `tickets.types` : les boutons du panneau et leurs questions (5 au plus, 45 caractères par question, style `court` ou `long`) ;
- `bienvenue`, `verification.regles` : textes d'arrivée, messages de départ, règlement ;
- `verification.demanderPseudo`, `verifierPseudoMojang`, `renommerAvecPseudo` : mets `false` pour désactiver ;
- `niveaux` : XP par message, délai, phases, messages ;
- `moderation.sanctionsAuto` : nombre d'avertissements → `mute` (avec `duree`), `kick` ou `ban` ;
- `statut` : fréquence du ping, textes du statut et du compteur ;
- `maj` : dépôt GitHub suivi (`depot`, `branche`) et heures entre deux vérifications (`verificationHeures`, `0` = jamais).

Au démarrage, le bot vérifie `config.json` et dit précisément quelle ligne corriger si quelque chose cloche.

## Sauvegarde

Tout ce que le bot retient (tickets ouverts, avertissements, XP, giveaways, suggestions, réglages `/config`)
est dans `data/donnees.json`. Télécharge ce fichier de temps en temps depuis le panneau.

## Problèmes fréquents

- **« Intents privilégiés désactivés »** : étape 1.2, active les deux intents puis redémarre.
- **Les commandes n'apparaissent pas** : réinvite le bot avec le lien de l'étape 1.4 (il faut
  `applications.commands`), puis `Ctrl + R` dans Discord.
- **« Le rôle … est au-dessus du mien »** : étape 3.1, monte le rôle du bot.
- **Le serveur Minecraft apparaît hors ligne alors qu'il tourne** : laisse `statut.apiSecours` à `true`.
  Si ton serveur change de port sans enregistrement SRV, mets ce port dans `serveur.port`.
- **Un membre ne reçoit pas les MP du bot** : ses messages privés sont fermés ; le bot continue sans erreur.
- **`/maj` : « GitHub refuse le jeton »** : le jeton GitHub a expiré ; crée-en un nouveau (étape 4) et
  remplace la ligne `GITHUB_TOKEN` dans `.env`, puis **Restart**. « Dépôt introuvable » : le jeton n'a pas
  accès à `bot-ivalona`, ou `maj.depot` est faux.
- **« La version … a planté au démarrage »** dans les logs : le bot est revenu tout seul à l'ancienne version ;
  la console de l'hébergeur dit pourquoi. `/maj` la proposera encore, avec un avertissement.

## Pour les développeurs

```
npm install
npm test
```

Les 45 tests tournent sans jeton ni connexion : ils utilisent de vrais objets discord.js et une API Discord
simulée (`tests/harnais.js`), un faux serveur Minecraft pour le ping et un faux GitHub pour `/maj`
(`tests/faux-github.js`). Le code est dans `src/` : `superviseur.js` (lance `bot.js` et le relance après une
mise à jour), `demarrage.js` (connexion et routage), un fichier par fonction dans `src/modules/`, les outils
partagés dans `src/outils/` (`maj.js` : téléchargement, vérification, fusion de `config.json`, retour arrière).
