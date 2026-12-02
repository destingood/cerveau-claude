# ADR-076 — Vérification obligatoire des chiffres par les hooks

- Statut : proposé (plan B360 validé par l'utilisateur le 01/12/2026, avec ses décisions ; amendé le
  même jour après une revue en lecture seule : décisions A et B de l'utilisateur, sept constats ;
  amendé le 02/12/2026 après une seconde revue indépendante, section « Amendement du 02/12/2026 »)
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
- `permissions.defaultMode: "dontAsk"`, `disableBypassPermissionsMode: "disable"`,
  `blockReadsOutsideWorkingDirectories: true` ; `allow` : les outils du pont
  (`mcp__cerveau-plateforme__*`, `mcp__cerveau_plateforme__*`) seuls (les lectures du dossier
  n'ont pas besoin d'approbation) ; `deny` : `Bash`, `PowerShell`, `Edit`, `Write`,
  `NotebookEdit`, `Agent`, `Task`, `SendMessage`, `ListAgents`, `CronCreate`, `ScheduleWakeup`,
  `Monitor`, `Workflow`, `RemoteTrigger`, `REPL`, `Skill`, `WebFetch`, `WebSearch`,
  `EnterWorktree`, `PushNotification`, `SendUserFile`, `TaskCreate`, `TaskUpdate`, `TodoWrite`,
  `EnterPlanMode`, les `.env` et `secrets/` partout (`Read(//**/.env)`, `Read(//**/.env.*)`,
  `Read(//**/secrets/**)`), `~/.claude/.credentials.json` et le dossier de la clé ; tout autre
  serveur MCP tombe sous `dontAsk` et sous `guard_bridge` ;
- `crossSessionInbound: "refuse"`, `disableAllHooks: false` ;
- hooks : `protect_paths` et `guard_shell` (défense en profondeur), `guard_bridge`, `record_prompt`,
  `guard_answer` et `guard_room` (`PreCompact`, `ConfigChange`, `StopFailure`), tous par
  `${CLAUDE_PROJECT_DIR}/../.claude/hooks/…` (les scripts de la plateforme) ;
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
avertissement (décision de l'utilisateur, le script sort en 0). Mais si le hook ne peut pas
tourner (`python` absent, script introuvable) ou dépasse son délai de 30 s, le message est
bloqué : `onFailure: block` (décision C de l'utilisateur du 02/12/2026, transmise par la session
principale après la seconde revue ; avant, ces deux cas laissaient passer le message sans trace).
Documentation des hooks (https://code.claude.com/docs/en/hooks, lue le 02/12/2026) : « With
`"block"` set, a failure does what exit code 2 does on that event […] a `UserPromptSubmit`
failure blocks the prompt ». Chaque message rappelle à Claude la règle, et signale un tour
précédent sans décision `permis` du hook Stop pour son `prompt_id` (plafond des huit
continuations, interruption, erreur d'API).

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
celles de cette session. Sans poignée : `ToolError`. Avant de se lier, si deux sessions ont une
poignée inutilisée du même brouillon : `ToolError` aussi (`verification_ambigue`). Il trace avec les chiffres des messages
scellés de cette session ; un chiffre de l'utilisateur ne porte jamais une mesure et reste à part.
Un chiffre que le lecteur ne lit pas (`unread_figures` : `Loyer:850€`, `2500/mois`, `1/3`,
`EUR25000`, `③`, `Ⅻ`, un `€` seul), ou deux groupes de chiffres que rien de visible ne sépare
(`12<b></b>500`), est « illisible » et fait échouer. L'entrée de la vérification
(session, `prompt_id`, appel, poignée, empreinte du brouillon, `ok`, comptes) est scellée. Le pont
n'écrit aucune empreinte `user-figure`. `citations_utilisateur` est retiré. La date du jour est prise
à Paris.

**Lecteur de nombres** (tous les appelants) : tout espace horizontal (U+2000 à U+2006, U+3000, en
plus des espaces déjà connus) groupe les chiffres ; un groupe coupé par un retour à la ligne ou une
tabulation (« 12\n500 ») n'est ni un nombre ni deux : `trace` le refuse.

**Fin du tour** (`guard_answer`, `Stop`) : le texte du tour est **tout ce que Claude a écrit depuis
le dernier message de l'utilisateur**, lu dans le transcript (le résumé d'une compaction n'en est
pas un) ; le dernier message de Claude, entier, doit être `last_assistant_message`, et aucune ligne
`user` ne doit le suivre, sinon le transcript est en retard et le tour est refusé. S'il montre un
chiffre (tout caractère de valeur numérique, signe monétaire ou `%`, mot-nombre, chiffre romain,
lettre qui passe pour un chiffre, mot de quantité ; pas le lecteur de nombres), il faut une vérification scellée du pont, de la même session et du même `prompt_id`,
`ok`, dont le brouillon est ce texte exact. Refus aussi, quel que soit le texte : `prompt_id` absent,
`background_tasks` ou `session_crons` non vides, transcript illisible ou d'un format inconnu,
journal illisible, clé absente, verrou du journal tenu plus de cinq secondes, erreur du script.
Chaque refus : `decision: block` sur la sortie standard, code 0, raison en français,
`systemMessage`, entrée `POLICY` par l'empreinte seule.

**Journal** : chaque entrée relue (message, poignée, vérification, décision du Stop) est scellée
par la clé (domaine `journal-seal`, ajouté à la liste fermée de l'ADR-077) ; un lecteur vérifie le
hash chaîné de la ligne, le hash de son payload, puis le sceau, et ignore une entrée qui échoue. Il
trouve les lignes de sa session par le préfixe du `request_id`, sans analyser les autres.

## Amendement du 02/12/2026 (seconde revue indépendante)
Une seconde revue, en lecture seule, a trouvé de nouveaux contournements ; chacun a son test de
régression, qui échoue sans le correctif (`tests/hooks/test_hook_bridge_review2.py` et les tests
« review2 » des modules) :
1. **Texte vérifié ≠ texte affiché** : `12<b></b>500 €`, `12[](a)500`, `<!-- -->`, `&zwnj;`,
   `<br>`, `\`, un accent combinant, un caractère de contrôle ou un symbole modificatif entre deux
   groupes de chiffres s'affichent 12500 € mais se lisaient 12 et 500 €. `unread_figures` les dit
   illisibles ; le pont refuse, donc le Stop aussi.
2. **A, lectures** : la règle `allow` `Read` nue ouvrait tout le disque, `.env` compris (voir les
   citations ci-dessous). Retirée, avec `Grep` et `Glob` ; `blockReadsOutsideWorkingDirectories` ;
   règles `deny` ancrées à la racine.
3. **B, compaction** : le résumé d'une compaction automatique en plein tour, une ligne `user` avec
   `isCompactSummary` sans `isMeta`, était pris pour le message de l'utilisateur. `turn_text`
   l'ignore ; un hook `PreCompact` (`guard_room`) refuse toute compaction dans la pièce.
4. **D** : un Stop qui plante écrit maintenant `decision: block` sur la sortie standard, code 0 ;
   le verrou du journal (`flock`) est attendu cinq secondes au plus, puis refus.
5. **E** : `StopFailure` journalise un refus par le seul type de l'erreur ; `record_prompt`
   avertit quand le `prompt_id` précédent n'a pas de décision `permis`.
6. **F** : `disableAllHooks: false` ; un hook `ConfigChange` refuse une modification des réglages
   utilisateur, projet ou locaux pendant la session.
7. **G** : six outils qui affichent du texte sans approbation sont refusés.
8. **H** : le contrôle du retard compare tout le dernier message de Claude à
   `last_assistant_message`, et refuse une ligne `user` après lui.
9. **Reste du constat 5** : le Stop demande aussi une vérification pour un chiffre romain ASCII,
   une lettre qui passe pour un chiffre et un mot de quantité.
10. **Reste du constat 10** : non lié, le pont prenait la dernière poignée de main inutilisée de
    n'importe quelle session. Le lier à la session du dernier `record_prompt` qu'il voit est
    impossible : Claude Code ne donne aucun identifiant de session à un serveur MCP, et le dernier
    message du journal peut être celui d'une autre session. Choix : refuser (`ToolError`,
    `verification_ambigue`) quand deux sessions ont une poignée inutilisée du même brouillon.
11. **C, décision de l'utilisateur** : si `python` ne démarre pas, `UserPromptSubmit` et `Stop`
    échouaient sans bloquer. `record_prompt` reçoit `onFailure: block` ; le script garde sa
    sortie en 0 sur ses propres erreurs. Le Stop n'a pas d'`onFailure` (sans effet sur cet
    événement, d'après la documentation) : un `python` absent y reste un trou, signalé au message
    suivant, qui est lui-même bloqué.

Documentation relue le 02/12/2026 :
- https://code.claude.com/docs/en/permissions : « `Read` | Matches all file reads » ; « A rule
  only matches files under its anchor » ; « `Read(//**/.env)` | any `.env` anywhere on the
  filesystem » ; `dontAsk` : « File reads in your working directories and other actions that need
  no approval still run » ; « To pre-approve paths outside them too, write the bare name of each
  tool you want, such as `Edit` or `Read` ».
- https://code.claude.com/docs/en/settings-reference#permissions-blockreadsoutsideworkingdirectories :
  « Make Claude's file tools refuse reads outside your working directories in every permission
  mode, including `bypassPermissions`. Claude Code denies `Read`, `Grep`, `Glob`, and `LSP` calls
  on those paths » ; « Requires Claude Code v2.1.257 or later » ; « A `true` in any file applies,
  so a repository can turn the block on for itself but can't lift yours ».
- https://code.claude.com/docs/en/settings : `permissions.blockReadsOutsideWorkingDirectories`,
  « `true` from any scope | Honored even when a managed source sets `false` ».
- https://code.claude.com/docs/en/hooks : `PreCompact` « Exit with code 2 to block compaction » et
  « If compaction was triggered to recover from a context-limit error already returned by the
  API, the underlying error surfaces and the current request fails » ; matchers `manual`, `auto` ;
  `ConfigChange`, matchers `user_settings`, `project_settings`, `local_settings`,
  `policy_settings`, `skills`, « Blocks the configuration change from taking effect (except
  `policy_settings`) », mais « Rules and settings you save with **Yes, and don't ask again**,
  `/permissions`, or `/model`, in the session you saved them from » prennent effet sans le hook ;
  `StopFailure` « Runs instead of Stop when the turn ends due to an API error. Claude Code ignores
  the hook's output and exit code » ; Stop : « when stdout is blank and stderr contains `No such
  file` or `can't open` in any letter case, Claude Code assumes a missing script, so exit 2 is a
  non-blocking error. […] Otherwise, print `decision: "block"` JSON with a `reason` on stdout and
  exit 0 » ; `disableAllHooks` : « a `"disableAllHooks": false` in a project's
  `.claude/settings.json` overrides a `true` in your user settings. To turn hooks off for one run
  whatever the project's settings say, pass `--settings '{"disableAllHooks": true}'` ».
- https://code.claude.com/docs/en/tools-reference : `PushNotification`, `SendUserFile`,
  `TaskCreate`, `TaskUpdate`, `TodoWrite`, `EnterPlanMode`, « Permission Required » : « No ».

Ce qui reste ouvert : `--settings '{"disableAllHooks": true}'` au lancement, et une règle
ajoutée par `/permissions` dans la session, échappent au hook `ConfigChange` : ce sont des gestes
de l'utilisateur, pas de Claude.

## Conséquences
- Ce que le hook Stop garantit : dans le dossier d'usage, un tour ne se termine pas sur des chiffres
  non vérifiés sans une correction visible et une entrée au journal. Ce qu'il ne garantit pas : que
  l'utilisateur ne voie jamais le texte fautif (affiché pendant l'écriture), un tour interrompu
  (pas de Stop) ou fini sur une erreur d'API (`StopFailure`, journalisé), un tour fini par le
  plafond des huit continuations (journalisé) : les trois sont signalés au message suivant. Après
  un refus, le texte du tour contient déjà la réponse refusée : Claude doit vérifier tout le texte,
  ou le tour finit au plafond.
- **Le chemin « code que la session exécute » (ADR-077) se ferme presque entièrement** dans le
  dossier d'usage : ni commande, ni écriture, ni agent, ni lecture hors du dossier
  (`blockReadsOutsideWorkingDirectories`, depuis le 02/12 : avant, la règle `allow` `Read` nue
  ouvrait tout le disque sous `dontAsk`). Ce qui reste : une permission accordée ailleurs
  (réglages utilisateur, gérés, ou `settings.local.json` de la racine du dépôt, que Claude Code
  applique à tout le dépôt) qui rouvrirait un outil non refusé ici ; un mod installé, qui peut
  approuver sous `dontAsk` ; un autre processus du compte (une session de développement, un script)
  qui lit la clé et forge des entrées scellées. Le sceau empêche seulement la forge sans la clé.
- **Risque résiduel, sessions de développement** : `core/verification/*.py` et `core/audit/*.py`,
  que les hooks du dossier d'usage importent, ne sont pas protégés en écriture par `protect_paths`
  ni `guard_shell` ; une session de développement (dans `plateforme/` ou à la racine) peut les
  modifier, et le dossier d'usage exécute alors le code modifié. La relecture des diffs et la CI
  restent la seule barrière.
- Le pont est inutilisable sans les hooks ; hors du dossier d'usage, `verifier` répond par une
  erreur faute de poignée de main.
- Faux refus attendus : un texte retouché après la vérification, même d'un mot ; une liste
  numérotée (normalisée, « 2. » devient un nombre) ; un `[1]` de citation (un chiffre, donc une
  vérification) ; « une hausse en % » sans montant (le signe `%`) ; depuis le 02/12, sans
  vérification, un sigle de la forme d'un chiffre romain (`CLI`, `CI`, `ML`, `CDI`) et un mot de
  quantité pris dans un autre sens (« pays tiers », « en double ») ; « en euros » sans montant
  n'est pas refusé. Deux groupes de chiffres que rien de visible ne sépare (`12<br>500`) sont
  illisibles pour le pont, sauf s'il les lit comme un seul nombre (`**1**0 000`).
- Le pont ne lit ni les chiffres romains ASCII, ni les lettres qui passent pour des chiffres, ni
  les mots de quantité : le hook Stop impose qu'un tour qui en montre passe par `verifier`, mais le
  pont y répond `ok` (aucun chiffre lu). La vérification forcée laisse une trace au journal ; elle
  ne prouve pas ces valeurs.
- Limites : tout chiffre du message compte comme celui de l'utilisateur, document collé compris ; un
  message de plus de mille chiffres n'est gardé qu'en partie ; le hook Stop ne vérifie pas les
  sous-agents (refusés ici de toute façon) ; les hooks du plugin « cerveau » tournent aussi.
- Temps mesurés le 01/12/2026 (conteneur Linux) : démarrage de Python et imports ≈ 60 ms ; travail
  en processus, médianes, journal de 3 000 entrées : `record_prompt` 1,7 ms, `guard_answer` 1,6 ms,
  `guard_bridge` 1,0 ms ; 30 000 entrées : 8,4 ms, 7,6 ms, 5,0 ms (test
  `tests/hooks/test_hook_bridge_speed.py`, seuil à 75 ms). Le 02/12, après la seconde revue :
  3 000 entrées, 3,5 ms, 1,8 ms, 1,3 ms ; 30 000 entrées, 12,7 ms, 8,3 ms, 5,5 ms (`record_prompt`
  lit aussi les décisions du Stop de la session) ; `guard_room`, processus entier, démarrage
  compris : 34 à 52 ms.
- Corpus de `verifier` : 26/28 refus et 21/22 acceptations avant B360, 28/28 et 22/22 après,
  inchangés par les amendements du 01/12 et du 02/12 ; suites de l'orchestrateur (327), du comité
  (48), des évals (302) et de la recherche (33) identiques avant et après chacun.
- Hook Stop élargi le 02/12 : les 22 brouillons corrects et les 28 inventés du corpus demandaient
  déjà une vérification ; sur 1 304 lignes de prose française du dépôt sans chiffre (rapports, ADR,
  packs), 24 en demandent une de plus (1,8 %) : `CLI` 9, `CI` 4, `ML` 2, `MM` 1, « double » 3,
  « demi » 2, « moitié », « tiers », « dizaine » 1 chacun.
- Réversible : retirer les hooks du dossier d'usage rend le pont inutilisable (pas de poignée de
  main) plutôt que permissif.

## A_VERIFIER sur le PC de l'utilisateur
1. `prompt_id` présent dans les entrées `UserPromptSubmit`, `PreToolUse` et `Stop` : sans lui,
   tout est refusé ;
2. le format du transcript qu'attend `core/verification/turn_text.py` : une ligne JSON par entrée ;
   `type: "assistant"` avec `message.content` liste de blocs `{"type": "text", "text": …}` ;
   `type: "user"` pour un message (contenu texte, sans `tool_result`) et pour les résultats
   d'outils ; `isSidechain` et `isMeta` ; `isCompactSummary` sur le résumé d'une compaction ; les
   lignes d'un même message de Claude partagent `message.id` ; aucune ligne `user` (rappel `isMeta`
   compris) n'est écrite après le dernier message de Claude avant le Stop ; et le fichier rattrape
   `last_assistant_message` avant le Stop (sinon, refus répétés) ;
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
   `dontAsk` se lisent bien depuis `usage/.claude/settings.json` ;
8. lectures (2.1.257 au moins) : sans règle `allow` `Read`, `Read`, `Grep` et `Glob` lisent les
   fichiers de `usage/` sous `dontAsk` ; une lecture de `../.env`, `../secrets/…` ou
   `~/.claude/.credentials.json` est refusée ;
9. `PreCompact` refuse `/compact` et la compaction automatique ; `ConfigChange` refuse une
   modification de `usage/.claude/settings.json` en cours de session ; `StopFailure` tourne sur
   une erreur d'API avec `error` ; `disableAllHooks: false` du projet l'emporte sur un `true` des
   réglages utilisateur ;
10. `/permissions` ne signale aucune règle `deny` « matches no tool » pour `PushNotification`,
    `SendUserFile`, `TaskCreate`, `TaskUpdate`, `TodoWrite` et `EnterPlanMode` ;
11. après un tour interrompu (Échap), le message suivant affiche l'avertissement « sans que ses
    chiffres soient vérifiés (ou a été interrompue) ».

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
