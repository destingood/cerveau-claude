# ADR-082 — LangGraph mis de côté dans une branche d'archive

- Statut : accepté (décision E9 de l'utilisateur, 09/12/2026)
- Date : 2026-12-09
- Phase : plan cerveau, décision E9 ; complète ADR-069 et suspend ADR-002

## Contexte
Depuis le 17/11/2026, le budget de l'API est à 0 € (ADR-069). Le chef d'orchestre LangGraph
(ADR-002) appelle l'API à chaque nœud : il ne tourne pas. C'est Claude Code qui dirige la
plateforme, par le pont MCP. Pourtant, environ 9 000 lignes de Python servaient seulement au graphe
ou en dépendaient. Elles restaient en place, testées à chaque CI :
- le graphe et ses nœuds (`core/orchestrator/`) ;
- le comité d'investissement en sous-graphe (`core/committee/engine.py`, `cards.py`) ;
- la recherche approfondie (`core/research/`) ;
- le routeur de modèles (`core/models/router.py`) ;
- les traces Langfuse (`core/observability/`) ;
- `cerveau ask` et `cerveau eval` ;
- les suites promptfoo et leurs fixtures (`evals/promptfoo/`, `core/evals/offline.py` et
  `*_fixtures.py`).

Ce code tirait 15 paquets (langgraph, langchain-anthropic, langfuse et leurs dépendances). Il
donnait aussi à Claude Code de fausses pistes : du code et des commandes qui ne peuvent pas tourner.

## Options
1. **Laisser le code en place, inchangé** (ce que disait ADR-069). Coût : CI, dépendances,
   contexte, fausses pistes.
2. **Le supprimer, sans copie.** Écartée : elle perd le travail des phases 1 à 6.
3. **Le mettre de côté dans une branche `archive/langgraph`.** `main` ne garde que ce que d'autres
   parties lisent. Retenue par l'utilisateur (E9), avec ses quatre choix du 09/12/2026 :
   - le périmètre : l'orchestrateur et ce qui en dépend ;
   - la conservation : une branche d'archive ;
   - les évals qui rejouent le graphe sont archivées avec lui ;
   - l'autonomie reste à N0.

## Décision
Option 3, appliquée le 09/12/2026.

`archive/langgraph` pointe sur `main` au commit 2b5c511. Tout le code LangGraph y reste, avec ses
tests.

Restent sur `main` :
- **`core/answering/`**, nouveau dossier qui reprend des morceaux de l'orchestrateur, sans
  LangChain :
  - les packs, les prompts et l'état (le schéma des réponses) ;
  - les notices de licence (R14) ;
  - le rendu Markdown et JSON d'une réponse (`render.py`).

  Les évals Claude Code (ADR-074), l'apprentissage et le pont les lisent.
- **L'API web** : le bot Discord s'en sert (statut, kill switch, approbations, rapports, alertes).
- **Le compteur de coûts** (`core/models/`).
- **Le comité, en partie** : ses schémas et ses contrôles de limites.
- **Le juge des évals** : sa rubrique et son verdict.
- **Les évals** : les données (`evals/golden`, `behaviors`, `redteam`) et le banc Claude Code.

Partent :
- **Le code** :
  - le graphe ;
  - le comité en sous-graphe et l'agent `finance_committee` ;
  - la recherche approfondie et l'agent `deep_research` ;
  - le routeur ;
  - Langfuse côté Python.
- **Les commandes** :
  - `cerveau ask` ;
  - `cerveau eval`, hors ligne comme `--live` ;
  - les cibles `make eval` et `make eval-live`.
- **Les évals hors ligne** : les suites promptfoo et l'étape « Offline evals » de la CI.
- **Le reste** : les blocs `agent:` des manifestes finance et recherche, et les tests de ces
  parties.

Deux points de plus :
- `langchain-core` reste : l'adaptateur MCP (`core/mcp/adapter.py`) et le juge s'en servent.
- Tous les domaines restent à N0. Le contrôle de promotion reste aussi : sans campagne d'évals
  réelle, il refuse.

## Conséquences
- **Plus simple :**
  - 15 paquets de moins ;
  - une CI plus courte ;
  - plus de code qui ne tourne pas dans le dépôt que Claude Code lit ;
  - au total, 19 066 lignes retirées et 298 ajoutées (code et tests).
- **Rapport hebdomadaire (ADR-066) :**
  - un rapport d'évals hors ligne absent, ou plus ancien que la semaine couverte, est seulement
    signalé ;
  - il ne fait plus échouer la semaine, sinon chaque lundi échouerait, avec son alerte ;
  - un seuil manqué dans le dernier rapport la fait toujours échouer, et rétrograde.

  Validé par l'utilisateur le 09/12/2026 (B383).

  La tâche planifiée Windows ne lance plus `cerveau eval` : relancer
  `infra/windows/install-schedule.ps1` pour la mettre à jour.
- **Plus difficile :** une promotion au-delà de N0 n'a plus de campagne d'évals réelle (procédure
  live, étape 2). Un autre chemin est à décider (B382).
- **Réversible :**
  1. récupérer les chemins avec `git checkout archive/langgraph -- <chemins>` ;
  2. remettre les trois dépendances ;
  3. renommer les imports `core.answering.(packs|prompts|state|notices)` en
     `core.orchestrator.*`.
- **Laissés en place, au backlog :**
  - le profil Docker `observability` (Langfuse, ClickHouse, MinIO, Redis) (B384). Le retirer
    touche `infra/.env.example`, que Claude Code ne lit pas ;
  - les notices R14 que le pont n'applique pas encore (B385) ;
  - `langchain-core` (B386) ;
  - la configuration devenue morte : le comité, `per_deep_research` et le champ `agent:` du
    registre (B387). Celle du comité est retirée le 10/12/2026, à la demande de l'utilisateur
    (`config/committee.yaml`, `per_committee`, la fiche et les prompts du pack finance) ; le
    reste attend sa décision.
