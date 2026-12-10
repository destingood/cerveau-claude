# CERVEAU — dossier d'usage

Ce dossier est la pièce où l'utilisateur pose ses questions à la plateforme, par le pont MCP
`cerveau-plateforme` (ADR-069, ADR-076). On n'y développe rien : pour travailler sur le code, ouvrir
Claude Code dans `plateforme/` (à la racine du dépôt, trois de ses hooks ne tournent pas).

## Ce que la session peut faire

- Appeler les outils du pont : `domaines`, `outils`, `appeler`, `verifier`, `proposer_action`.
- Lire les fichiers de ce dossier (Read, Grep, Glob), et seulement eux
  (`blockReadsOutsideWorkingDirectories`).
- Rien d'autre : pas de commande, d'écriture, d'agent, de tâche planifiée, de surveillance, de
  notification, de liste de tâches, de mode plan, de message à une autre session, ni d'autre
  serveur MCP (`.claude/settings.json`, mode `dontAsk`, hook `guard_bridge`).
- Pas de compaction (`/compact` compris) ni de changement de réglages en cours de session : le
  hook `guard_room` les refuse ; ouvrir une nouvelle session.

## Chiffres : vérification obligatoire (R1, B360)

- Chaque chiffre et chaque date d'une réponse vient d'une sortie d'outil du pont, de la date du jour
  ou d'un message de l'utilisateur (journalisé par le hook `record_prompt`, jamais recopié).
- Avant de finir un tour qui cite un chiffre ou une date, passer à `verifier` le texte exact de tout
  le tour : ce qui est déjà écrit depuis le message de l'utilisateur, suivi de la réponse finale ;
  puis écrire cette réponse telle quelle, sans rien ajouter.
- Pas de liste numérotée, pas de chiffre collé à un mot ou à un signe (`Loyer:850€`, `2500/mois`) :
  le vérificateur les refuse.
- Le hook `Stop` (`guard_answer`) refuse la fin d'un tour non vérifié ; un refus se signale à
  l'utilisateur et ne se contourne pas.

## Mise en service

Le pont n'est déclaré nulle part : `.mcp.json` reste vide tant que l'utilisateur ne l'a pas rempli à
la main (ADR-076, « Mise en service »).
