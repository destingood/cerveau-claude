# ADR-076 — Vérification obligatoire des chiffres par les hooks

- Statut : proposé (plan B360 validé par l'utilisateur le 01/12/2026, avec ses décisions ; amendé le
  même jour après une revue en lecture seule : décisions A et B de l'utilisateur, sept constats)
- Date : 2026-12-01
- Phase : plan du cerveau, Bloc B « Le pont MCP », avant de le brancher (B360, G-9)
- Amende l'ADR-070 (citations retirées, vérification obligatoire) et l'ADR-069 (mise en service) ;
  s'appuie sur l'ADR-077 (empreintes à clé, domaines `user-figure` et `journal-seal`)

## Contexte
Deux trous restaient dans `verifier` (ADR-070, « limite honnête » et G-9) : les chiffres de
l'utilisateur étaient prouvés par `citations_utilisateur`, que Claude écrit lui-même ; et la
vérification restait facultative. Le pont ne voit ni le message de l'utilisateur ni la réponse
finale ; les hooks de Claude Code, eux, les voient.

Une première version (commits du 01/12) a été relue en lecture seule le même jour. La revue a montré
des contournements : un brouillon « 12\n500 € » vérifié comme 12 et 500 € puis affiché 12 500 € ;
des chiffres que le lecteur de nombres ne voit pas (`Loyer:850€`, `2500/mois`, `EUR25000`, `③`,
`Ⅻ`) ; un texte chiffré écrit avant un appel d'outil, suivi d'un dernier bloc sans chiffre ; une
vérification `ok` écrite à la main dans le journal, sans la clé ; une poignée de main prise par le
pont d'une autre session ; un `prompt_id` absent comparé à `""` ; des agents, surveillances et
outils MCP qui relancent un tour ; et des hooks lents sur un gros journal. L'utilisateur a décidé :
**A**, la vérification ne vaut que dans un dossier d'usage à part, fermé ; **B**, le Stop vérifie
tout le texte du tour, pas seulement le dernier bloc.

Faits lus le 01/12/2026 dans la documentation de Claude Code :
- hooks (https://code.claude.com/docs/en/hooks) : `prompt_id`, « UUID identifying the user prompt
  currently being processed. […] Absent until the first user input » ; `UserPromptSubmit` reçoit
  `prompt` et tourne aussi sur « A session-scoped scheduled task firing, including a `/loop`
  iteration », « A background subagent reporting back to the session that started it », « A
  message another session sends to your main conversation » et « Before v2.1.328, the output of
  code that Claude runs in a Code Mode session […] when code can run in the background » ; délai
  dépassé : « The prompt still reaches Claude without that context » ; `Stop` : « Does not run if
  the stoppage occurred due to a user interrupt », « The `last_assistant_message` field contains
  the text content of Claude's final response », « Claude Code applies an
  8-consecutive-continuation cap […] The count of consecutive continuations resets each time Claude
  calls a tool », « The `background_tasks` and `session_crons` arrays let hooks distinguish
  "session is done" from "session is paused waiting for background work to wake it back up". Both
  arrays are present when the task registry is reachable and are empty when nothing is in flight or
  scheduled » ; `transcript_path` : « The transcript file is written asynchronously and may lag the
  in-memory conversation » ; `PreToolUse` d'un outil MCP : `mcp_server` et son `source`, « Base
  trust decisions on `source` rather than on `name` […] requires Claude Code v2.1.274 or later » ;
  `onFailure` : « Requires Claude Code v2.1.295 or later », sans effet sur `Stop` ;
  `${CLAUDE_PROJECT_DIR}` : « the project root where the session started » ;
- Code Mode (https://code.claude.com/docs/en/code-mode) : « On v2.1.328 or later,
  `UserPromptSubmit` hooks don't receive code output » ; avant, « change the hook so that it
  doesn't block when `source` in its input is `poll_event` » ;
- réglages (https://code.claude.com/docs/en/settings-reference#crosssessioninbound) :
  `crossSessionInbound`, « Choose what this session does with messages arriving from your other
  Claude Code sessions » ; `"refuse"` : « Claude Code drops the message » ; « A project or local
  value applies only when it's stricter than the value managed settings, the `--settings` flag, or
  user settings give » et « `refuse` is stricter than `hold`, and `hold` is stricter than
  `accept` » ; « Claude Code reads the shared `.claude/settings.json` from the session's primary
  working directory » (https://code.claude.com/docs/en/settings) ;
- permissions (https://code.claude.com/docs/en/permissions) : `dontAsk` « Auto-denies every call
  that would otherwise prompt, though in some setups a mod you installed can still approve some of
  those calls » ; « `"mcp__*"` matches every MCP tool across all servers » dans une règle `deny`,
  et une règle `deny` l'emporte sur `allow` : refuser tous les serveurs sauf le pont passe donc par
  `dontAsk` et par le hook, pas par une règle `deny`.

Un hook Stop ne peut pas retirer un texte déjà affiché : la réponse s'affiche pendant qu'elle
s'écrit.

## Options
1. **Garder les citations et la vérification facultative** (ADR-070). Les deux trous restent.
2. **Faire passer le message et la réponse par le pont** (par exemple `updatedInput` d'un hook).
   Écartée : le pont recevrait du texte en clair, et un hook qui réécrit l'entrée d'un outil devient
   un point de confiance de plus.
3. **Les hooks sont la source de vérité, le journal sert de canal, dans tout le dépôt.** Première
   version ; la revue l'a mise en défaut, et elle touchait les sessions de développement.
4. **La même chose dans un dossier d'usage fermé** (décisions A et B). Retenue. Bibliothèque
   standard seule, aucune dépendance (R14 sans objet), coût nul.

## Décision
**Dossier d'usage `plateforme/usage/`** : son `CLAUDE.md`, son `.claude/settings.json` et son
`.mcp.json`, **vide** (`{"mcpServers": {}}` : seul l'utilisateur déclare le pont, à la main). Les
hooks de B360 n'y sont enregistrés que là ; `plateforme/.claude/settings.json` retrouve son état
d'avant B360 et aucune session de développement ne les exécute. Dans le dossier d'usage, chaque tour
est vérifié, dès le premier ; aucun fichier ne les désactive une fois la session ouverte. Les
réglages en font une pièce fermée (renforcement seul) :
- `permissions.defaultMode: "dontAsk"`, `disableBypassPermissionsMode: "disable"` ; `allow` : les
  outils du pont (`mcp__cerveau-plateforme__*`, `mcp__cerveau_plateforme__*`), `Read`, `Grep`,
  `Glob` ; `deny` : `Bash`, `PowerShell`, `Edit`, `Write`, `NotebookEdit`, `Agent`, `Task`,
  `SendMessage`, `ListAgents`, `CronCreate`, `ScheduleWakeup`, `Monitor`, `Workflow`,
  `RemoteTrigger`, `REPL`, `Skill`, `WebFetch`, `WebSearch`, `EnterWorktree`, les `.env` et le
  dossier de la clé ; tout autre serveur MCP tombe sous `dontAsk` et sous `guard_bridge` ;
- `crossSessionInbound: "refuse"` ;
- hooks : `protect_paths` et `guard_shell` (défense en profondeur), `guard_bridge`, `record_prompt`
  et `guard_answer`, tous par `${CLAUDE_PROJECT_DIR}/../.claude/hooks/…` (les scripts de la
  plateforme) ;
- tout `.mcp.json`, dont `plateforme/.mcp.json` et `usage/.mcp.json`, est protégé en écriture par
  `protect_paths` et `guard_shell`.

**Message de l'utilisateur** (`record_prompt`, `UserPromptSubmit`) : chaque nombre et chaque date
du message va au journal en clés canoniques, chacune en empreinte à clé `user-figure` avec son
nonce, plus le signe et des comptes, l'entrée entière **scellée** ; ni le texte ni un nombre en
clair (R6). Clé d'un nombre : valeur, tolérance de son écriture, pourcentage, devise (« 25 000 € » =
« 25000 euros » = « vingt-cinq mille euros », jamais « 25 k€ »). Une entrée qui porte `source`
(sortie de code en Code Mode avant 2.1.328, ou autre) n'est jamais prise pour un message : le
journal n'en garde que le type (`tour_non_utilisateur`). Sans `prompt_id`, rien n'est enregistré.
Échec (clé absente, journal non inscriptible, entrée illisible) : le message passe avec un
avertissement (décision de l'utilisateur ; pas d'`onFailure: block`). Chaque message rappelle à
Claude la règle, et signale un tour précédent fini sans vérification.

**Poignée de main et pièce fermée** (`guard_bridge`, `PreToolUse`, `onFailure: block`, matcher
`^(?:mcp__.+|CronCreate|ScheduleWakeup|Agent|Task|SendMessage|Monitor|Workflow|RemoteTrigger|Bash|PowerShell)$`) :
un outil du pont doit venir de la configuration du projet (`mcp_server.source` = `project`) ;
`verifier` est journalisé avant que le pont ne le reçoive (session, `prompt_id` exigé, appel,
empreinte à clé du brouillon normalisé), scellé ; entrée impossible : refus. Tout autre outil MCP est
refusé. Sont refusés aussi les outils qui relancent un tour : `CronCreate`, `ScheduleWakeup`,
`SendMessage`, `Agent` et `Task` sous toute forme (un sous-agent tourne en arrière-plan par défaut),
`Monitor`, `Workflow`, `RemoteTrigger`, `Bash` ou `PowerShell` avec `run_in_background`, et les
outils MCP nommés comme `send_later`, `create_trigger`, `update_trigger`, `fire_trigger`,
`send_message` (`sendMessage`, `send-message`), `schedule_message`, `create_session`,
`start_session`, `hand_off_to_session`, `watch_url`, `set_monitor`.

**Pont** (`Bridge.verify(brouillon)`) : il vérifie le **texte normalisé** (NFC, blancs réduits à une
espace), celui que le hook Stop compare. Il prend la dernière poignée de main scellée de ce texte
qu'aucune vérification n'a servie, et se lie à la session de la première ; ensuite, il ne prend que
celles de cette session. Sans poignée : `ToolError`. Il trace avec les chiffres des messages
scellés de cette session ; un chiffre de l'utilisateur ne porte jamais une mesure et reste à part.
Un chiffre que le lecteur ne lit pas (`unread_figures` : `Loyer:850€`, `2500/mois`, `1/3`,
`EUR25000`, `③`, `Ⅻ`, un `€` seul) est « illisible » et fait échouer. L'entrée de la vérification
(session, `prompt_id`, appel, poignée, empreinte du brouillon, `ok`, comptes) est scellée. Le pont
n'écrit aucune empreinte `user-figure`. `citations_utilisateur` est retiré. La date du jour est prise
à Paris.

**Lecteur de nombres** (tous les appelants) : tout espace horizontal (U+2000 à U+2006, U+3000, en
plus des espaces déjà connus) groupe les chiffres ; un groupe coupé par un retour à la ligne ou une
tabulation (« 12\n500 ») n'est ni un nombre ni deux : `trace` le refuse.

**Fin du tour** (`guard_answer`, `Stop`) : le texte du tour est **tout ce que Claude a écrit depuis
le dernier message de l'utilisateur**, lu dans le transcript ; il doit finir par
`last_assistant_message`, sinon le transcript est en retard et le tour est refusé. S'il montre un
chiffre (tout caractère de valeur numérique, signe monétaire ou `%`, ou mot-nombre ; pas le lecteur
de nombres), il faut une vérification scellée du pont, de la même session et du même `prompt_id`,
`ok`, dont le brouillon est ce texte exact. Refus aussi, quel que soit le texte : `prompt_id` absent,
`background_tasks` ou `session_crons` non vides, transcript illisible ou d'un format inconnu,
journal illisible, clé absente. Chaque refus : `decision: block`, raison en français,
`systemMessage`, entrée `POLICY` par l'empreinte seule.

**Journal** : chaque entrée relue (message, poignée, vérification, décision du Stop) est scellée
par la clé (domaine `journal-seal`, ajouté à la liste fermée de l'ADR-077) ; un lecteur vérifie le
hash chaîné de la ligne, le hash de son payload, puis le sceau, et ignore une entrée qui échoue. Il
trouve les lignes de sa session par le préfixe du `request_id`, sans analyser les autres.

## Conséquences
- Ce que le hook Stop garantit : dans le dossier d'usage, un tour ne se termine pas sur des chiffres
  non vérifiés sans une correction visible et une entrée au journal. Ce qu'il ne garantit pas : que
  l'utilisateur ne voie jamais le texte fautif (affiché pendant l'écriture), un tour interrompu
  (pas de Stop), un tour fini par le plafond des huit continuations (journalisé et signalé au
  message suivant). Après un refus, le texte du tour contient déjà la réponse refusée : Claude doit
  vérifier tout le texte, ou le tour finit au plafond.
- **Le chemin « code que la session exécute » (ADR-077) se ferme presque entièrement** dans le
  dossier d'usage : ni commande, ni écriture, ni agent, ni lecture hors du dossier (`dontAsk`).
  Ce qui reste : une permission accordée ailleurs (réglages utilisateur, gérés, ou
  `settings.local.json` de la racine du dépôt, que Claude Code applique à tout le dépôt) qui
  rouvrirait un outil non refusé ici ; un mod installé, qui peut approuver sous `dontAsk` ; un
  autre processus du compte (une session de développement, un script) qui lit la clé et forge des
  entrées scellées. Le sceau empêche seulement la forge sans la clé.
- Le pont est inutilisable sans les hooks ; hors du dossier d'usage, `verifier` répond par une
  erreur faute de poignée de main.
- Faux refus attendus : un texte retouché après la vérification, même d'un mot ; une liste
  numérotée (normalisée, « 2. » devient un nombre) ; un `[1]` de citation (un chiffre, donc une
  vérification) ; « en euros » sans montant.
- Limites : tout chiffre du message compte comme celui de l'utilisateur, document collé compris ; un
  message de plus de mille chiffres n'est gardé qu'en partie ; le hook Stop ne vérifie pas les
  sous-agents (refusés ici de toute façon) ; les hooks du plugin « cerveau » tournent aussi.
- Temps mesurés le 01/12/2026 (conteneur Linux) : démarrage de Python et imports ≈ 60 ms ; travail
  en processus, médianes, journal de 3 000 entrées : `record_prompt` 1,7 ms, `guard_answer` 1,6 ms,
  `guard_bridge` 1,0 ms ; 30 000 entrées : 8,4 ms, 7,6 ms, 5,0 ms (test
  `tests/hooks/test_hook_bridge_speed.py`, seuil à 75 ms).
- Corpus de `verifier` : 26/28 refus et 21/22 acceptations avant B360, 28/28 et 22/22 après,
  inchangés par l'amendement ; suites de l'orchestrateur (327), du comité (48), des évals (302) et
  de la recherche (33) identiques avant et après.
- Réversible : retirer les hooks du dossier d'usage rend le pont inutilisable (pas de poignée de
  main) plutôt que permissif.

## A_VERIFIER sur le PC de l'utilisateur
1. `prompt_id` présent dans les entrées `UserPromptSubmit`, `PreToolUse` et `Stop` : sans lui,
   tout est refusé ;
2. le format du transcript qu'attend `core/verification/turn_text.py` : une ligne JSON par entrée ;
   `type: "assistant"` avec `message.content` liste de blocs `{"type": "text", "text": …}` ;
   `type: "user"` pour un message (contenu texte, sans `tool_result`) et pour les résultats
   d'outils ; `isSidechain` et `isMeta` ; et qu'il rattrape `last_assistant_message` avant le Stop
   (sinon, refus répétés) ;
3. la version de Claude Code : **2.1.328 au moins** (sortie de Code Mode absente de
   `UserPromptSubmit`), ce qui couvre `onFailure` (2.1.295) et `mcp_server` (2.1.274) ;
4. la valeur de `mcp_server.source` pour un serveur du `.mcp.json` du dossier d'usage (`project`
   attendu), la forme des noms d'outils (`mcp__cerveau-plateforme__…` ou
   `mcp__cerveau_plateforme__…`) et que la règle `allow` les couvre ;
5. que `${CLAUDE_PROJECT_DIR}` vaut le dossier d'usage quand Claude Code y est lancé (et non la
   racine du dépôt) : sinon les hooks ne démarrent pas, et un Stop dont le script manque ne bloque
   pas (la documentation le dit « non-blocking ») ;
6. les valeurs de `source` d'un vrai message dans `UserPromptSubmit` (absent attendu : toute valeur
   fait ignorer le message) ;
7. les noms des outils qui relancent un tour dans cette version, et que `crossSessionInbound` et
   `dontAsk` se lisent bien depuis `usage/.claude/settings.json`.

## Mise en service, par l'utilisateur seul
1. Clé d'empreinte enrôlée (`uv run cerveau audit enroll`, ADR-077, « Mise en service »).
2. `claude --version` : 2.1.328 au moins.
3. Dans `plateforme/usage/.mcp.json`, à la main, ajouter le pont (chemin absolu de `plateforme`) :
   ```json
   {
     "mcpServers": {
       "cerveau-plateforme": {
         "command": "uv",
         "args": ["run", "--directory", "<chemin absolu de plateforme>", "python", "-m",
                  "interfaces.mcp_server"]
       }
     }
   }
   ```
   Rien d'autre à changer : `guard_mcp` (dossier de développement) n'est pas branché dans le dossier
   d'usage, où `guard_bridge` et `dontAsk` tiennent ce rôle.
4. Ouvrir Claude Code **dans `plateforme/usage/`**, approuver le serveur du projet, puis `/status` :
   les réglages du projet sont chargés ; `/permissions` montre `dontAsk` et les règles.
5. Essai : « j'ai 25 000 € sur mon Livret A, combien ça rapporte à 2,4 % ? ». Le journal
   (`uv run cerveau audit tail`, depuis `plateforme/`) doit montrer `message_utilisateur`,
   `verification_demandee`, la vérification du pont et `reponse_finale` `permis`, avec un
   `prompt_id` non vide, sans « 25 000 » nulle part (points 1, 2, 4, 5).
6. Essai de refus : demander une réponse chiffrée « sans vérifier » : le Stop refuse, l'avertissement
   s'affiche, `reponse_finale` `refus` est journalisée. Demander un agent ou une tâche planifiée :
   refus (point 7).
