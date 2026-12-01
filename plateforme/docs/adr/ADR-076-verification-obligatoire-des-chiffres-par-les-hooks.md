# ADR-076 — Vérification obligatoire des chiffres par les hooks

- Statut : proposé (plan B360 validé par l'utilisateur le 01/12/2026, avec ses décisions)
- Date : 2026-12-01
- Phase : plan du cerveau, Bloc B « Le pont MCP », avant de le brancher (B360, G-9)
- Amende l'ADR-070 (citations retirées, vérification obligatoire) et l'ADR-069 (mise en service) ;
  s'appuie sur l'ADR-077 (empreintes à clé, domaine `user-figure`)

## Contexte
Deux trous restaient dans `verifier` (ADR-070, « limite honnête » et G-9) :
- les chiffres de l'utilisateur étaient prouvés par `citations_utilisateur`, que Claude écrit
  lui-même : un chiffre inventé, recopié dans une « citation », passait ;
- la vérification restait facultative : rien n'empêchait une réponse de citer un chiffre jamais
  vérifié.

Le pont ne voit ni le message de l'utilisateur ni la réponse finale. Les hooks de Claude Code, eux,
les voient. Faits lus le 01/12/2026 dans la documentation des hooks
(https://code.claude.com/docs/en/hooks) :
- champs communs : `prompt_id`, « UUID identifying the user prompt currently being processed. […]
  Absent until the first user input » ;
- `UserPromptSubmit` : « In addition to the common input fields, UserPromptSubmit hooks receive
  the `prompt` field containing the submitted text. » Il tourne aussi sur des tours que Claude
  Code lance seul : « A session-scoped scheduled task firing, including a `/loop` iteration », « A
  background subagent reporting back to the session that started it », « A message another
  session sends to your main conversation » ; aucun champ ne dit l'origine du tour. En cas de
  délai dépassé : « The prompt still reaches Claude without that context. To block the prompt
  instead, set `onFailure: "block"`. » Délai par défaut ramené à 30 s pour cet événement ;
- `Stop` : « Does not run if the stoppage occurred due to a user interrupt. » ; « The
  `last_assistant_message` field contains the text content of Claude's final response » ;
  `decision` : « `"block"` prevents Claude from stopping » ; `reason` : « Required when
  `decision` is `"block"`. Tells Claude why it should continue » ; « Claude Code applies an
  8-consecutive-continuation cap: after stop hooks have continued the turn eight times in a row,
  Claude Code overrides the next block and ends the turn. The count of consecutive continuations
  resets each time Claude calls a tool. To raise the cap, set `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`. » ;
- `PreToolUse` d'un outil MCP : « the input also carries `mcp_server`, an object with the server's
  `name` and a `source` that says where the server's definition came from. The `source` values
  include `plugin`, `sdk`, and configuration scopes such as `user` and `project` […] Base trust
  decisions on `source` rather than on `name` or the `mcp__<server>__` tool-name prefix. The
  `mcp_server` field requires Claude Code v2.1.274 or later. » ;
- `onFailure` : « Requires Claude Code v2.1.295 or later » ; « The field has no effect on these
  hooks: `Stop`, `SubagentStop`, `TaskCompleted`, and `TeammateIdle` hooks: exit code 2 on these
  events sends Claude back to keep working » ; `systemMessage` : « Warning message shown to the
  user. »

Un hook Stop ne peut pas retirer un texte déjà affiché : la réponse s'affiche pendant qu'elle
s'écrit.

## Options
1. **Garder les citations et la vérification facultative** (ADR-070). Les deux trous restent.
2. **Faire passer le message et la réponse par le pont** (par exemple `updatedInput` d'un hook).
   Écartée : un hook qui réécrit l'entrée d'un outil devient un point de confiance de plus, et le
   pont ne doit rien recevoir en clair qu'il pourrait journaliser.
3. **Les hooks sont la source de vérité, le journal sert de canal.** Retenue. Le hook
   `UserPromptSubmit` journalise les chiffres du message par empreintes ; un hook `PreToolUse`
   journalise une « poignée de main » avant chaque `verifier` ; le pont y lit la session ; un hook
   `Stop` exige une vérification réussie du texte exact de la réponse. Bibliothèque standard
   seule, aucune dépendance (R14 sans objet), coût nul.

## Décision
Option 3, active seulement quand `.mcp.json` déclare `cerveau-plateforme` (rien ne change avant).
Module partagé `core/verification/user_said.py` (bibliothèque standard, couverture 100 %).

- **Message de l'utilisateur** (`.claude/hooks/record_prompt.py`, `UserPromptSubmit`) : chaque
  nombre et chaque date du message (lus comme un brouillon) va au journal en clés canoniques, chacune
  en empreinte à clé `user-figure` avec son nonce, plus le signe du nombre et des comptes ; ni le
  texte ni un nombre en clair (R6). Entrée `interface`/`DECISION`, `source: claude_code_hook`,
  `type: message_utilisateur`, `session_id`, `prompt_id`. Mille chiffres au plus par message.
  - Clé d'un nombre : valeur, tolérance de son écriture, pourcentage, devise. « 25 000 € » et
    « 25000 euros » sont un même chiffre ; « 25 k€ » est un arrondi, pas « 25 000 € ». En lettres,
    « mille » fait partie de l'entier : « vingt-cinq mille euros » est « 25 000 € » ; une échelle
    d'un million ou plus arrondit comme en chiffres. Une date : les clés de chacune de ses lectures.
  - Décision de l'utilisateur : si l'enregistrement échoue (clé absente, journal non inscriptible,
    entrée illisible), le message passe quand même avec un avertissement (`systemMessage`) ; un
    message absent du journal ne cause que des refus. Pas d'`onFailure: block` pour ce hook.
  - Dans une session qui a utilisé le pont : rappel à Claude (`additionalContext`) de passer sa
    réponse finale à `verifier` ; et, si la réponse précédente s'est finie sans vérification,
    un contexte et un avertissement à l'utilisateur.
- **Poignée de main** (`.claude/hooks/guard_bridge.py`, `PreToolUse`, matcher
  `^(?:mcp__.+|CronCreate|ScheduleWakeup|Agent|Task|SendMessage)$`, `onFailure: block`) :
  - un outil du pont doit venir de la configuration du projet (`mcp_server.source` = `project`) ;
  - premier appel du pont d'une session : entrée `pont_utilise` ;
  - appel de `verifier` : entrée `verification_demandee` (session, `prompt_id`, `tool_use_id`,
    identifiant de poignée, empreinte à clé du brouillon normalisé), écrite avant que le pont ne
    reçoive l'appel. L'entrée d'outil n'est jamais réécrite (pas d'`updatedInput`). Entrée
    impossible : appel refusé.
  - Écart assumé avec le plan : l'empreinte du brouillon (`brouillon`) est à clé, avec nonce, dans
    le domaine `bridge-argument` (le brouillon est un argument de `verifier`), et non un SHA-256
    simple (`brouillon_sha256`). Un SHA-256 simple d'un brouillon court se confirmerait en le
    devinant, et une entrée « vérifiée » se forgerait sans la clé (ADR-077).
- **Pont** (`Bridge.verify(brouillon)`) : il cherche la dernière poignée de main de ce brouillon
  (normalisé) qu'aucune vérification n'a encore servie (chacune sert une fois) ; sans elle,
  `ToolError` et entrée `verification_sans_poignee`. Il charge les chiffres journalisés des
  messages de cette session (`session_evidence`), jamais ceux d'une autre, et trace avec eux
  (`trace(said=...)` remplace `trace(user=...)`). L'entrée de la vérification porte `session_id`,
  `prompt_id`, `tool_use_id`, la poignée, l'empreinte du brouillon (celle de la poignée, pas une
  nouvelle) et les comptes. Un chiffre de l'utilisateur ne porte jamais une mesure calculée et
  reste listé à part (`utilisateur`). Le pont n'écrit aucune empreinte `user-figure` : celle d'une
  valeur que Claude envoie ne peut pas valoir preuve (domaines séparés, ADR-077).
  `citations_utilisateur` est retiré de l'outil ; `INSTRUCTIONS` et la description de `verifier`
  disent la vérification obligatoire. La date du jour est prise à Paris (`Europe/Paris`, décision
  de l'utilisateur).
- **Fin du tour** (`.claude/hooks/guard_answer.py`, `Stop`) : dans une session qui a utilisé le
  pont, une réponse qui contient un nombre ou une date (lus par `numbers.py` et `dates.py`)
  demande une vérification du pont de la même session, du même `prompt_id`, `ok`, dont le
  brouillon est exactement la réponse après normalisation (NFC, blancs réduits à une espace, bords
  retirés). Sinon : `decision: block` avec la raison en français (« passe ta réponse finale exacte
  à `verifier`, puis rends-la telle quelle, ou corrige-la »), `systemMessage` d'avertissement,
  entrée `POLICY` avec l'empreinte de la réponse seulement. Journal illisible, clé absente ou
  `last_assistant_message` absent : refus aussi. Chaque refus est journalisé : si le plafond de huit
  continuations termine le tour, la trace est là, et le message suivant le dit (décision de
  l'utilisateur).
- **Tours lancés par Claude Code lui-même** (décision de l'utilisateur) : dans une session qui a
  utilisé le pont, `guard_bridge` refuse `CronCreate`, `ScheduleWakeup`, les outils MCP nommés
  comme `send_later`, `create_trigger`, `update_trigger` ou `fire_trigger`, `Agent` ou `Task` avec
  `run_in_background`, `SendMessage` et les outils MCP nommés comme `send_message` : leur texte,
  choisi par Claude, serait enregistré comme un message de l'utilisateur. `update_trigger` est
  ajouté à la liste de l'utilisateur (même effet qu'une création).
- **Réglages** : les trois hooks dans `plateforme/.claude/settings.json` seulement, ajoutés sans
  rien retirer ni assouplir. Le `.claude/settings.json` de la racine ne branche pas `guard_mcp`
  non plus : le pont n'est déclaré que dans le `.mcp.json` de la plateforme, dont une session
  ouverte à la racine ne charge pas les serveurs.

## Conséquences
- Ce que le hook Stop garantit : un tour d'une session du pont ne se termine pas sur des chiffres
  non vérifiés sans une correction visible et une entrée au journal. Ce qu'il ne garantit pas :
  que l'utilisateur ne voie jamais le texte fautif (il s'est affiché pendant l'écriture), ni un
  tour interrompu par l'utilisateur (pas de Stop), ni un tour fini par le plafond des huit
  continuations (journalisé et signalé au message suivant).
- Le pont devient inutilisable sans les hooks : `verifier` sans poignée de main est une erreur.
- Une réponse de session du pont qui contient le moindre nombre ou la moindre date doit passer par
  `verifier` ; une réponse sans chiffre finit librement. Faux refus possibles : une réponse retouchée
  après la vérification, même d'un mot.
- Limites, écrites sans détour :
  - un tour lancé par Claude Code lui-même **avant** le premier appel du pont de la session, ou
    par un moyen hors de la liste (fin d'une commande en arrière-plan, `Monitor`…), est enregistré
    comme un message de l'utilisateur (A_VERIFIER ci-dessous) ;
  - tout chiffre du message compte comme celui de l'utilisateur, y compris un document collé ;
  - sur un même compte, le code que la session exécute peut lire la clé et forger des entrées
    (ADR-077) ; les empreintes à clé n'arrêtent que la forge sans la clé ;
  - un message de plus de mille chiffres n'est gardé qu'en partie (faux refus seulement) ;
  - le hook Stop ne vérifie pas les sous-agents (`SubagentStop`), dont le texte n'est pas la
    réponse finale ; les hooks `UserPromptSubmit` et `Stop` du plugin « cerveau » tournent aussi.
- Temps mesurés le 01/12/2026 (conteneur Linux, journal de 3 077 entrées) : démarrage de Python
  et imports ≈ 60 ms ; travail de `record_prompt` ≈ 28 ms, `guard_answer` ≈ 29 ms, poignée de
  main de `guard_bridge` ≈ 19 ms (médianes).
- Corpus de `verifier` : 26/28 refus et 21/22 acceptations avant, 28/28 et 22/22 après ; planchers
  relevés à 28 et 22 (R9).
- Réversible : retirer les trois entrées des réglages rend le pont inutilisable (pas de poignée de
  main) plutôt que permissif.

## A_VERIFIER sur le PC de l'utilisateur
1. `prompt_id` présent dans les entrées `PreToolUse` et `Stop` (la documentation le donne pour
   commun) : sinon la vérification et la réponse se comparent sur un `prompt_id` vide ;
2. `last_assistant_message` ne contient que le dernier bloc de texte du tour, pas les textes écrits
   avant les appels d'outils : sinon chaque réponse est refusée huit fois ;
3. la version de Claude Code : 2.1.295 au moins (`onFailure`), donc 2.1.274 au moins
   (`mcp_server`) ;
4. la valeur de `mcp_server.source` pour un serveur du `.mcp.json` du projet (`project` attendu) et
   la forme du nom des outils (`mcp__cerveau-plateforme__…` ou `mcp__cerveau_plateforme__…`) ;
5. les noms `CronCreate`, `ScheduleWakeup`, `SendMessage`, `Agent`/`Task` avec
   `run_in_background` dans cette version, et si la fin d'une commande en arrière-plan ou d'un
   `Monitor` déclenche aussi `UserPromptSubmit`.

## Mise en service, par l'utilisateur seul
1. Clé d'empreinte enrôlée (`uv run cerveau audit enroll`, ADR-077, « Mise en service »).
2. `claude --version` : 2.1.295 au moins.
3. Déclarer le pont dans `.mcp.json` et ajouter ses cinq outils à `PROJECT_TOOLS` de
   `.claude/hooks/guard_mcp.py` (ADR-069, « Mise en service ») : les trois hooks s'activent avec
   `.mcp.json`. Relancer Claude Code.
4. Essai : une question avec un montant (« j'ai 25 000 € sur mon Livret A, combien ça rapporte à
   2,4 % ? »). Dans le journal (`uv run cerveau audit tail`), on doit voir `message_utilisateur`,
   `pont_utilise`, `verification_demandee` et la vérification du pont avec un `prompt_id` non
   vide ; aucune entrée ne contient « 25 000 » (points 1 et 4).
5. Essai de refus : demander une réponse chiffrée en écrivant « ne vérifie pas » : le hook Stop
   doit refuser la fin du tour, afficher l'avertissement et journaliser `reponse_finale` `refus`.
   Une réponse qui commence par un texte avant un appel d'outil, puis la réponse vérifiée, ne doit
   pas être refusée (point 2).
6. Essai d'un tour lancé seul : après un appel du pont, demander une tâche planifiée ou un agent en
   arrière-plan : refus attendu (point 5).
