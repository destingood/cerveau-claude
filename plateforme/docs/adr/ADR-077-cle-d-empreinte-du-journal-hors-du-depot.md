# ADR-077 — Clé d'empreinte du journal (HMAC) hors du dépôt

- Statut : proposé (plan B362 validé par l'utilisateur le 01/12/2026 ; décisions D1 à D10)
- Date : 2026-12-01
- Phase : plan du cerveau, Bloc B « Le pont MCP », avant de le brancher
- Amende l'ADR-071 (option 2, « à décider plus tard ») ; s'appuie sur l'ADR-073 (lecteur `ctypes`)

## Contexte
Le pont `cerveau-plateforme` (ADR-069) garde au journal chaque argument par son nom et le SHA-256
de son JSON canonique (ADR-071). Une valeur courte (un nom, un montant, un IBAN) se confirme par
qui la devine : il suffit de calculer le SHA-256 d'un candidat et de le chercher dans
`var/audit/payloads/`, que Claude Code lit. Le pont répond en outre à toute valeur que Claude
lui envoie : sans séparation des usages, l'empreinte d'un nombre choisi, passé en argument,
vaudrait preuve d'un chiffre de l'utilisateur (B360, `user-figure`).

Faits vérifiés le 01/12/2026 :
- documentation des permissions de Claude Code (code.claude.com/docs/en/permissions, § « How
  path patterns match ») : « `~/path` | Path from home directory | `Read(~/Documents/*.pdf)` » ;
  `/path` part du fichier de réglages, `//path` de la racine. Les règles
  `Read(~/.config/cerveau/**)` et `Edit(~/.config/cerveau/**)` visent donc le dossier de la clé ;
- `CredReadW`, `CredWriteW`, `CredDeleteW`, `CredFree` (`advapi32.dll`, `wincred.h`) : signatures,
  structure `CREDENTIALW` et constantes écrites de mémoire, **A_VERIFIER** (même réserve que
  l'ADR-073) jusqu'au test aller-retour sous Windows (`tests/test_audit_keyed.py`).

## Options
1. **Garder le SHA-256 seul** (ADR-071). Rien à faire ; la limite reste.
2. **Sel public** dans le journal. Inutile : qui lit le sel recalcule l'empreinte.
3. **HMAC-SHA256 avec une clé de l'utilisateur, hors du dépôt.** Retenue. Bibliothèque standard
   (`hmac`, `secrets`, `ctypes`) : aucune dépendance (R14 sans objet).
4. **`keyring`** (MIT) pour ranger la clé. Écartée comme pour l'ADR-073 : quatre dépendances, et
   le lecteur `ctypes` suffit.

## Décision
- **Clé** : 32 octets de `secrets.token_bytes`. Sous Windows, identifiant générique
  `CERVEAU/audit-key` du Gestionnaire d'identification, `CRED_PERSIST_LOCAL_MACHINE`, octets bruts ;
  ailleurs, `~/.config/cerveau/audit.key`, une ligne `cerveau-audit-key:v1:<base64url, 43
  caractères>`, fichier 0600 dans un dossier 0700, tous deux à l'utilisateur, sans lien
  symbolique ; une clé plus courte, mal formée ou trop ouverte est refusée. Aucune variable
  d'environnement ne déplace la clé : le dossier personnel vient de la base des comptes, ni `HOME`
  ni `XDG_CONFIG_HOME` ne sont lus (D1 ; écart assumé avec la mention de `$XDG_CONFIG_HOME` du
  plan : un chemin choisi par Claude serait une clé qu'il connaît).
- **Identifiant** : `HMAC-SHA256(clé, "cerveau/audit-key-id/v1")`, 16 caractères hexadécimaux. Seul
  affiché et journalisé ; la clé ne l'est jamais (D4).
- **Empreinte** : `HMAC-SHA256(clé, "cerveau/" + domaine + "/v1" + NUL + JSON canonique)`, écrite
  `hmac-sha256:<identifiant>:<64 hex>` ; le nom de l'argument n'y entre pas (D6). Domaines,
  liste fermée (`core/audit/keyed.py`) : `bridge-argument`, `proposal-summary` et `user-figure`
  (réservé à B360, inutilisé).
- **Portée** (D2) : le pont seul. L'orchestrateur garde le SHA-256 (`PLAIN_SHA256`, défaut de
  `RequestScope.digester`). Chaque entrée du pont (`TOOL_CALL` des acteurs `interface` et
  `orchestrator`, `POLICY` de `proposer_action`) porte `digest_key_id` ; le résumé d'une action
  va dans `summary_digest`, à clé, au lieu de `summary_sha256` (D8). `replay_arguments`
  (ADR-027) reste en clair, inchangé.
- **Démarrage** : sans clé, avec une clé mal formée, trop ouverte, ou dont l'identifiant n'est pas
  celui du dernier enrôlement au journal (D5), le pont refuse : message sur stderr, entrée `ERROR`
  sans rien de la clé, code 2. Aucun repli sur le SHA-256.
- **Enrôlement** : `uv run cerveau audit enroll [--rotate]`, dans un terminal interactif
  seulement ; refuse d'écraser une clé sans `--rotate` ; `--rotate` détruit l'ancienne, sans
  archive (D3) ; entrée `CONFIG_CHANGE` de l'acteur `owner`
  `{"audit_key": "enrolled"|"rotated", "key_id": …}`. Pas de commande de rejeu (D7).
- **Garde-fous de Claude Code** (renforcement seul) : `guard_shell` refuse le code en ligne qui
  nomme `CredRead`, `CredWrite`, `CredEnumerate`, `CredDelete`, `Get-StoredCredential`,
  `keyring get|set`, `load_audit_key` ou `AUDIT_KEY_TARGET` (interpréteur, ou PowerShell hors
  recherche), `cmdkey /add|/generic|/delete` sur `CERVEAU/audit-key` (ou sur une cible variable),
  et toute lecture de `audit.key` ou de `.config/cerveau` (lecture récursive du dossier personnel
  comprise) ; `protect_paths` refuse d'y écrire ; les deux `.claude/settings.json` ajoutent
  `Read(~/.config/cerveau/**)` et `Edit(~/.config/cerveau/**)`. `cerveau audit enroll` est déjà
  refusé (mot réservé `enroll`). `git grep -n AUDIT_KEY_TARGET` et `cmdkey /list` restent permis.

## Conséquences
- Le journal ne confirme plus une valeur devinée sans la clé. `cerveau audit verify` n'est pas
  touché : la chaîne ne lit pas le contenu des payloads ; anciennes entrées en SHA-256 et
  nouvelles à clé se vérifient dans la même chaîne, avant et après une rotation (testé).
- Rejouer un incident demande la clé : l'utilisateur recalcule l'empreinte d'une valeur connue avec
  la construction ci-dessus. Après une rotation, les empreintes passées ne se recalculent plus.
- **Limite honnête** : sur un même compte, rien d'imposé par le système ne sépare Claude Code de
  la clé. La protection tient à l'absence de chemin dans le dépôt et aux refus des hooks ; un
  script écrit dans un fichier puis lancé passe (B4). Le dossier `var/audit/payloads` reste lisible
  par Claude (D10) : il n'y trouve que des empreintes à clé. Les noms de code `default_store`,
  `read_generic`, `FileKeyStore`, `CredentialStore` et la cible écrite en clair dans du code en
  ligne ne sont pas refusés (liste du plan suivie à la lettre) : à décider.
- Code partagé : le lecteur `ctypes` vit dans `core/keystore/wincred.py` (et non `core/secrets/` :
  les hooks refusent tout dossier `secrets/`), réutilisable pour les secrets de l'ADR-073.

## Mise en service par l'utilisateur
1. Dans ton propre terminal, sous le même compte Windows que Claude Code : `uv run cerveau audit
   enroll`. Il affiche l'identifiant de la clé, jamais la clé.
2. Vérifier : `cmdkey /list:CERVEAU/audit-key` (la cible existe, de type générique).
3. `make test` sur le PC : le test aller-retour du Gestionnaire d'identification (cible jetable,
   supprimée ensuite) lève l'`A_VERIFIER` des signatures.
4. Contrôle du refus : `cmdkey /delete:CERVEAU/audit-key`, puis lancer le pont : il doit refuser
   de démarrer (code 2, entrée `ERROR`) ; puis `uv run cerveau audit enroll` à nouveau.
5. Sous Linux ou sur un VPS : le même `uv run cerveau audit enroll` crée
   `~/.config/cerveau/audit.key` (0600, dossier 0700).
