# ADR-077 — Clé d'empreinte du journal (HMAC) hors du dépôt

- Statut : proposé (plan B362 validé par l'utilisateur le 01/12/2026 ; décisions D1 à D10).
  Amendé le 01/12/2026 après une relecture : un nonce par empreinte, des garde-fous élargis et
  la limite écrite sans détour.
- Date : 2026-12-01
- Phase : plan du cerveau, Bloc B « Le pont MCP », avant de le brancher
- Amende l'ADR-071 (option 2, « à décider plus tard ») ; s'appuie sur l'ADR-073 (lecteur `ctypes`)

## Contexte
Le pont `cerveau-plateforme` (ADR-069) garde au journal chaque argument par son nom et le SHA-256
de son JSON canonique (ADR-071). Une valeur courte (un nom, un montant, un IBAN) se confirme par
qui la devine : il suffit de calculer le SHA-256 d'un candidat et de le chercher dans
`var/audit/payloads/`, que Claude Code lit. Le pont répond en outre à toute valeur que Claude
lui envoie, et il journalise aussi un appel refusé, au plafond compris : il prend l'empreinte de
n'importe quelle valeur choisie par Claude. Sans autre précaution, une empreinte à clé ferait donc
du pont un oracle : Claude ferait prendre l'empreinte d'un candidat et la chercherait parmi les
entrées passées. Et sans séparation des usages, l'empreinte d'un nombre choisi, passé en
argument, vaudrait preuve d'un chiffre de l'utilisateur (B360, `user-figure`).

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
3. **HMAC-SHA256 avec une clé de l'utilisateur, hors du dépôt, et un nonce par empreinte.**
   Retenue. Bibliothèque standard (`hmac`, `secrets`, `ctypes`) : aucune dépendance (R14 sans
   objet).
4. **`keyring`** (MIT) pour ranger la clé. Écartée comme pour l'ADR-073 : quatre dépendances, et
   le lecteur `ctypes` suffit.

## Décision
- **Clé** : 32 octets de `secrets.token_bytes`. Sous Windows, identifiant générique
  `CERVEAU/audit-key` du Gestionnaire d'identification, `CRED_PERSIST_LOCAL_MACHINE`, octets bruts ;
  ailleurs, `~/.config/cerveau/audit.key`, une ligne `cerveau-audit-key:v1:<base64url, 43
  caractères>`, fichier ordinaire à un seul nom (lien physique refusé), 0600, dans un dossier 0700,
  tous deux à l'utilisateur, sans lien symbolique, ouvert sans attendre (un tube nommé est
  refusé) ; une clé plus courte, mal formée ou trop ouverte est refusée ; l'écriture se fait par
  un fichier temporaire déplacé, puis le dossier est synchronisé. Aucune variable d'environnement
  ne déplace la clé : le dossier personnel vient de la base des comptes, ni `HOME` ni
  `XDG_CONFIG_HOME` ne sont lus (D1 ; écart assumé avec la mention de `$XDG_CONFIG_HOME` du plan :
  un chemin choisi par Claude serait une clé qu'il connaît). Les hooks prennent le même dossier
  personnel.
- **Identifiant** : `HMAC-SHA256(clé, "cerveau/audit-key-id/v1")`, 16 caractères hexadécimaux. Seul
  affiché et journalisé ; la clé ne l'est jamais (D4).
- **Empreinte** : `HMAC-SHA256(clé, "cerveau/" + domaine + "/v2" + NUL + nonce + JSON canonique)`,
  où le nonce fait 16 octets tirés par `secrets` pour chaque empreinte ; elle s'écrit
  `hmac-sha256:<identifiant>:<nonce, 32 hex>:<64 hex>`, le nonce restant ainsi dans l'entrée. Le
  nom de l'argument n'y entre pas (D6). Domaines, liste fermée (`core/audit/keyed.py`) :
  `bridge-argument`, `proposal-summary` et `user-figure` (réservé à B360, inutilisé).
  - Conséquence voulue : deux entrées d'une même valeur ont deux empreintes différentes, et
    l'empreinte qu'obtient Claude d'un candidat n'égale jamais celle d'une entrée passée ; le pont
    n'est plus un oracle. D6 perd sa propriété « la même valeur se relie d'une entrée à l'autre ».
  - Pour B360 : une empreinte `user-figure` aura aussi son nonce, et le pont ne doit jamais
    journaliser l'empreinte `user-figure` d'une valeur choisie par Claude (seulement celle d'un
    chiffre reçu de l'utilisateur lui-même).
- **Portée** (D2) : le pont seul. L'orchestrateur garde le SHA-256 (`PLAIN_SHA256`, défaut de
  `RequestScope.digester`). Chaque entrée du pont (`TOOL_CALL` des acteurs `interface` et
  `orchestrator`, `POLICY` de `proposer_action`) porte `digest_key_id` ; le résumé d'une action
  va dans `summary_digest`, à clé, au lieu de `summary_sha256` (D8). `replay_arguments`
  (ADR-027) reste en clair, inchangé.
- **Démarrage** : sans clé, avec une clé mal formée, trop ouverte, ou dont l'identifiant n'est pas
  celui du dernier enrôlement (D5), le pont refuse : message sur stderr, entrée `ERROR` sans rien
  de la clé, code 2. Aucun repli sur le SHA-256. L'enrôlement est lu dans le journal même où le
  pont écrit : tous deux passent par `default_journal_path`, que `CERVEAU_AUDIT_JOURNAL` déplace
  pour le pont comme pour `cerveau audit enroll` (testé).
- **Enrôlement** : `uv run cerveau audit enroll [--rotate]`, dans un terminal interactif
  seulement ; refuse d'écraser une clé sans `--rotate` ; `--rotate` détruit l'ancienne, sans
  archive (D3) ; entrée `CONFIG_CHANGE` de l'acteur `owner`
  `{"audit_key": "enrolled"|"rotated", "key_id": …}`. Pas de commande de rejeu (D7).
- **Garde-fous de Claude Code** (renforcement seul), dans `guard_shell` :
  - code en ligne (interpréteur, `-c`, `-m`, heredoc, ou PowerShell hors recherche) qui nomme
    `CredRead`, `CredWrite`, `CredEnumerate`, `CredDelete`, `Get-StoredCredential`,
    `keyring get|set`, ou le code qui charge, range, enrôle ou utilise la clé (`core.audit.keyed`,
    `core.keystore`, `posixfile`, `load_audit_key`, `AUDIT_KEY_TARGET`, `AuditKey`, `Digester`,
    `default_store`, `FileKeyStore`, `CredentialStore`, `read_generic`, `record_enrolment`,
    `bridge_digester`, `.raw(`, `.mac(`, `.to_text(`, `.matches(`, `.keyed`), ou qui lance la
    ligne de commande depuis Python (`interfaces.cli.main`, `interfaces.cli.audit_key`) ;
  - `cmdkey` n'importe où dans une commande, et la cible `CERVEAU/audit-key` écrite n'importe où,
    sauf un simple `cmdkey /list` (avec ou sans `:cible`) ;
  - lecture ou écriture de `audit.key` ou de `.config/cerveau`, motifs (`cerv*`, `audit.k*`)
    compris, et copie, archive ou synchronisation d'un dossier qui les contient (`tar`, `cp`,
    `rsync`, `zip`, `7z`, `Compress-Archive`, `Copy-Item`, `robocopy`, `xcopy`,
    `python -m zipfile|tarfile|shutil`…), lecture récursive du dossier personnel comprise ;
  - `cerveau` lancé avec une expansion (`$`), un backtick, ou par `xargs`, `script`, `unbuffer`,
    `expect`, `socat` ou `winpty`, et tout `cerveau audit` autre que `verify`, `head` et `tail`.
  `protect_paths` refuse d'écrire la clé ; les deux `.claude/settings.json` ajoutent
  `Read(~/.config/cerveau/**)` et `Edit(~/.config/cerveau/**)`. `git grep -n AUDIT_KEY_TARGET`,
  `cmdkey /list`, `uv run cerveau config check` et `uv run cerveau audit verify` restent permis.

## Conséquences
- Le journal ne confirme plus une valeur devinée sans la clé, et le pont ne sert plus d'oracle.
  `cerveau audit verify` n'est pas touché : la chaîne ne lit pas le contenu des payloads ;
  anciennes entrées en SHA-256 et nouvelles à clé se vérifient dans la même chaîne, avant et
  après une rotation (testé).
- Rejouer un incident demande la clé et se fait **entrée par entrée** : l'utilisateur vérifie
  qu'une valeur candidate est celle d'une entrée en recalculant l'empreinte avec la clé et le
  nonce de cette entrée (`Digester.matches`). On ne retrouve plus d'un coup toutes les entrées
  d'une même valeur. Après une rotation, les empreintes passées ne se vérifient plus.
- **Limite, écrite sans détour** : sur un même compte, rien d'imposé par le système ne sépare
  Claude Code de la clé. **Tout code que la session exécute peut lire ou remplacer la clé**, et
  enrôler la sienne. Les hooks n'arrêtent que les formes simples : un nom coupé en morceaux
  (`'Cred'+'ReadW'`, `('audit'+'.key')`), `getattr`, ou un script écrit dans un fichier puis lancé
  (B4) passent. La protection tient à l'absence de chemin dans le dépôt, aux refus des hooks et au
  journal, qui garde chaque enrôlement. Le dossier `var/audit/payloads` reste lisible par Claude
  (D10) : il n'y trouve que des empreintes à clé et à nonce.
- Faux positifs connus des hooks : une commande qui cite `audit.key` ou `~/.config/cerveau` dans
  un texte (`git log -S audit.key`, corps d'une PR), ou qui nomme `cerveau` avec un `$`, est
  refusée ; la recherche par `git grep` reste permise.
- Code partagé : le lecteur `ctypes` vit dans `core/keystore/wincred.py` (et non `core/secrets/` :
  les hooks refusent tout dossier `secrets/`), réutilisable pour les secrets de l'ADR-073.
- `core/audit/keyed.py` et `interfaces/cli/audit_key.py` entrent dans la porte de couverture à
  100 % (`GATE_COVERAGE`, CI) ; `core/keystore/wincred.py` n'y entre pas, faute de pouvoir couvrir
  sous Linux le chargement réel d'`advapi32`.
- **Un magasin par système** (amendé le 01/12/2026, après l'échec de la CI Windows) : le fichier
  de clé, la base des comptes (`pwd`) et les uid vivent dans `core/keystore/posixfile.py`, à côté
  de `wincred.py` ; `keyed.py` garde le code commun et `default_store()` n'importe que le magasin
  du système (comme `core/net/throttle.py`). Chaque magasin est testé sur son système : les
  tests du fichier sont marqués POSIX, l'aller-retour réel du Gestionnaire d'identification ne
  tourne que sous Windows, et `posixfile.py` reste hors de `GATE_COVERAGE`, comme `wincred.py`.
  La commande `cerveau audit enroll` et le démarrage du pont se testent sur les deux systèmes
  avec un magasin en mémoire ou un faux `advapi32`, et les deux branches de `default_store()`
  avec `sys.platform` remplacé : `keyed.py` et `audit_key.py` restent à 100 % sous Linux comme
  sous Windows. Les hooks refusent aussi `posixfile` dans du code en ligne.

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
