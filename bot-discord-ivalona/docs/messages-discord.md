# Messages Discord prêts à envoyer

Deux séries de messages à copier-coller dans Discord :

- **Présentation du bot** (3 messages) : pour les membres, dans le salon des annonces ;
- **Guide d'installation** (7 messages) : pour la personne qui installe le bot, en message privé.

Pour chaque message : copie tout le texte entre les deux lignes de quatre accents graves (sans ces lignes),
colle-le dans Discord, ajoute la pièce jointe indiquée (glisse le fichier dans la fenêtre de Discord), puis envoie.
Les images sont celles du pack `ivalona-discord-pack.zip`. Chaque message fait moins de 2 000 caractères, la
limite de Discord sans Nitro.

---

## Présentation du bot

### Présentation 1/3 — pièce jointe : `ivalona-banniere.png`

````
# 🤖 Le bot Ivalona est arrivé !
Un bot fait sur mesure pour **Ivalona**, notre serveur Minecraft **OneBlock** (Java).

🌍 **IP : `play.ivalona.fr`**

Ce qu'il fait pour vous :
🎫 **Support** : un ticket privé avec le staff, en un clic
⛏️ **Serveur en direct** : joueurs en ligne, version et latence avec `/statut`
⭐ **Niveaux** : gagnez de l'XP en discutant et traversez les phases du OneBlock, des Plaines jusqu'à l'End
🎁 **Giveaways** : participez avec un bouton, le tirage se fait tout seul
💡 **Suggestions** : proposez vos idées, votez 👍 / 👎, le staff vous répond
🎭 **Rôles** : choisissez vos notifications avec des boutons

Tapez `/aide` pour voir toutes les commandes ⬇️
````

### Présentation 2/3 — pièce jointe : `ivalona-tickets.png`

````
## 🎫 Besoin d'aide ? Ouvrez un ticket
Dans le salon des tickets, cliquez sur le bouton qui correspond à votre demande :
🛠️ Support général • 🚨 Signaler un joueur • 💎 Boutique
🐛 Signaler un bug • ⚖️ Contester une sanction • 📝 Candidature staff

Un petit formulaire s'ouvre, puis un **salon privé** est créé, rien que pour vous et le staff.
- un seul ticket ouvert à la fois par membre ;
- un membre du staff le prend en charge et vous répond dans le salon ;
- quand c'est réglé, bouton 🔒 **Fermer** ou `/ticket fermer` ;
- vous recevez la copie de toute la conversation en message privé ✉️

Merci de ne pas ouvrir de ticket pour rien : le staff vous répond le plus vite possible 🙏
````

### Présentation 3/3 — pièce jointe : `ivalona-aide.png`

````
## 📖 Les commandes à connaître
`/aide` : toutes les commandes, par catégorie
`/ip` : comment rejoindre le serveur
`/statut` : le serveur est-il en ligne ? Combien de joueurs ?
`/skin` : le skin d'un joueur
`/lier` : reliez votre pseudo Minecraft à votre compte Discord
`/rang` : votre niveau et votre phase OneBlock
`/classement` : les membres les plus actifs
`/suggestion proposer` : proposez une idée
`/membre` : votre fiche, ou celle d'un autre membre

### 🌱 Les phases OneBlock
Chaque message vous rapporte de l'XP (une fois par minute). Votre niveau vous fait avancer de phase :
🌱 Plaines → ⛏️ Souterrain (niv. 5) → ❄️ Toundra (10) → 🌊 Océan (15) → 🌴 Jungle (20) → 🍄 Marais (25) → 🏜️ Désert (30) → 🔥 Nether (40) → 🌑 Profondeurs (50) → 🐉 End (60)

Qui atteindra l'End en premier ? 🟩
````

---

## Guide d'installation

### Installation 1/7 — pièces jointes : `ivalona-logo.png` et `bot-ivalona.zip`

````
# 🛠️ Installer le bot Ivalona
Salut ! Voici tout ce qu'il faut pour mettre le bot en ligne. Compte environ **15 minutes**.

📦 **En pièce jointe** : `bot-ivalona.zip`, le bot complet (code, réglages, images).

Il te faut :
- un compte Discord avec la permission **Gérer le serveur** sur le Discord d'Ivalona ;
- un serveur **Node.js** chez l'hébergeur de bots (panneau Pterodactyl), Node 22 conseillé (18.17 au minimum).

Les étapes, dans l'ordre (un message chacune) :
**1.** Créer le bot sur le portail des développeurs Discord
**2.** L'envoyer sur l'hébergeur
**3.** Le régler sur le Discord avec `/config`
**4.** Activer les mises à jour par `/maj`
Ensuite : les commandes du staff, et quoi faire si ça bloque.

> ⚠️ **Le jeton (token) du bot ne s'envoie jamais sur Discord**, ni à moi ni à personne. Il se colle seulement dans le fichier `.env` sur l'hébergeur. Celui qui a le jeton contrôle tout le bot.
````

### Installation 2/7 — sans pièce jointe

````
## 1️⃣ Créer le bot sur Discord
1. Va sur <https://discord.com/developers/applications> → **New Application** → nom : `Ivalona`.
2. Onglet **Bot** :
 - **Reset Token**, puis copie le jeton et garde-le de côté (Discord ne le réaffiche pas) ;
 - désactive **Public Bot** : le bot reste privé, personne d'autre que toi ne peut l'inviter ;
 - active **SERVER MEMBERS INTENT** et **MESSAGE CONTENT INTENT** ;
 - **Save Changes**.
 La photo de profil peut rester vide : au premier démarrage, le bot met tout seul le logo Ivalona.
3. Onglet **General Information** : copie l'**Application ID**.
4. Invite le bot sur le Discord avec ce lien, en remplaçant `ID_APPLICATION` par l'Application ID :
<https://discord.com/oauth2/authorize?client_id=ID_APPLICATION&scope=bot+applications.commands&permissions=564359105866838>

-# Le bot affiche aussi ce lien, déjà rempli, dans sa console à chaque démarrage.
````

### Installation 3/7 — sans pièce jointe

````
## 2️⃣ Le mettre sur l'hébergeur (Pterodactyl)
1. Crée un serveur **Node.js** (souvent appelé « Node.js », « Discord.js » ou « Generic Node »). Dans **Startup** : image **Node 22**, fichier de démarrage `index.js`.
2. **Files** → **Upload** → envoie `bot-ivalona.zip`, puis clic droit sur le zip → **Unarchive**. Tu dois voir `index.js`, `package.json`, `config.json` et les dossiers `src` et `images` directement à la racine. Supprime ensuite le zip.
3. **Files** → **New File**, nomme-le `.env` et écris dedans une seule ligne, avec ton jeton :
```
DISCORD_TOKEN=colle_ton_jeton_ici
```
4. **Start**. Le panneau installe discord.js puis lance le bot. La console doit afficher :
```
✅ Connecté en tant que Ivalona#1234
🔗 Lien d'invitation : https://discord.com/oauth2/authorize?...
  ✔ 30 commandes slash sur « Ivalona »
```
Si la console dit `Cannot find module 'discord.js'` : dans **Startup**, active l'installation automatique des paquets (ou mets `discord.js` dans « Additional Node packages »), puis redémarre.
````

### Installation 4/7 — sans pièce jointe

````
## 3️⃣ Le régler sur le Discord (5 minutes)
Avec un compte qui a **Gérer le serveur**, dans l'ordre :
1. **Paramètres du serveur → Rôles** : glisse le rôle du bot **au-dessus** des rôles qu'il donne (Joueur, Visiteur, récompenses) et des membres qu'il doit pouvoir sanctionner.
2. `/config role` → réglage **Staff** → ton rôle staff.
3. `/config installer` : crée les salons qui manquent (logs et transcripts visibles par le staff seulement, catégorie des tickets, bienvenue, suggestions, niveaux, statut en direct, compteur vocal). Pour prendre tes propres salons : `/config salon`.
4. `/config role` → réglage **Vérifié** → le rôle donné quand on accepte le règlement (ex. @Joueur).
 En option : réglage **Donné à l'arrivée** → @Visiteur, retiré à la vérification. Règle alors tes salons pour que @Visiteur ne voie que le règlement.
5. Publie les panneaux, chacun dans son salon :
 - `/ticket panneau` dans le salon support ;
 - `/verification panneau` dans le salon règlement ;
 - `/roles panneau` dans le salon des rôles (jusqu'à 10 rôles, ex. @Annonces, @Events).
6. En option : `/config recompense` pour donner un rôle à un niveau (ex. niveau 10 → @Mineur confirmé).
7. `/config voir` résume tout. ✅ C'est prêt !
````

### Installation 5/7 — sans pièce jointe

````
## 4️⃣ Les mises à jour, sans renvoyer de fichier
Le bot se met à jour depuis son dépôt GitHub privé. À faire une seule fois :
1. Le propriétaire du dépôt crée un **jeton GitHub** en lecture seule, limité à ce dépôt.
2. Dans **Files**, ouvre `.env` et ajoute une deuxième ligne :
```
GITHUB_TOKEN=colle_le_jeton_github_ici
```
3. **Restart**.
> ⚠️ Ce jeton ne passe pas par Discord non plus : le plus simple, c'est que le propriétaire du dépôt le colle lui-même dans le panneau.

Ensuite :
- quand une version sort, le bot le dit dans le salon des logs (il regarde toutes les 6 heures) ;
- un admin tape `/maj` : le bot montre les nouveautés, puis bouton **Installer et redémarrer** ;
- le bot redémarre seul en quelques secondes et le confirme dans les logs ;
- si la nouvelle version plante au démarrage, il revient tout seul à l'ancienne.
-# Les réglages de `config.json`, le `.env` et les données du bot ne sont jamais écrasés.
````

### Installation 6/7 — sans pièce jointe

````
## 🛡️ Commandes du staff
-# Discord les cache aux membres. Pour choisir qui les voit : Paramètres du serveur → Intégrations → Ivalona.
`/ban` `/unban` `/kick` `/mute` `/unmute` : sanctions, avec message privé au membre et log
`/warn ajouter / liste / retirer / effacer` : 3 avertissements = mute 1 h, 5 = kick, 7 = ban
`/clear` `/slowmode` `/verrouiller` `/deverrouiller` : gestion des salons
`/giveaway lancer / terminer / relancer / liste` : giveaways
`/suggestion repondre` : accepter ou refuser une suggestion (l'auteur est prévenu)
`/sondage` `/annonce` : sondage Discord, annonce mise en forme
`/ticket ajouter / retirer / renommer` : gérer un ticket
`/xp donner / retirer / reinitialiser` : gérer l'XP
`/maj` : installer la dernière version du bot (administrateurs)

## 🎨 Personnaliser
Tout se règle dans `config.json` (panneau → **Files**), puis **Restart** : liens du site, de la boutique et du vote (des boutons apparaissent sous `/ip` et `/statut`), types de tickets et leurs questions, textes de bienvenue, règlement, couleurs, images.
-# Au démarrage, le bot vérifie `config.json` et dit quelle ligne corriger si quelque chose cloche.
````

### Installation 7/7 — sans pièce jointe

````
## 🧯 Si ça bloque
**« Intents privilégiés désactivés »** → étape 1, active les deux intents, puis **Restart**.
**« Jeton invalide »** → **Reset Token** sur le portail, recolle le jeton dans `.env`, puis **Restart**.
**Les commandes n'apparaissent pas** → réinvite le bot avec le lien de l'étape 1, puis `Ctrl + R` dans Discord.
**« Le rôle … est au-dessus du mien »** → étape 3, point 1 : monte le rôle du bot.
**Le serveur Minecraft apparaît hors ligne** → attends une minute : si l'hébergeur bloque le ping, le bot passe tout seul par une API de secours.
**Un membre ne reçoit pas les messages privés du bot** → ses MP sont fermés ; le bot continue sans erreur.
**`/maj` dit que GitHub refuse le jeton** → il a expiré : le propriétaire du dépôt en crée un nouveau et le remplace dans `.env`, puis **Restart**.

## 💾 Sauvegarde
Tout ce que le bot retient (tickets, avertissements, XP, giveaways, réglages `/config`) est dans `data/donnees.json`. Télécharge ce fichier de temps en temps depuis **Files**.

Une question ? Écris-moi 🙂
````
