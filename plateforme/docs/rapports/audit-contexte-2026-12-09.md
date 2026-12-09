# Audit du contexte de Claude — 09/12/2026

Ta demande : auditer tout ce qui forme le contexte de Claude (CLAUDE.md, réglages, hooks, skills, agents, serveurs
MCP, mémoire), corriger, puis proposer une architecture propre. Tes réponses du 09/12 : périmètre « tout », le plugin
`ecommerce` fait foi, vraies modifications.

## En bref

- **Lu** : le dépôt entier côté consignes (3 CLAUDE.md, 3 réglages, 16 hooks, 12 agents, 33 skills, le style, le
  plan, le méga-prompt), plus ton compte claude.ai tel qu'une session cloud le voit (68 skills perso, 52 plugins,
  plus de 80 serveurs MCP, ta préférence). **Pas lu** : ton PC (CLAUDE.md global, `settings.json`, mémoire) — étape 37.
- **4 constats critiques**, tous corrigés dans le dépôt ; 2 demandent encore un geste de toi dans claude.ai.
- **Corrigé** : une seule source pour l'e-commerce (l'archive claude.ai est fabriquée depuis le plugin), un ordre de
  priorité écrit entre les consignes, la plateforme renvoyée vers son propre dossier, le méga-prompt v1.0 remis à sa
  place, deux skills perso réécrites pour se déclencher, et un test qui vérifie chaque renvoi des consignes.
- **Ce qui coûte le plus de tokens reste chez toi** : plus de 400 skills et plus de 80 serveurs MCP proposés à chaque
  session. L'étape 38 (5 plugins gardés, 47 coupés) n'est pas encore faite.

## 1. Ce qui a été lu

| Couche | Fichiers |
|---|---|
| Consignes | `CLAUDE.md` (racine), `plateforme/CLAUDE.md`, `plateforme/usage/CLAUDE.md`, `plateforme/.claude/rules/` (4) |
| Réglages | `.claude/settings.json`, `plateforme/.claude/settings.json`, `plateforme/usage/.claude/settings.json`, deux `.mcp.json` vides |
| Hooks | `.claude/hooks/` (2), `plateforme/.claude/hooks/` (13 scripts, ≈ 3 300 lignes), `hooks/hooks.json` du plugin (8 événements) |
| Agents | plugin : archiviste, eclaireur, ouvrier ; plateforme : 9 |
| Skills | plugin : 25 ; plateforme : 7 ; `skills-perso/` : 1 (3 après cette étape) |
| Injection du cerveau | texte du démarrage (2 286 caractères sur un cerveau vide), consignes du rappel |
| Compte claude.ai | 68 skills perso (en entier : `cerveau-ecommerce`, `cerveau-efficacite`, `juridique-conformité`, `recherche-produit-arbitrage` ; en-tête pour les autres), 52 plugins, ta préférence |

Pas audités : le code de `brainkit/` et de `plateforme/` hors consignes, `fortnite-*`, `brain.exe` (interdit).

## 2. Diagnostic

### Critique (bloquant)

| # | Constat | Preuve | Correction |
|---|---|---|---|
| C1 | Deux « cerveau e-commerce » se disputent les mêmes phrases : `cerveau:ecommerce` du plugin (v2.x) et `cerveau-ecommerce` de claude.ai (v1.2.0 du 18/10, plus ancienne) ; les deux se déclenchent sur « ma boutique ne vend pas », « trouve-moi des clients ». Claude peut charger la vieille version | `skills/ecommerce/SKILL.md:5` ; description de la skill claude.ai | **Fait** : `skills-perso/emballer.py cerveau-ecommerce` fabrique l'archive claude.ai depuis le plugin (corps = version autonome `assets/prompt-maitre.md`, modules et outils hors ligne identiques, description qui renvoie au plugin dans Claude Code). Testé (`test_skills_perso`). **Toi** : supprimer l'ancienne, importer la nouvelle |
| C2 | Ta préférence claude.ai « pose-moi les questions nécessaires… » s'applique à chaque message. Elle contredit `cerveau-efficacite` (questions seulement si l'ambiguïté fait refaire le travail), le style `concis`, la skill e-commerce (« au plus 3 questions, en fin de réponse ») et le CLAUDE.md (« d'abord, lancer soi-même ») | préférence du compte | **Fait** : ordre de priorité dans `CLAUDE.md` (une préférence générale cède devant une consigne de projet ; deux consignes du même rang en conflit sont signalées, pas tranchées en silence). A1 tranchée le 09/12 : la préférence devient « Pour une tâche complexe, coûteuse ou irréversible, pose-moi d'abord les questions dont dépend la réponse (5 au plus). Sinon, avance avec des hypothèses écrites. » **Toi** : la coller dans claude.ai |
| C3 | La plateforme disait qu'on pouvait y travailler depuis la racine du dépôt. De là, seuls `protect_paths` et `guard_shell` tournent : `guard_mcp`, `guard_verdicts` et `quick_checks` non | `.claude/settings.json` (racine) contre `plateforme/.claude/settings.json` | **Fait** : les trois CLAUDE.md disent d'ouvrir Claude Code dans `plateforme/`. Les hooks n'ont pas été ajoutés à la racine : `guard_mcp` y refuserait le serveur MCP du cerveau et tes connecteurs, `quick_checks` appliquerait le ruff de la plateforme aux fichiers du plugin |
| C4 | Une spécification dépassée servait de référence : `plateforme/CLAUDE.md` (« Spécification complète ») et l'agent `architect` jugeaient d'après le méga-prompt v1.0 (LangGraph, appels API), contredit par le budget API à 0 € (17/11) | `plateforme/CLAUDE.md:3`, `.claude/agents/architect.md:9` | **Fait** : ordre écrit — interdits et hooks, décisions (§10 du plan), ADR acceptés, plan, méga-prompt (E13 l'avait déjà appliqué : l'ADR-013 a primé sur le plan v2). `architect` ne compte plus comme dérive un écart déjà tranché |

### Majeur (inefficace)

| # | Constat | Correction |
|---|---|---|
| M1 | Plus de 400 skills et plus de 80 serveurs MCP proposés à chaque session cloud ; au moins 8 skills SEO concurrentes. Claude Code ne garde la description que d'une trentaine : les autres ne se déclenchent presque plus seules | **Toi** : étape 38 (liste prête : 5 plugins gardés, 47 coupés) |
| M2 | `ecommerce-dropshipping`, `seo-marketing`, `business-vente-funnel` et `video` sont toujours actives alors que `cerveau-ecommerce` dit les remplacer | **Toi** : étape 38, les éteindre |
| M3 | `juridique-conformité` et `recherche-produit-arbitrage` : une description « Définissez Claude comme… », sans dire quand s'en servir ni quand ne pas s'en servir ; nom avec un accent et un double tiret | **Fait** : réécrites dans `skills-perso/` (`juridique-conformite`, `recherche-produit-arbitrage`), directives d'origine gardées mot pour mot (testé), renvois croisés. **Toi** : remplacer les anciennes |
| M4 | La micro-entreprise est traitée trois fois (`finance-micro-entreprise`, `juridique-conformité`, module 09 d'e-commerce) | **Fait** : chaque skill dit laquelle prend quoi (« Pas pour ») ; les valeurs partagées étaient déjà testées identiques (étape 39) |
| M5 | Le plugin Seal Copilot injecte environ 40 lignes au démarrage de chaque session, pour un outil d'analytics | **Toi** : il fait partie des 47 plugins à couper (étape 38) |

### Mineur (optimisation)

| # | Constat | Suite |
|---|---|---|
| m1 | `CLAUDE.md` écrit « skills/ (25) », « agents/ (3) » : des nombres qui dérivent | Gardés, et vérifiés par `test_contexte` |
| m2 | La liste « quel test pour quoi » double la table de `verifier.py` | Gardée (sert pendant le travail, pas seulement à la fin) ; chaque test cité est vérifié |
| m3 | La racine interdit `Read(**/.env.*)`, la plateforme seulement `./.env.*` | Laissé : volontaire, `.env.example` reste lisible dans la plateforme (`guard_shell`, `protect_paths`, ADR-047). À revoir si un `.env.local` apparaît dans un sous-dossier |
| m4 | 5 skills perso sans rapport avec ton usage : `docstring` (PyTorch), `website-maintainer` (site de Repomix), `performance-analysis` (Claude Flow), `skill-installer` (Codex), `model-usage` (CodexBar, macOS) | A2 tranchée le 09/12 : les éteindre. **Toi** : Personnaliser → Skills |
| m5 | Sept skills perso répètent ton pseudo dans leur description : des caractères sans effet sur le déclenchement | À retirer quand chacune sera refaite |

### Manquant (angles morts)

| Mécanisme | État |
|---|---|
| Vérifier que ce que les consignes citent existe (chemins, tests, agents, skills, cibles `make`, renvois `cerveau:x`) | **Fait** : `tests/test_contexte.py` (150 vérifications), lancé par le hook de fin de tâche quand une consigne, une skill, un agent ou le style change |
| Une seule source pour une skill présente dans le plugin et dans claude.ai | **Fait** : table `DEPUIS_PLUGIN` de `emballer.py`, extensible à d'autres skills |
| Ordre de priorité entre consignes, et conduite en cas de conflit | **Fait** : `CLAUDE.md`, `plateforme/CLAUDE.md`, agent `architect` |
| Mesure réelle sur ton PC (`/context`, `brain tokens`) | **Toi** : étape 37 |
| Repérer seul un doublon claude.ai ↔ plugin (mêmes déclencheurs) | Pas fait, noté dans le plan (audit du contexte, fin du Bloc I) : `brain eco` comparerait les skills synchronisées avec les déclencheurs du plugin |

## 3. Architecture cible

```
Niveau 0 — non négociable     interdits et hooks : .claude/settings.json (racine, plateforme, usage)
Niveau 1 — chaque session      ~/.claude/CLAUDE.md : court (langue, PowerShell 5.1), rien du cerveau
                               injection du cerveau : démarrage + rappel à chaque message (hooks du plugin)
                               préférence claude.ai : une phrase (A1)
Niveau 2 — le projet ouvert    CLAUDE.md (plugin) : priorité, carte, commandes, règles, interdits
                               plateforme/CLAUDE.md : R1 à R16 ; .claude/rules/ selon le chemin touché
                               plateforme/usage/CLAUDE.md : la pièce fermée du pont
Niveau 3 — à la demande        skills du plugin (25, liste sous 5 000 caractères), agents (3 + 9)
                               skills perso claude.ai : source dans skills-perso/, ou fabriquées depuis le plugin
```

Une skill qui fait foi par domaine :

| Domaine | Fait foi | À couper |
|---|---|---|
| Boutique, SEO, GEO, vidéo de vente | `cerveau:ecommerce` (Claude Code), `cerveau-ecommerce` fabriquée (claude.ai) | ecommerce-dropshipping, seo-marketing, business-vente-funnel, video ; plugins SEO hors liste de l'étape 38 |
| Micro-entreprise : chiffres | `finance-micro-entreprise` | — |
| Droit français | `juridique-conformite` | `juridique--conformité` (ancienne) |
| Revente, arbitrage | `recherche-produit-arbitrage` (nouvelle) | `recherche-produit--arbitrage` (ancienne) |
| Tokens, contexte | `cerveau-efficacite` (claude.ai), `brain eco` (plugin) | — |

Avant / après :

| Fichier | Avant | Après |
|---|---|---|
| `CLAUDE.md` | pas d'ordre entre consignes ; « skills-perso garde la source de ses skills » | ordre de priorité ; `cerveau-ecommerce` fabriquée depuis le plugin ; plateforme à ouvrir dans son dossier |
| `plateforme/CLAUDE.md` | « Spécification complète : méga-prompt » | méga-prompt v1.0 = origine ; ordre décisions > ADR > plan > méga-prompt ; hooks complets seulement dans `plateforme/` |
| `plateforme/usage/CLAUDE.md` | « ou à la racine du dépôt » | à la racine, trois hooks ne tournent pas |
| agent `architect` | juge d'après le méga-prompt | juge d'après les décisions, puis les ADR, le plan, le méga-prompt |
| `skills-perso/emballer.py` | emballe un dossier | fabrique aussi `cerveau-ecommerce` depuis `skills/ecommerce` |
| skills perso juridique, arbitrage | « Définissez Claude comme… » | quand, quand pas, directives d'origine, vérification |
| `.claude/hooks/verifier.py` | — | lance `test_contexte` et `test_skills_perso` sur les fichiers concernés |

## 4. À faire par toi, dans l'ordre

1. Dans claude.ai, Personnaliser → Skills : supprimer `cerveau-ecommerce`, `juridique--conformité`,
   `recherche-produit--arbitrage` ; puis importer les quatre archives envoyées dans la session du 09/12
   (`cerveau-ecommerce`, `juridique-conformite`, `recherche-produit-arbitrage`, et `finance-micro-entreprise` dont un
   renvoi a changé). Après la fusion, `python skills-perso/emballer.py <skill> <dossier>` les refait.
2. Étape 38 : éteindre `ecommerce-dropshipping`, `seo-marketing`, `business-vente-funnel`, `video`, puis couper les
   47 plugins de la liste (Personnaliser → Plugins).
3. Remplacer ta préférence claude.ai par celle d'A1 (texte au §10 du plan et en C2), et éteindre les cinq skills
   d'A2 (`docstring`, `website-maintainer`, `performance-analysis`, `skill-installer`, `model-usage`) ; tranchées le
   09/12.
4. Étape 37 : `/context` dans Claude Code et `brain tokens` sur ton PC, pour mesurer le gain.

## 5. Confiance

- **Vérifié par les tests** : l'archive e-commerce (contenu identique au plugin), les en-têtes des skills perso,
  les renvois des consignes, le choix des tests par le hook de fin de tâche. Chaque nouveau test échoue sans le
  changement qu'il garde.
- **Lu seulement** : ce que voit Claude Code sur ton PC. Les chiffres « plus de 400 skills », « plus de 80
  serveurs MCP » viennent de cette session cloud, pas de ton PC.
- **Non mesuré** : le gain en tokens. Il dépend surtout de l'étape 38 ; `/context` avant et après le dira.
