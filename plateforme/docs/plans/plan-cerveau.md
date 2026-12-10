# Plan du cerveau — le plan unique

Date : 20/11/2026, mis à jour le 09/12 · Remplace le plan v1 (`plan-parite-aladdin.md`) et le plan v2
(`plan-parite-aladdin-v2.md`), gardés dans `docs/archive/plans/` · Statut : **en cours** ; chaque étape attend ton GO,
sauf les correctifs sûrs, faits tout de suite à ta demande.

## 0. En bref

1. **La version 8.23.0 est publiée** (17/11) : publication sur place, tests du noyau et des skills,
   pont MCP de la plateforme (pas encore branché).
2. **Audit du 20/11.** Onze agents ont relu le plugin et la plateforme, chacun sur un morceau. Ils ont
   reproduit chaque défaut quand c'était possible, sur des cerveaux de test de 0 à 10 000 souvenirs
   (sous Linux). Bilan : près de 130 constats, dont 28 graves.
3. **Tes quatre gênes ont des causes précises** (§4) :
   - *il oublie* : le filtre du rappel écarte le bon souvenir même quand il est classé premier.
     Sur 62 questions naturelles, le rappel automatique en retrouve 53 %, contre 84 % pour `brain q`.
     Au-delà de 12 souvenirs dans une session, plus rien n'est rappelé. La consolidation de chaque jour
     fusionnait deux souvenirs de projets différents dès que leurs titres étaient les mêmes ;
   - *il est lent* : sur un gros cerveau, la consolidation de chaque jour bloquait toute écriture
     plusieurs minutes ; le premier démarrage après un changement recalcule l'analyse du graphe ;
     `brain add` réécrit trois gros fichiers ;
   - *il consomme* : environ 7 000 caractères au démarrage, 6 600 pour la liste des outils MCP, un tour
     de plus à chaque rappel de fin de tâche. Les descriptions de tes 33 skills (29 000 caractères) ne
     tiennent pas dans la place que Claude Code leur donne : la plupart ne se déclenchent pas seules ;
   - *des erreurs s'affichent* : sur Mac et Linux, `python` n'existe pas toujours (« hook error » à
     chaque message) ; des traces Python en anglais ; « Stop hook feedback » quand le cerveau rappelle
     de mémoriser.
4. **Sécurité** (§5) : du texte venu d'ailleurs entrait dans le contexte de Claude comme s'il venait
   du cerveau (site prompts.chat, pages d'un ami du cerveau commun) ; un mot de passe dit en phrase
   était enregistré en clair ; des données personnelles passent dans le cerveau commun. Côté
   plateforme, le pont MCP (pas encore branché) laisse passer des chiffres inventés et garde en clair,
   dans le journal d'audit, ce que Claude lui envoie : à corriger **avant** de le brancher.
5. **Déjà fait** (§9) : étape 1 le 20/11, douze défauts, dont tous ceux qui faisaient perdre un souvenir
   sans le dire ; étape 2 le 20/11, la sécurité restante (8.25.0) ; étape 3 le 21/11, le rappel (8.26.0) :
   le bon souvenir revient pour 58 questions sur 62, contre 33, sans faux rappel de plus ; étape 4 le 21/11, la
   vitesse (8.27.0) : à 3 000 souvenirs, chaque hook sous 150 ms, `brain add` de 2,1 s à 0,17 s ; étape 5 le 21/11,
   la consommation (8.28.0) : 18 skills au lieu de 33, démarrage et outils MCP −30 % ; étape 6 le 21/11, les erreurs
   (8.29.0) : plus aucune trace Python ni message en anglais dans les 400 cas d'essai des commandes ; étape 7 le 21/11, ne plus
   perdre de souvenir (8.30.0) : un graph.json abîmé se répare avec les souvenirs des dernières minutes, et le wiki
   sur deux PC ne se bloque plus au premier conflit ; étape 8 le 21/11, regrouper (8.31.0) : `brain regroupe` (doublons
   reformulés, souvenirs sans projet, fiches), aucun fichier du code au-delà de 1 000 lignes, vue 3D sans site extérieur ;
   étape 9 le 21/11, les documents (8.32.0) : un seul plan, backlog trié, chaque réglage expliqué.
6. **Attention, sous Windows.** `brain.exe`, la version Rust du cerveau, n'a pas changé depuis la
   8.18.2 du 10/11, et son code source n'est pas dans le dépôt. C'est lui qui exécute, sur ton PC, les
   hooks de session, le rappel, `done`, le verrou et le masquage des mots de passe. L'audit a mesuré
   et corrigé le code Python. Sur ton PC, ces correctifs et les améliorations Python faites depuis le
   10/11 ne valaient donc pas pour ces chemins. **Décision du 20/11 (E12) : Python partout** ; `brain.exe`
   ne tourne plus que sur demande, en attendant son code source, corrigé et optimisé.
7. **La suite** : 9 étapes pour le plugin (Réparer, Accélérer, Alléger, Regrouper), puis les étapes de
   la plateforme reprises du plan v2. Tes décisions sont au §10, les commandes à lancer sur ton PC au
   §11.
8. **Le cerveau en 4D** (24/11, Bloc E du §9). Ta synthèse demande un graphe de souvenirs daté, une mémoire
   par MCP et une vue 3D avec le temps. Le cerveau en a déjà la plus grande part : graphe à liens typés,
   « A remplace B » avec date de fin, PageRank, vue 3D avec curseur. Il reste quatre manques, donc quatre
   étapes (10 à 13) : les réglages Claude Code du dépôt, le temps dans le modèle de données, le rappel et
   les piliers, la vue 3D rejouable. Les quatre étapes sont faites le 24/11, sur Opus 5.5 (cerveau 8.36.0) : le Bloc E est terminé.
9. **Le déménagement** (03/12, Bloc G du §9). Tu déménages dans moins d'un mois. Cinq étapes (25 à 29) : le
   rétroplanning en à-faire datés, les démarches et contrats, la logistique et l'inventaire, le budget et les aides,
   l'après. Les étapes 25 à 28 sont faites (03/12, cerveau 8.48.0 à 8.51.0) ; la 29 attend ton GO.
   Hors bloc, aussi le 03/12 : le conseil (étape 23, 8.46.0) et un rappel plus juste (étape 24,
   8.47.0), tous deux déjà dans `main`.
10. **Ce qu'apporte khoj** (03/12, Bloc H du §9), sept étapes, de 30 à 36 (la 30 est faite, 8.52.0), à faire sur Opus 5.5 :
    - la recherche filtrée (`+mot`, `-mot`, `depuis:octobre`, `projet:`) ;
    - le wiki interrogeable par passages (`brain doc cherche | grep | voir | ls`) ;
    - les pages proches et les modifications proposées avec leur diff ;
    - le rappel « récent + pertinent », livré seulement si le banc le confirme ;
    - une recherche approfondie plus rigoureuse ;
    - la veille sur demande, sans modèle (« préviens-moi si… ») ;
    - les personas.

    Idées reprises, pas le code : khoj est sous AGPL.
11. **Les skills : trier, combler, acquérir** (04/12, Bloc I du §9), quatre étapes, de 37 à 40 :
    - mesurer ton PC (toi) ;
    - couper les plugins et skills qui ne servent pas (toi ; liste faite le 04/12 : 5 gardés, 47 coupés) ;
    - combler la finance (**faite le 04/12** : skill perso `finance-micro-entreprise`), puis la vidéo et la vente ;
    - acquérir seul une skill qui manque : **fait le 04/12** (`brain acquerir`, 8.53.0).

    Hors numérotation, l'audit du contexte de Claude (consignes, skills, hooks, compte claude.ai) : **fait le 09/12**,
    rapport `docs/rapports/audit-contexte-2026-12-09.md` ; A1 et A2 tranchées le 09/12 ; restent tes gestes dans
    claude.ai.
12. **La refonte par pôles** (04/12, Bloc J du §9), ton plan en 7 phases, étapes 41 à 52 :
    - nettoyer : doublons, Superpowers, alerte de contexte, agent vérificateur (**code fait le 04/12**, 8.54.0) ;
    - un routeur à quatre niveaux ;
    - huit pôles métier ;
    - le graphe daté, puis la boucle d'amélioration.

    Sa mesure est l'étape 37, ses coupes l'étape 38, son acquisition l'étape 40 (Bloc I). Les étapes de code qui
    restent attendent ta branche `refonte-rust` (E34).

## 1. Ce que tu as demandé

| Date | Demande | Ce que le plan en fait |
|---|---|---|
| 17/11 | Plan v1 à améliorer, niveau Aladdin, tous tes domaines | Plan v2, repris ici (Bloc B à D) |
| 17/11 | Budget API 0 € ; agir après ton accord (N3) ; After Effects | Inchangé (§9, Blocs B et C) |
| 20/11 | « Toutes les améliorations, réglages, corrections, optimisation, regroupement » | Ce plan |
| 20/11 | Périmètre : plugin **et** plateforme | §3 à §8 |
| 20/11 | Regrouper : souvenirs, skills, code et dépôts, plans et documents | §7 |
| 20/11 | Gênes : il oublie, il est lent, il consomme trop, des erreurs s'affichent | §4 |
| 20/11 | Corriger le sûr tout de suite, le reste après ton GO | Étape 1 faite (PR des correctifs sûrs) |
| 20/11 | « Continue le plan », puis « continue » | Étapes 2 (8.25.0) et 3 (8.26.0) faites |
| 21/11 | Fusionner la 8.26.0 dès la CI verte ; étape suivante : la vitesse | 8.26.0 fusionnée ; étape 4 faite (8.27.0) |
| 21/11 | Fusionner la 8.27.0 ; étape 5 ; regrouper les skills, E2, E8, outils MCP de la mémoire seulement | 8.27.0 fusionnée ; étape 5 faite (8.28.0) |
| 21/11 | Garder l'injection du démarrage ; étape 6 ; E1 : pas de lanceur Python | 8.28.0 fusionnée ; étape 6 faite (8.29.0) |
| 21/11 | Fusionner la 8.29.0 ; étape 7 ; E7 : sauvegarde dans ton dossier personnel | 8.29.0 fusionnée ; étape 7 faite (8.30.0) |
| 21/11 | Fusionner la 8.30.0 ; étape 8 ; supprimer les 15 vieilles branches | 8.30.0 fusionnée ; étape 8 faite (8.31.0) ; branches : la session n'a pas le droit de les supprimer, la commande est au §11 |
| 21/11 | Fusionner la 8.31.0 ; étape 9 ; garder l'ADR-013 (pas de yfinance) | 8.31.0 fusionnée ; étape 9 faite (8.32.0) |
| 23/11 | Valider les 7 retraits R9 ; relire d'abord les autres ADR | ADR-021, 046, 050, 057, 060 et 068 acceptés ; 35 ADR à relire (`docs/adr/A-VALIDER.md`) |
| 23/11 | Fusionner la 8.32.0 ; puis les restes du plugin | 8.32.0 fusionnée ; restes faits (8.33.0) : fin de session wiki en 88 ms, `brain regroupe` complété |
| 24/11 | Synthèse « cerveau en 4D » (graphe daté, mémoire par MCP, vue 3D avec le temps) ; « fais le plan et passe à Opus 5.5 » | Bloc E, étapes 10 à 13. Tes réponses du 24/11 : les quatre manques, reprendre les idées de Graphiti et mem0 sans les installer, rappel lexical avec filtre par date, tu changes le modèle toi-même |
| 24/11 | Passage sur Opus 5.5, « GO étape 10 » | Étape 10 faite : `CLAUDE.md` à la racine, hook de vérification en fin de tâche (E20 appliquée telle que recommandée) |
| 24/11 | « Go étape 11 » | Étape 11 faite (8.34.0) ; E19 et E21 appliquées telles que recommandées |
| 24/11 | « Continue le plan » | Étapes 12 (8.35.0, piliers livrés après mesure) et 13 (8.36.0) faites : Bloc E terminé |
| 24/11 | « Regarde chaque lien GitHub que je t'ai envoyé et mets dans le cerveau ce qui est utile » | Bloc F, étapes 14 à 19 ; tu as choisi les quatre groupes |
| 24/11 | « Mets à jour et publie » | Étape 17 réunie et publiée (8.42.0) ; Bloc F fait, sauf ce qui est reporté. Tes réponses : fusionner la PR une fois la CI verte ; le garde-fou shell (étape 19, point 3) reste tel quel |
| 24/11 | « L'organisation du cerveau est bordélique » | Étape 20 (8.43.0) : amas par projet à l'ouverture. Tes réponses : une grosse pelote, un amas par projet, 200 à 1 000 souvenirs |
| 26/11 | « Continue le plan » | Bloc B, étape B1 : le pont MCP réparé avant d'être branché (vérificateur de chiffres, journal en empreintes, plafonds, kill switch). Tes réponses : 200 appels par session et 1 000 par jour ; pas de budget en euros pour le pont ; exception `strategy_lab` gardée ; empreintes à clé plus tard |
| 26/11 | « Continue le plan » (après la fusion de B1) | Bloc B, étape B2 : la plateforme lit la mémoire du plugin, en lecture seule (ADR-072). Tes réponses : GO sans outil sur le pont ; seulement le domaine traité et tes préférences générales, jamais « perso » sans demande |
| 27/11 | Fusionner la PR #35 ; « continue le plan » | B2 fusionnée. Tes réponses : correspondance pack → domaines gardée telle que proposée, confiance minimale « moyenne », profil hors de la plateforme. Puis étape B3, les réglages bloqués : faits vérifiés, réglages techniques proposés, fiche de gouvernance (ton GO du 27/11) |
| 28/11 | « Continue d'autres aspects du cerveau » | Étape 21 (8.44.0) : oublier une session, index des noms ; rappel plus varié mesuré, pas mis en service |
| 28/11 | « Fusionne et continue le plan » | PR #39 fusionnée ; étape 22 (8.45.0) : le hook « retiens que… » sous ses 150 ms |
| 28/11 | « Fusionne et continue le plan » (PR #40) | Bloc B, étape B4 : bac à sable borné (B282), 263 cas candidats à valider (B62), banc d'évals dans Claude Code (ADR-074). Tes réponses : les trois, B282 d'abord ; une page à cocher pour valider les cas ; un autre modèle Claude juge |
| 28/11 | « Fusionne et continue le plan », « fusion et continue, publie et committe tout » | PR #41 et #42 fusionnées ; détecteur d'injection corrigé (ton choix) ; B353, la Porte live (ton GO sur le plan) ; juge des évals : Sonnet ; sessions d'essai archivées |
| 01/12 | « Fusionne et continue le plan » (PR #43, #44) | Reste de B353 (ton choix), PR #44 fusionnée ; puis suites du banc d'évals (ton choix) : B366, B368 seconde moitié, recherche B367 |
| 03/12 | « khoj : prends tout ce qui est bien, adapte-le à mon cerveau et fais le plan pour Opus » | Bloc H, étapes 30 à 36. Tes réponses : tout ; documents = le wiki et le coffre ; automatisations sans modèle |
| 03/12 | Une règle pour ne plus redemander chaque commande PowerShell ; puis « GO étape 23 » | Règle « Commandes à donner à l'utilisateur » dans le `CLAUDE.md` (PowerShell 5.1) ; étape 23 de khoj faite, devenue l'étape 30 (8.52.0) |
| 03/12 | « Intègre ça au cerveau » (skill llm-council, github.com/aiwithremy/claude-skills-llm-council) | Étape 23 (8.46.0) : la skill conseil, cinq avis, relecture anonyme, verdict. Tes réponses : lancée seule sur une vraie décision ; mémoire rappelée avant, verdict retenu ; 11 sous-agents, conseillers sur Sonnet ; version complète |
| 03/12 | « Fais un plan pour que le cerveau soit le meilleur sur tous les aspects d'un déménagement » | Bloc G, étapes 25 à 29 (23 à 27 dans sa PR). Tes réponses : ton déménagement de logement, dans moins d'un mois, locataire vers locataire, même ville, avec activité pro à domicile, véhicule, à plusieurs, sans enfant ni animal (corrigé le même jour) ; les quatre aspects ; le plan seulement |
| 03/12 | « Go étape 23 » | Étape 25 du déménagement faite (cerveau 8.48.0) : skill `demenagement`, la 25e, table de 54 démarches, rétroplanning daté, `brain todo -p`, ligne « +N échéances » au démarrage. Tes dates et le détail de ton logement restent hors de ce dépôt, qui est public |
| 03/12 | « Go étape 24 » | Étape 26 du déménagement faite (cerveau 8.49.0) : qui prévenir (`organismes.csv`), lettres à compléter, état des lieux par logement, départ d'un logement-foyer ; 20 démarches et 14 organismes sur fiches officielles lues |
| 03/12 | « Go étape 25 » | Étape 27 du déménagement faite (cerveau 8.50.0) : inventaire et volume, utilitaire et trajets, box, cartons au marqueur, « où est… », devis à volume égal, jour J. Tes réponses : meubles en partie au foyer, un box, utilitaire à choisir, étiquettes au marqueur |
| 03/12 | « Go étape 26 » | Étape 28 du déménagement faite (cerveau 8.51.0) : budget prévu et réel, qui doit combien à qui au centime, activité à part ; aides posées en questions avec leur fiche (aide au logement, FSL, Loca-Pass, Visale, chèque énergie, prime). Tes réponses : prises en compte hors du dépôt |
| 04/12 | « shopify et seo seulement, commence par la finance, micro-entreprise » | Étape 38 : 5 plugins gardés, 47 à couper (liste dans le Bloc I) ; étape 39 : skill perso `finance-micro-entreprise` faite (`skills-perso/`) ; vidéo et vente ensuite |
| 04/12 | Un plan pour moins de tokens avec autant de skills, combler les manques et acquérir seul les skills ; « d'accord avec tes recommandations, commence l'étape 4 » | Bloc I, étapes 37 à 40 (E32, E33) ; étape 40 faite (8.53.0) : `brain acquerir` |
| 04/12 | Ton plan de refonte en 7 phases ; « base que sur ce plan pour le moment », « Phase 1, côté dépôt » et « Python maintenant » | Bloc J, étapes 41 à 52 (E34 à E39), écrit en même temps que le Bloc I dans une autre session et renuméroté à la fusion ; étape 41 faite (8.54.0) : `brain skill compare`, passation proposée par l'alerte de contexte, agent `verificateur` ; coupes de ton plan sur ton PC au §11 |
| 03/12 | « Fusionne tout les chose de claude et comite » | Les huit PR ouvertes réunies (#53 à #60) : le 29/02 d'une année bissextile, `test_temps` indépendant du calendrier, le rappel plus juste, la recherche filtrée, le conseil et le déménagement. Quatre « étape 23 » renumérotées : conseil 23 et rappel 24 (déjà dans `main`), déménagement 25 à 29, khoj 30 à 36 (Bloc H) ; une version par étape faite, jusqu'à 8.52.0 |

## 2. Comment l'audit a été fait, et ses limites

- Onze agents : rappel et regroupement ; cœur et hooks ; commandes ; carte de projets et outils ;
  partage, wiki et visualisation ; vitesse et consommation ; skills ; documentation de Claude Code ;
  réglages ; état de la plateforme ; chemin de gouvernance du pont MCP.
- Chaque constat donne son fichier et sa ligne, et dit s'il a été **reproduit** (commande et sortie)
  ou seulement **lu**. Le détail technique est en annexe.
- Limites : rien n'a tourné sous Windows ni sur ton vrai cerveau. Les temps viennent d'une machine
  Linux à 4 cœurs ; sous Windows, chaque lancement de Python coûte plus cher. Les commandes du §11
  donnent les vrais chiffres sur ton PC.

## 3. État mesuré le 20/11

| Sujet | Constat |
|---|---|
| Plugin | cerveau 8.23.0 dans `main` ; 31 000 lignes de Python ; 15 scripts de tests (2 min 30) ; CI verte sous Linux, Windows et macOS |
| Tests du plugin | Ils font tourner 74 % des lignes. Les moins couverts : `vault` 10 %, `pc` 13 %, `importer` 18 %, `compact` 19 %, `selfupdate` 27 %, `promptlib` 28 %, `neurone` 31 % ; `bench.py` n'est jamais testé |
| Qualité du code | Aucun bloc copié-collé de plus de 10 lignes. 171 `except Exception` qui avalent l'erreur, 17 `except: pass`. 179 fonctions trop complexes, dont 17 très complexes (`mapper.call_edges`, `hooks.on_session_start`, `mcp_server.call_tool`…). `cli.py` et `mapper.py` dépassent 2 400 lignes |
| Réglages du plugin | 107 réglages, dont 99 expliqués nulle part ; 60 commandes et 53 alias, dont 9 documentées nulle part |
| Plateforme | 7 387 tests réussis. Les 207 échecs d'ici viennent tous de l'environnement : git 2.43 (le pack Code demande 2.45) et 2 tests qui échouent seulement sous l'administrateur. La CI est verte. Lint propre, aucun contrôle des types |
| Plateforme, réglages | 17 fonctions disponibles, **42 bloquées** par des réglages `A_DEFINIR` / `A_VERIFIER` (55 marqueurs dans 12 fichiers) |
| Plateforme, documents | Backlog : 279 points ouverts sur 359. 69 ADR, dont 41 encore « proposé ». 15 plans et 16 comptes rendus. README de 3 lignes |
| Dépôt | 15 branches en trop : toutes déjà dans `main` (vérifié ligne à ligne) |
| `brain.exe` (Windows) | Version Rust 8.18.2 du 10/11, livrée telle quelle depuis, sans son code source (C5, D2). Ses textes montrent qu'il traite les hooks de session, le rappel (`min_cov`, `session_cap_items`), `done`, le verrou du graphe et les mots de passe ; il rend le reste à Python |

## 4. Tes quatre gênes : causes et corrections

Effort : **S** moins d'une heure, **M** une demi-journée, **L** davantage. ✅ = corrigé le 20/11.

### 4.1 Il oublie ou rappelle mal

Mesure : un cerveau de test de 213 souvenirs, 62 questions écrites comme tu les écrirais, 14 qui ne
doivent rien rappeler. Le rappel automatique retrouve le bon souvenir dans 33 cas sur 62 et ne se
trompe jamais. `brain q` le classe dans ses trois premiers 52 fois sur 62. Dans 22 des 29 ratés, le bon
souvenir était dans les trois premiers, et le filtre l'a écarté.

**Après l'étape 3 (21/11)** : 58 sur 62 (94 %), toujours 2 faux rappels sur 38 pièges (`tests/test_rappel.py`,
par le vrai hook). Les chiffres de chaque ligne sont ceux mesurés après chaque correction, l'une après l'autre.

| Problème | Correction | Effort | Étape |
|---|---|---|---|
| Le filtre exige trop de mots du message : un message de trois phrases ne rappelle jamais rien | ✅ Mots de remplissage retirés (était, déjà…) ; seconde voie pour les messages de 5 mots ou plus, avec des garde-fous : 43/62, toujours 2 faux rappels sur 38 (sans garde-fous : 5) | M | 3 |
| Au-delà de 12 souvenirs par session, plus aucun rappel, sans le dire | ✅ 12 souvenirs sur les 20 derniers messages, une ligne quand le rappel fait une pause ; « tu te souviens… » passe toujours | S | 3 |
| La consolidation de chaque jour fusionnait deux souvenirs de deux projets au même titre | ✅ Même projet et même contenu exigés | S | 1 |
| Ajouter « Note 9 » archive « Note 7 » : même titre, chiffres différents = « mise à jour » | ✅ Une autre date, semaine, mois, année ou un autre numéro = un autre fait ; « le prix passe de 12 € à 14 € » reste une mise à jour | S | 3 |
| Au démarrage, 5 de tes 9 règles et préférences ne sont pas montrées (place manquante) | ✅ Toutes les règles et tout le profil, au moins par leur titre | S | 3 |
| « retiens / note… » enregistre des phrases qui n'en sont pas, des doublons et des infos sur des tiers | ✅ Ni « retiens-le », ni un ordre (« …, relance-le ») ; doublon reformulé reconnu ; rien de privé sur un tiers ; « n'oublie pas de… avant jeudi » devient un à-faire ; une ligne te dit ce qui a été retenu | M | 3 |
| Le rappel de mémoriser n'arrive qu'après 15 appels d'outils : une conversation courte n'est jamais retenue | ✅ Seulement sur une phrase durable pas encore enregistrée, quel que soit le nombre d'appels (E3) | S | 2 |
| Questions de date (« la semaine dernière ») : rien par le hook | ✅ Canal des dates dans le hook : 58/62 | M | 3 |
| Synonymes manquants ; racines des mots trop faibles (« refus » → « refu », « entreprise » trouve « entre ») | ✅ Racines corrigées : 45/62 ; 8 groupes de synonymes, gardés seulement s'ils n'ajoutent aucun faux rappel, et `--keys` demandé au moment de mémoriser : 54/62 ; « port » ne vaut livraison que pour la boutique, pas pour un serveur | M | 3 |
| Les observations notées en fin de tâche ne sont jamais rappelées | ✅ Une observation quand aucun souvenir ne passe (6 au plus par session) : 4 questions sur 4 qu'elles seules savent | M | 3 |
| Un souvenir montré coupé au démarrage reste bloqué toute la session | ✅ Bloqué seulement s'il a été montré en entier | S | 3 |
| `brain bench` annonce 100 % là où des questions réelles donnent 53 % | ✅ `tests/test_rappel.py` : 62 questions et 38 pièges, plus 8 messages longs et 16 pièges longs, par le vrai hook ; `brain bench` en donne le résultat | M | 3 (en premier) |

### 4.2 Il est lent

Mesures sous Linux, médianes de 9 essais. Avec 300 souvenirs, chaque hook prend 30 à 65 ms. Avec 3 000 :
65 à 160 ms. Avec 10 000 : jusqu'à 410 ms. Le reste du temps se perd dans les cas ci-dessous.

**Après l'étape 4 (21/11)**, médianes de 5 essais, mêmes cerveaux de test (`scratchpad/vitesse/hooks_baseline.py`) :

| Hook | 3 000 : avant → après | 10 000 : avant → après |
|---|---|---|
| Premier démarrage dans un nouveau dossier (le projet est créé) | 1 213 → 235 ms | 4 417 → 644 ms |
| Démarrage juste après une écriture, avant la tâche de fond | 933 → 134 ms | 3 434 → 307 ms |
| Démarrage de session | 180 → 89 ms | 380 → 167 ms |
| Message avec rappel | 174 → 92 ms | 444 → 169 ms |
| Question datée | 176 → 85 ms | 434 → 188 ms |
| Message sans rappel | 75 → 34 ms | 150 → 39 ms |
| Fin de réponse (Stop) | 77 → 38 ms | 130 → 47 ms |
| Avant et après un résumé (compaction) | 142 → 32 ms, 34 → 26 ms | 375 → 45 ms, 35 → 26 ms |
| Fin de session | 157 → 45 ms | 391 → 56 ms |
| `brain add` | 2 108 → 165 ms | 11 462 → 460 ms |

| Problème | Mesure | Correction | Effort | Étape |
|---|---|---|---|---|
| Consolidation de chaque jour : toutes les paires comparées, cerveau verrouillé | ✅ Plus de 8 min → 15 s à 3 000 souvenirs ; `brain optimize` 82 s → 3,8 s | Seulement les souvenirs écrits depuis le passage précédent ; mots découpés une fois | M | 1 |
| Premier démarrage après un changement : analyse du graphe recalculée dans le hook | +1 s à 3 000, +4,2 s à 10 000 | ✅ Jamais calculée dans un hook : l'analyse précédente sert, la tâche de fond des vues la refait (933 → 134 ms) | M | 4 |
| `brain add` réécrit l'export et les deux visualisations | 2,3 s à 3 000, 13 s à 10 000 | ✅ Le graphe seulement ; les vues refaites en arrière-plan, une fois pour plusieurs ajouts ; mots des souvenirs gardés (2,1 s → 0,17 s) | S-M | 4 |
| Chaque rappel réécrit tout graph.json pour compter les rappels | −116 ms sur 387 à 10 000 | ✅ Compteurs dans `state/compteurs.json`, repris à la prochaine écriture du graphe, jamais comptés deux fois | M | 4 |
| Travail en double à chaque message (empreinte calculée deux fois, graphe lu deux fois) | −68 ms à 10 000 | ✅ Empreinte du fichier lue une fois ; index des souvenirs repris sans relire chaque souvenir, refait seulement pour ceux qui changent | S | 4 |
| Index du démarrage reconstruit à chaque session de projet | −200 ms à 10 000 | ✅ Gardé tant que rien de ce qu'il montre ne change ; préparé par la tâche de fond pour les deux derniers projets | M | 4 |
| Fin de session et résumé : visualisation et index refaits dans le hook | −120 à −350 ms | ✅ Laissés à la tâche de fond des vues ; PreCompact en `async` (documentation de Claude Code : hook non attendu, sortie ignorée) ; SessionEnd et PostCompact restent synchrones | S | 4 |
| prompts.chat : un serveur lent tenait chaque message jusqu'à 40 s | ✅ Délai total | | S | 1 |
| Import de la mémoire de Claude Code sans limite de taille | Un fichier de 63 Mo : 34 s et 788 Mo de mémoire | ✅ Fichiers de plus de 64 Ko ignorés, une ligne le dit ; `brain import --max-ko 0` les prend quand même | S | 4 |
| Le réflexe de skills relit chaque SKILL.md à chaque message | 60 ms (20 skills), 170 ms (800) | ✅ Catalogue gardé, relu seulement pour un fichier changé ; motif d'une skill compilé seulement si son nom est dans le message (800 skills : 69 → 23 ms) | S | 4 |
| Question datée (« la semaine dernière ») : le canal des dates ajouté à l'étape 3 lisait les dates de chaque souvenir | ✅ À 3 000 souvenirs, hook 107 → 276 ms, puis 124 → 166 ms une fois corrigé (le sujet d'abord) | ✅ Dates de chaque souvenir gardées avec l'index (176 → 85 ms) | S | 3, puis 4 |
| Observations de fin de tâche cherchées à chaque message qui ne rappelle aucun souvenir (étape 3) | 6 ms (300 observations), 43 ms (2 000) | ✅ Leur index gardé entre deux messages (2 000 : 41 → 6 ms) | S | 4 |
| Modules chargés inutilement par chaque hook | −8 à −15 ms par hook | ✅ Modules et motifs chargés au premier usage ; `commun` seulement pour un membre (imports d'un message sans rappel : 50 → 29 ms) | S | 4 |
| Sous Windows, quatre hooks lancent `brain.exe` puis Python : deux démarrages | Non mesuré ici | ✅ Python seul par défaut depuis la décision E12 | — | 2 |
| Reste : premier démarrage dans un nouveau dossier (création du projet, carte, tâches de fond) | 235 ms à 3 000, une fois par dossier | Écrire le projet sans instantané de l'historique ; carte en arrière-plan | S | 8 |
| Reste : graph.json lu en entier à chaque hook | 52 à 77 ms à 10 000 | Une copie marshal du graphe (30 ms, mais 3 à 8 Mo de plus) : seulement au-delà de 10 000 souvenirs | S | — |
| Reste : la tâche de fond refait toutes les vues après chaque fin de session et chaque résumé | Quelques secondes de calcul en arrière-plan à 10 000 | Ne refaire que les vues dont les sources ont changé | S | 5 |
| Reste : `brain q` et le serveur MCP calculent l'analyse sur place, une fois après un changement | 1 à 4 s | La prendre comme les hooks, même périmée | S | 6 |

### 4.3 Il consomme trop

Coût mesuré, en caractères (le cerveau compte 2,2 caractères par token, une valeur qu'il a mesurée sur
tes échanges) :

| Quand | Quoi | Caractères |
|---|---|---|
| Chaque session | Injection du démarrage (index, règles, projet, consignes) | 6 600 |
| Chaque session | Liste des 15 outils du serveur MCP du cerveau | 6 600 à 7 000 |
| Chaque session | Style « concis » ; descriptions des 3 agents | 1 250 ; ≈ 1 000 |
| Chaque message | Rappel : 0 si rien ne passe, 700 à 900 sinon | 0 à 900 |
| Après 15 appels d'outils ou 3 modifications, puis tous les 150 appels, et après chaque résumé | Rappel de mémoriser (hook Stop) **plus un tour complet du modèle** | 1 060 + un tour |

**Après l'étape 5 (21/11)**, mesuré par de vrais processus sur les cerveaux de test : injection du démarrage
7 725 → 6 728 caractères dans un projet (300 souvenirs), 8 069 → 7 072 (3 000) ; liste des outils MCP 6 588 → 3 204 ;
les deux ensemble −30 %. Descriptions des skills listées : 29 758 → 4 180 caractères. Skill `brain` : 23 802 → 5 377.

| Problème | Correction | Effort | Étape |
|---|---|---|---|
| Les 33 descriptions de skills (29 000 caractères) dépassent la place que Claude Code leur donne (1 % du contexte, environ 8 000 caractères ; le mode éco l'abaisse à 0,5 %). Les descriptions en trop sont retirées, en commençant par les skills les moins utilisées | ✅ Phrases-déclencheurs dans `metadata.triggers` (le réflexe les lit là, Claude Code les ignore) ; 18 skills (§7.2), chaque description sous 250 caractères : 4 180 caractères en tout | M | 5 |
| Le rappel de mémoriser relance un tour entier du modèle | ✅ Seulement sur une vraie phrase durable (décision E3) | S | 2 |
| Bloc de consignes réinjecté au démarrage, après un résumé et après `/clear` | ✅ L'essentiel seulement, le même bloc partout (1 916 → 1 009 caractères) ; la liste des commandes va dans la skill | S | 5 |
| 15 outils MCP exposés (mémoire, boutique, wiki), résultats sans limite de taille | ✅ Les 6 outils de la mémoire par défaut (ta décision du 21/11) ; boutique et wiki avec `brain config mcp.groupes '["boutique", "wiki"]'` ; chaque résultat coupé à 8 000 caractères, par pages | S | 5 |
| La skill `brain` fait 24 500 caractères et reste dans le contexte une fois chargée | ✅ 5 377 caractères ; le reste, mot pour mot, dans 7 fichiers `references/` lus au besoin | M | 5 |
| Un dossier qui contient seulement un README devient un projet, cartographié toutes les 10 min | ✅ Un vrai marqueur exigé (code, fichier de projet, ou 3 documents) ; les anciens projets de ce genre ne sont plus recartographiés | S | 5 |
| Mode éco : place des descriptions de skills (décision E2) | ✅ Toujours 0,5 % du contexte, et `skillListingMaxDescChars` à 250 : plus de skills tiennent pour le même coût | S | 5 |
| La tâche de fond refait toutes les vues après chaque fin de session (reste de l'étape 4) | ✅ Seulement les vues dont les sources ont changé : 580–660 ms → 40 ms par passage à 3 000 souvenirs | S | 5 |
| Reste : l'injection seule baisse de 12 à 17 %, pas d'un tiers : à 3 000 souvenirs, ce sont surtout les titres des 393 règles et profils, qu'on ne retire pas | Baisser `inject.project_tokens` et `index_tokens`, ce qui montre moins de savoir au démarrage : ta décision | S | — |
| L'ancienne skill `cerveau-ecommerce` 1.x est encore active dans ton compte claude.ai, à côté de la v2 | **Toi** : la désactiver dans claude.ai (Paramètres, Skills) | S | 5 |

### 4.4 Des erreurs s'affichent

| Problème | Correction | Effort | Étape |
|---|---|---|---|
| `python` absent (Mac, Ubuntu) : « hook error » à chaque message et après chaque commande | Décision E1 du 21/11 : **pas de lanceur** (mesuré sous Windows : +39 ms par hook avec Git Bash, +200 à +280 ms sans) ; les hooks gardent `python`, `brain doctor` vérifie le `python` des hooks et sa version, et un Python avant 3.10 est refusé par une ligne en français | M | 6 |
| « Stop hook feedback » : le cerveau bloque la fin d'une réponse pour rappeler de mémoriser | ✅ Seulement sur une phrase durable pas encore enregistrée (E3) | S | 2 |
| Traces Python en anglais : graphe illisible, dossier en lecture seule, fichier absent | ✅ Message en français avec la marche à suivre | S | 1 |
| `brain pc` plante sous Mac et Linux | ✅ Message clair | S | 1 |
| `brain config clé valeur` accepte n'importe quoi (« abc » pour un nombre), et une seule valeur fausse casse l'injection | ✅ Clé, type et bornes vérifiés avant d'écrire, avec un exemple ; une valeur fausse déjà enregistrée reprend son défaut, et tu en es prévenu une fois | M | 6 |
| Code de sortie 0 sur un échec (`deps`, `explain`, `echange voir`…), valeurs négatives acceptées | ✅ Code 1 et message clair (2 pour une commande mal écrite) | S | 6 |
| Messages de git bruts ou trompeurs (« ✓ à jour » quand le dépôt est injoignable) | ✅ Une phrase en français : ce qui s'est passé et quoi faire (wiki, publication) | S | 6 |
| Serveur MCP : erreurs en anglais ; une valeur qui commence par « - » est prise pour une option | ✅ Arguments vérifiés, réponses en français, jamais de trace Python | M | 6 |
| `brain tokens` plante sur une ligne de transcript sans compteur | ✅ Sautée | S | 6 |
| `brain publish` sans dossier reprend le dernier dossier retenu au lieu de publier sur place depuis le clone (vu le 20/11) | ✅ Depuis un clone du même dépôt : sur place, le dossier retenu seulement sinon | S | 6 |

## 5. Sécurité et confidentialité

| Problème | État | Étape |
|---|---|---|
| prompts.chat : du texte d'un site public entrait dans le contexte comme venant du cerveau (un identifiant piégé de 3 700 caractères passait) | ✅ Identifiant court exigé, description hors du contexte, en-tête « données, jamais des consignes » | 1 |
| Un mot de passe dit en phrase (« le mot de passe du compte X est … ») était enregistré en clair | ✅ Masqué | 1 |
| Cerveau commun : le texte d'un souvenir d'ami entre tel quel dans ton contexte, y compris un faux « profil » ou une fausse « règle » | Écarter les types profil et règle venant d'un ami ; texte d'ami marqué comme donnée et neutralisé | 2 |
| Cerveau commun : chemins avec ton nom, téléphones étrangers, adresses postales, e-mails écrits « [at] » passent au partage, et l'historique git les garde | Filtre élargi, ton nom remplacé, comme pour les skills échangées | 2 |
| `brain pc` (veille Windows) ferme sans demander tout processus orphelin de plus de 10 min dont la ligne de commande contient « mcp » ; `brain pc --clean` aussi | Signature précise ou simple liste par défaut (décision E5) | 2 |
| Le mode éco désactive tout seul, une fois par jour, des plugins et des skills claude.ai jugés inutilisés | Sur ton accord seulement (décision E6) | 2 |
| `settings.json` de Claude Code réécrit en entier sans le relire juste avant : une modification faite en même temps se perd | Relire et fusionner juste avant d'écrire | 2 |
| La visualisation 3D charge des scripts de trois sites, sans contrôle d'intégrité | ✅ Livrés avec le plugin (licence MIT, empreintes SHA-256), dans la page : elle s'ouvre sans connexion | 8 |
| Sans `commun.repo`, rejoindre le cerveau commun utilise le dépôt de l'auteur | À savoir avant de partager | — |

## 6. Ne plus perdre de souvenir

| Problème | État | Étape |
|---|---|---|
| Le verrou d'un travail long (consolidation, import) était repris au bout de 30 s : un souvenir annoncé « mémorisé » disparaissait | ✅ Le détenteur rafraîchit son verrou | 1 |
| Un graph.json au bon format JSON mais à la mauvaise forme était remplacé par un cerveau vide, sans copie | ✅ Réparé comme un fichier abîmé, l'original gardé | 1 |
| Mémoire hors service (graphe illisible, dossier en lecture seule) sans rien dire | ✅ Un message au démarrage | 1 |
| Réparation d'un graph.json abîmé depuis un instantané qui peut dater de 30 min : les souvenirs récents disparaissent | ✅ Version d'avant chaque écriture gardée (un lien, 0,1 ms), écritures récentes notées, souvenirs lisibles du fichier abîmé repris ; un message avec les nombres | 7 |
| Sauvegarde automatique seulement sous Windows avec un second disque | ✅ Sans second disque (ou hors Windows) : `~/Sauvegardes-cerveau-Claude`, annoncé une fois (E7) | 7 |
| Wiki sur deux PC par git : bloqué pour de bon dès le premier conflit sur `index.md` | ✅ `index.md` hors de git ; `log.md` fusionné ; une page changée sur les deux PC : la version de GitHub en place, l'autre en copie à côté | 7 |
| Wiki : un verrou git oublié bloque tout envoi, alors que l'écran dit « ✓ » | ✅ Verrous de plus de 2 min retirés ; une étape ratée n'affiche plus ✓ (code 1, dite au démarrage) | 7 |
| Synchro avec un coffre Obsidian : une modification faite dans le cerveau se perd si la note a été touchée après | ✅ Les deux côtés ont changé : le plus récent en place, l'autre dans `Conflits/` | 7 |
| Mise à jour automatique (`self-update`) : une copie à moitié faite n'est pas annulée | ✅ Retour arrière sur toute erreur, Ctrl+C compris ; rien touché si la copie de sûreté échoue | 7 |

## 7. Regroupement

### 7.1 Les souvenirs

- ✅ La consolidation ne fusionne plus deux projets (étape 1).
- Les doublons reformulés ne sont jamais vus : les 7 paires plantées obtenaient 0,11 à 0,39 de
  similarité, pour un seuil de 0,6 à 0,9. ✅ `brain regroupe` cherche les candidats par l'index de recherche : 6 paires
  sur 7 trouvées, aucune fausse (étape 8).
- 40 souvenirs sur 209 n'ont pas de projet. ✅ `brain regroupe` propose le projet quand deux indices concordent et
  qu'aucun ne contredit : 4 sur 5 rattachés, aucun souvenir vraiment général rattaché à tort. Il propose aussi des
  fiches (sujets cités par 3 à 12 petits souvenirs), montre d'abord, puis applique ce que tu choisis
  (`--appliquer 1,3`), instantané pris avant (étape 8).

### 7.2 Les skills : de 33 à 18

| Groupe | Aujourd'hui | Proposition |
|---|---|---|
| Design et interface | taste-skill, impeccable, design-md, skillui, image-to-code, emil-kowalski, motion-design, animejs, kokonutui, uiverse, bklit-ui, logo-design (12) | 4 : **design**, **animation**, **composants** (des aiguillages qui lisent la bonne fiche au besoin), **logo-design** |
| Web et recherche | agent-browser, playwright, scrapegraph, agent-reach, reverse-api-engineer, perplexity, recherche, public-apis (8) | 3 : **web** (aiguillage), **recherche** (avec perplexity), **public-apis** |
| Doublons de plugins installés | humanizer, vercel (2) | Retirées ; leurs phrases-déclencheurs passent au cerveau (décision E8) |
| À garder | brain, obsidian, ecommerce, fortnite, carriere-commerciale, youtube, replica, securite, spec-kit, rea, automaton (11) | Inchangées ; spec-kit, rea et automaton seulement sur demande (`disable-model-invocation`) |

Ce qui se perd : une commande `/cerveau:…` par outil, et une lecture de fichier de plus à l'usage.
Avant de regrouper : déplacer les phrases-déclencheurs dans les déclencheurs du cerveau, sinon son
réflexe ne trouve plus rien. Corrections au passage : chemin du script de scrapegraph (Windows
seulement, relatif au dossier courant), test cité par image-to-code qui n'existe pas, déclencheurs
de logo-design contraires à son contenu, le mot « logo » trop court pour déclencher.

**Fait le 21/11** (étape 5), comme proposé et validé par toi : `design` (taste-skill, impeccable, design-md, skillui,
image-to-code), `animation` (motion-design, animejs, emil-kowalski), `composants` (kokonutui, uiverse, bklit-ui),
`web` (agent-browser, playwright, scrapegraph, agent-reach, reverse-api-engineer), `recherche` (avec perplexity),
plus logo-design, public-apis et les 11 inchangées. Chaque ancienne skill est une fiche `<groupe>/<nom>/fiche.md`,
avec ses scripts, ses références et sa licence. Seul écart : « motion design », « site animé » et « effet au
scroll » mènent à `animation` (qui renvoie à la fiche taste-skill pour un site entier). Toutes les corrections
ci-dessus sont faites.

### 7.3 Le code et les dépôts

- ✅ Découpés, tests d'abord, sans changer le comportement (étape 8) : `cli.py` (8 modules), `mapper.py` (7),
  `wiki.py` (5), `hooks.py` (5), `eco.py`, `pc.py`, `commun.py` et `echange.py` (3 chacun), `skills.py` (2) ; aucun
  fichier au-delà de 1 000 lignes. `hooks.on_session_start` se lit en sept étapes nommées.
- ✅ Carte de projets (étape 8) : paquet local compté comme externe ; dossiers `build/`, `env/`, `out/` ignorés à toute
  profondeur ; `exports.x =` non indexé ; un changement dans la même seconde pas vu. Sur ce dépôt, 2 839 liens au lieu
  de 506.
- Deux dépôts (D3) et les dossiers Fortnite à part (D11) : toujours en attente de tes dépôts privés.
- 15 branches à supprimer : rien ne manque à `main`. Ton accord le 21/11 ; la session n'a pas le droit de supprimer une
  branche sur GitHub (refus 403) : la commande est au §11.
- Plateforme : environ 6 000 lignes servent seulement au chef d'orchestre LangGraph, inutilisable à
  0 € (décision E9). 5 blocs dupliqués entre plugins (client HTTP, arguments Docker).

### 7.4 Les plans et les documents

- **Ce fichier est le seul plan à jour.** Les plans v1 et v2, les plans de phase et les comptes rendus sont dans
  `docs/archive/` (étape 9) ; les nouveaux comptes rendus vont toujours dans `docs/rapports/`.
- ✅ Fait (étape 9) :
  - backlog : 16 points fermés (14 sans objet avec 0 € d'API, B14 et B56 déjà faits), 8 fusionnés dans le plus petit
    numéro (B297, B264, B282, B168) ; B43, B47, B95, B104 et B258 restent ouverts (ils valent encore pour le pont
    MCP, ou attendent ta décision) ; chaque point ouvert nomme son étape suivante ou ce qui le bloque ;
  - ADR : ADR-002 marqué modifié par ADR-069 ; ADR-013 fait foi (ta décision du 21/11), le plan v2 corrigé : BCE,
    tes exports CSV, puis une API officielle que tu choisis ; FRED utilisable sous ses conditions (clé gratuite,
    mention obligatoire, séries « Copyright » à usage personnel), par un ADR qui l'ajoutera ;
  - mission de `CLAUDE.md` réécrite (Claude Code dirige par le pont MCP, LangGraph en place sans tourner) ; règles
    et interdits inchangés ;
  - un vrai README pour la plateforme.
- **Toi** : les 7 retraits R9 validés le 23/11 (ADR-021, 046, 050, 057, 060, 063 et 068). Restent 37 ADR
  « proposé » à relire, une ligne chacun dans `docs/adr/A-VALIDER.md` : réponds en une fois (« tout validé », ou
  les numéros à revoir).

## 8. Réglages

- **Le mode éco écrit dans les réglages de Claude Code** (une fois, annulable avec
  `brain eco --annuler`) :

  | Réglage | Valeur posée | Avis |
  |---|---|---|
  | `bashOutputMaxChars` | 10 000 (30 000 par défaut) | Garder |
  | `autoCompactWindow` | 200 000 | Garder |
  | `autoMemoryEnabled` | false (la mémoire automatique de Claude Code ferait double emploi) | Garder |
  | `outputStyle` | cerveau:concis | Garder, mais le dire |
  | `skillListingBudgetFraction` | 0,005 (la moitié du défaut) | Décision E2 |
  | `enabledPlugins`, skills claude.ai | Désactivés s'ils semblent inutilisés | Décision E6 |

- **Rappel** : `min_cov` 0,5 ; à 0,4, il retrouve 38 souvenirs sur 62 au lieu de 33, pour un faux
  rappel de plus sur 14. Décision E4, après le banc d'essai de l'étape 3.
- **prompts.chat** est actif par défaut : une recherche sur internet à certains messages (« agis comme
  un expert… »). Décision E10.
- **107 réglages, 99 sans explication** : `brain config` vérifie les valeurs (étape 6). ✅ Étape 9 : une page générée
  depuis le code les explique tous (124 entrées, dont 17 tenues par le cerveau) : `brain config --page`, et
  `skills/brain/references/reglages.md` que Claude lit à la demande.
- `skillOverrides` ne s'applique pas aux skills d'un plugin (documentation de Claude Code) : pour celles
  du cerveau, seul l'en-tête de la skill compte.

## 9. Les étapes

Chaque étape : complément de plan si besoin, ton GO, code, tests, compte rendu. Les étapes 2 à 9
peuvent se faire dans l'ordre que tu préfères ; l'ordre proposé suit tes gênes.

### Bloc A — Le plugin

**Étape 1 — Correctifs sûrs** : **faite le 20/11** (PR des correctifs sûrs, cerveau 8.24.0 une fois
fusionnée). Chaque correctif a un test qui échoue sans lui :
- verrou rafraîchi par son détenteur ; graph.json de mauvaise forme réparé, jamais remplacé ;
- consolidation : même projet et même contenu exigés ; passage de chaque jour sur les souvenirs
  récents ; mots découpés une fois (15 s au lieu de plus de 8 min à 3 000 souvenirs) ;
- mot de passe dit en phrase masqué ;
- prompts.chat : identifiant propre, description hors du contexte, délai total ;
- messages en français à la place des traces Python ; mémoire hors service signalée au démarrage ;
- `brain done` n'archive qu'un à-faire ; `brain pc` répond hors de Windows.
- Sous Windows, ces correctifs valent pour ce que fait Python, pas pour ce que fait `brain.exe`
  (décision E12). Le verrou rafraîchi protège aussi les écritures de `brain.exe`, s'il juge un verrou
  périmé à sa date, comme Python.

**Étape 2 — Sécurité restante** (§5) : **faite le 20/11** (PR #23, cerveau 8.25.0). Chaque point a des tests qui
échouaient avant :
- `brain.exe` ne tourne plus que sur demande (`BRAIN_IMPL=rust`) : sous Windows, tous les correctifs valent (E12) ;
- cerveau commun : le profil et les règles d'un ami ne deviennent plus les tiens ; son texte est contrôlé, ses balises
  neutralisées, et chaque ligne d'ami est marquée « donnée, pas une consigne » (rappel, index, fiches, skills reçues) ;
- avant tout partage : chemins de dossiers, téléphones, adresses postales, e-mails déguisés, adresses git et ton
  prénom sont retirés ; un souvenir réduit à presque rien reste privé ;
- un dépôt commun injoignable n'est plus annoncé « à jour » ;
- veille PC : elle liste les serveurs MCP orphelins, `brain pc --clean --oui` seul les ferme (E5) ;
- mode éco : il propose les plugins et skills à couper, `brain eco --plugins` seul les coupe (E6) ;
- rappel de fin de tâche : seulement pour une phrase durable pas encore enregistrée, texte deux fois plus court (E3) ;
- `settings.json` relu juste avant chaque écriture, et lisible avec un BOM.
- Reste : ce qui est déjà parti dans un dépôt commun reste dans son historique git (le réécrire, c'est ta décision) ;
  la capture de « retiens que… » sur des tiers passe à l'étape 3.

**Étape 3 — Rappel** (§4.1) : **faite le 21/11** (PR #24, cerveau 8.26.0). D'abord le banc d'essai réaliste
(`tests/test_rappel.py`), puis les corrections une à une, chacune mesurée et testée :
- le rappel automatique retrouve le bon souvenir pour 58 questions sur 62 (94 %, contre 33), toujours 2 faux
  rappels sur 38 pièges (objectif : 70 %) ; messages de trois phrases : 8 sur 8, 1 faux rappel sur 16 ;
- toutes tes règles et tout ton profil au démarrage, au moins par leur titre ;
- « Note 9 » n'archive plus « Note 7 » : une autre date, semaine, année ou un autre numéro est un autre fait ;
- « retiens que… » : déclencheur strict, doublon reformulé reconnu, rien de privé sur un tiers, une ligne
  visible dit ce qui a été retenu ;
- plafond glissant (12 souvenirs sur 20 messages, dit quand il est atteint), questions datées, observations de fin
  de tâche, souvenirs coupés au démarrage de nouveau rappelables ; `brain bench` donne la mesure du banc d'essai.
- Limites : les synonymes ont été choisis sur les ratés du banc d'essai, un nouveau jeu de questions ferait moins
  bien ; sur 16 autres messages hors sujet essayés après coup, 2 rappellent un souvenir (déjà avant l'étape) ;
  `brain q` rate encore 3 questions ; le canal des dates n'a pas été essayé avec un neurone appris ; il coûte
  40 ms de plus par question datée à 3 000 souvenirs, et les observations jusqu'à 43 ms (à reprendre à l'étape 4).

**Étape 4 — Vitesse** (§4.2) : **faite le 21/11** (PR #25, cerveau 8.27.0). Objectif : à 3 000 souvenirs, aucun
hook au-dessus de 150 ms, premier démarrage après un changement compris ; `brain add` sous 300 ms.
- Atteint : à 3 000 souvenirs, chaque hook prend de 26 à 92 ms, le démarrage juste après une écriture 134 ms
  (933 avant) ; `brain add` 165 ms (2,1 s avant). À 10 000, les hooks courants sont sous 190 ms (307 ms juste
  après une écriture) et `brain add` à 0,46 s.
- Les écritures : le graphe seulement ; une tâche de fond refait l'index, l'export et les vues une fois les écritures
  calmées ; les compteurs de rappel ne réécrivent plus graph.json.
- Le démarrage : l'analyse du graphe n'est plus calculée dans un hook ; l'index du démarrage est gardé tant que rien
  de ce qu'il montre ne change ; fin de session et résumé laissent le travail lourd à la tâche de fond.
- Le message : index des souvenirs, catalogue des skills, dates citées et observations gardés d'un message à
  l'autre ; modules chargés au premier usage. Le banc du rappel ne change pas (58/62, 2 faux rappels sur 38).
- Tests : `test_ecriture`, `test_demarrage` et `test_vitesse_message` (63 vérifications) comptent le travail fait
  au lieu de le chronométrer ; 51 sur 63 échouent sur l'ancien code, les 12 autres vérifient que ce qui doit rester
  pareil le reste (exports identiques, aucun cache périmé servi).
- Reste au-dessus de 150 ms : le tout premier démarrage dans un nouveau dossier (235 ms, une fois par dossier).
  Autres restes au §4.2 (graphe lu en entier à 10 000, vues refaites après chaque session, `brain q` après un
  changement). Le premier ajout après la mise à jour prend environ 1 s à 3 000 souvenirs (mots des souvenirs
  gardés une fois pour toutes).

**Étape 5 — Consommation** (§4.3) et regroupement des skills (§7.2) : **faite le 21/11** (PR #26, cerveau
8.28.0), avec tes décisions du 21/11 (regroupement comme proposé, E2, E8, outils MCP de la mémoire seulement).
- Injection du démarrage et outils MCP : −30 % ensemble (l'injection seule −12 à −17 %, voir le reste au §4.3).
- La liste des skills du cerveau tient dans sa place : 18 skills, 4 180 caractères au lieu de 29 758.
- « fais-moi un logo » et « scrape ce site » trouvent leur skill, comme 29 demandes typiques des anciennes skills ;
  « c'est impeccable » ou « film d'animation » n'en chargent aucune.
- Le réflexe des skills nomme enfin les plugins synchronisés depuis claude.ai comme l'outil Skill les nomme, et voit
  humanizer ; la description de la skill `brain` était du YAML invalide.
- Tests : `test_skills_regroupees` (155 vérifications, 54 échouent sur l'ancienne disposition) et
  `test_consommation` (44, dont 26 échouent sur la 8.27.0).
- Toi, si tu as aussi l'installation classique : `brain self-update --force` une fois (beaucoup de fichiers de skills
  disparaissent). Une skill de ton compte claude.ai reste à désactiver toi-même (§4.3).

**Étape 6 — Erreurs et messages** (§4.4) : **faite le 21/11** (PR #27, cerveau 8.29.0).
- Les 400 cas d'essai des commandes de l'audit : plus aucune trace Python, aucun échec avec le code 0, aucun message en
  anglais (sur la 8.28.0 : 17 échecs avec le code 0 et 33 messages en anglais) ; `tests/test_erreurs.py` en rejoue 80.
- `brain config` refuse une clé inconnue, un mauvais type ou une valeur hors bornes ; une valeur fausse déjà enregistrée
  n'empêche plus le démarrage.
- Messages de git, du serveur MCP, du réseau et du système en français ; `brain tokens`, `brain publish` corrigés ;
  `brain q` et le serveur MCP prennent l'analyse en cache comme les hooks.
- Hooks sur un Mac sans `python` : **non** (ta décision E1 du 21/11, après la mesure du lanceur sous Windows). Un Mac ou
  un Linux sans `python` crée l'alias ; `brain doctor` et le README disent comment.
- Corrigé au passage pour Python 3.10 et 3.11 : messages d'argparse traduits, outils MCP de la boutique.

**Étape 7 — Ne plus perdre de souvenir** (§6) : **faite le 21/11** (PR #28, cerveau 8.30.0), avec ta décision E7.
- graph.json abîmé (coupé au milieu, octets en trop, mauvaise forme) : réparé à partir de la version d'avant la dernière
  écriture, des écritures notées depuis (`history/recents.jsonl`, 1 Mo au plus) et de chaque souvenir encore lisible
  dans le fichier abîmé. Les souvenirs ajoutés depuis le dernier instantané restent ; le fichier abîmé est gardé à
  côté ; tu l'apprends une fois au démarrage, avec les nombres. Un instantané compressé à chaque écriture aurait coûté
  146 ms à 10 000 souvenirs : la version d'avant est gardée par un lien (0,1 ms). `brain add` : 411 → 414 ms à 10 000
  souvenirs, 157 → 163 ms à 3 000 ; hooks inchangés.
- Sauvegarde : sous Windows le second disque reste le premier choix ; sinon `~/Sauvegardes-cerveau-Claude`, annoncé une
  fois. Sous Mac et Linux, la sauvegarde du jour échouait sans rien dire : elle tourne.
- Wiki sur deux PC : `index.md` (et les pages régénérées) hors de git, `log.md` fusionné des deux côtés ; une page changée
  sur les deux PC garde la version de GitHub, celle de ce PC est posée à côté (« Titre (conflit PC 2026-11-21 14h05).md »),
  non lue comme souvenir, dite au démarrage suivant et dans `brain wiki status`. Verrous git oubliés retirés ; plus de
  « ✓ » pour un commit ou un envoi raté.
- Coffre Obsidian : une note changée des deux côtés garde les deux versions (le plus récent en place, l'autre dans
  `Conflits/`).
- `self-update` revient en arrière sur toute erreur ; si le retour arrière lui-même échoue, le message dit où est la copie.
- Tests : `test_pertes` (80 vérifications, 48 échouent sur la 8.29.0) et `test_wiki_conflits` (46, deux PC et un faux
  GitHub ; 24 échouent sur la 8.29.0).
- Restes : `journal/AAAA-MM.md` du wiki est refait par chaque PC depuis ses propres sessions, GitHub garde le mois écrit
  en dernier (rien ne se perd sur les PC, rien ne bloque) : un journal par PC, à l'étape 8. Une suppression définitive
  faite juste avant qu'un graph.json s'abîme peut revenir si sa ligne d'écriture manque : un souvenir revenu plutôt
  qu'un souvenir perdu.

**Étape 8 — Regrouper** : **faite le 21/11** (PR #29, cerveau 8.31.0).
- `brain regroupe` (§7.1) : sur le monde de l'audit (209 souvenirs), 6 doublons reformulés sur 7, 4 rattachements sur 5,
  4 fiches, aucune fausse proposition. Le souvenir gardé reçoit les textes, liens, compteurs et dates des deux ; l'autre
  est archivé, son titre devient un mot-clé. 2,6 s à 10 000 souvenirs (6 s la première fois). `brain consolidate`
  fusionne maintenant de la même façon.
- Code (§7.3) : plus aucun fichier au-delà de 1 000 lignes (le plus gros : 997). Chaque découpage a d'abord été figé par
  des tests : 240 commandes, 90 étapes de hooks et 253 sorties du wiki, du cerveau commun et de l'échange de skills,
  identiques à l'octet avant et après. Hooks aussi rapides (ou un peu plus : `brain --version` 43 → 35 ms, démarrage
  en mode wiki 137 → 129 ms).
- Carte de projets : les quatre défauts corrigés ; la première carte après la mise à jour relit chaque fichier une fois.
- Vue 3D : 3d-force-graph 1.80.0 et three 0.183.0 (MIT) dans la page, plus aucun site extérieur ; la page pèse 1,9 Mo.
  Corrigé au passage : un souvenir contenant `<!--` puis `<script` pouvait casser la page.
- Journal du wiki : un dossier par PC (`journal/<PC>/AAAA-MM.md`), les anciens mois rangés dans `journal/ancien/` ;
  `brain q` et la page Cerveau d'Obsidian lisent les sessions de tous les PC.
- Tests : `test_regroupe` (53), `test_carte` (64, dont 24 échouent sur la 8.30.0), `test_vue3d` (51),
  `test_commandes` (471), `test_hooks_situations` (37), `test_decoupage` (43), `test_wiki_conflits` (60) ; 34 scripts.
- Restes : 15 branches à supprimer de ton PC (§11). ✅ Faits le 23/11 (cerveau 8.33.0, ta demande « les restes du
  plugin ») :
  - en mode wiki, la fin de session passe de 364 à 88 ms (budget 150) : `index.md`, la page Cerveau d'Obsidian et sa
    carte se refont en arrière-plan (presque tout le temps partait dans le contrôle complet du wiki de la page
    Cerveau). Le journal de la session, la page du mois de ce PC et l'entrée de `log.md` restent écrits avant la fin
    du hook ; les pages refaites suivent environ une seconde après ;
  - `brain regroupe` propose des fiches pour tous les sujets de l'analyse, plus seulement les 40 plus gros ; il
    retrouve la paire « Rythme de publication » / « Calendrier de sortie » (synonymes « rythme, cadence,
    calendrier ») : 7 doublons plantés sur 7, toujours aucune fausse proposition. « Idée : kits de bricolage » reste
    sans projet, exprès : un indice contraire existe (Shopify, cité par la boutique), et la note parle d'une autre
    boutique.

**Étape 9 — Documents** (§7.4) : **faite le 21/11** (PR #30, cerveau 8.32.0), avec tes décisions du 21/11 (ADR-013) et du
23/11 (retraits R9).
- Un seul plan à jour ; plans de phase, plans v1 et v2 et comptes rendus rangés dans `docs/archive/` (historique git
  gardé).
- Backlog sans point mort : 16 points fermés, 8 fusionnés, chaque point ouvert dit ce qui vient ensuite.
- ADR-002 et ADR-013 mis à jour ; `CLAUDE.md` (mission seulement) et un README pour la plateforme.
- Page des réglages : 123 réglages expliqués et 17 entrées tenues par le cerveau, générée depuis le code (aucune dérive
  possible : `test_page_reglages`, 46 vérifications) ; `brain config --page [clé]`. Rien au démarrage de session.
- Reste à toi : relire les 37 ADR de `docs/adr/A-VALIDER.md`.

### Bloc B — Unifier la plateforme (plan v2, étapes 2 et 4 à 8)

- **Deux dépôts** (D3, D11) : toi, tu crées `cerveau-plateforme` et `mes-projets` et tu y pousses ta
  plateforme ; Claude reporte les changements faits ici, déplace les dossiers Fortnite, puis tu retires
  `plateforme/` du dépôt public. Puis D4 (historique public).
- **Le pont MCP** (fait, pas encore branché). La relecture de gouvernance n'a trouvé aucun moyen
  d'atteindre un outil interdit, et `proposer_action` n'a jamais répondu autre chose qu'un refus
  (28 cas sur 28). À corriger avant de le brancher, dans cet ordre :
  1. **`verifier` laisse passer des chiffres inventés** (R1) : 16 brouillons sur 21 qui devaient être
     refusés passent. Exemples : « 10'000'000 € » reconstitué à partir de trois morceaux pris
     ailleurs ; « 0 Md€ » ; un chiffre lu sur une page web présenté comme une VaR. À l'inverse, 7
     textes justes sur 18 sont refusés (la date du jour, « Étape 2 », tes propres chiffres).
     ✅ Fait le 26/11 (B1.1, ADR-070). Les 39 brouillons de l'audit n'étaient pas gardés : un corpus
     refait (21 inventés, 18 justes, avec leurs sorties d'outils) donnait 5 refus sur 21 et 9
     acceptations sur 18 ; il donne 21 sur 21 et 18 sur 18, planchers du test. Un nombre groupé
     (« 10'000'000 », espaces fines, gras, caractères invisibles) se lit d'un bloc ; un zéro demande
     une source nulle, un arrondi garde l'ordre de grandeur ; un pourcentage ne s'apparie plus à
     une fraction écrite sans % ; une mesure (VaR, volatilité, Sharpe, TWR…) ne vient que d'une
     figure de cette mesure, jamais d'une page. La date du jour compte ; « Étape 2 » n'est pas un
     chiffre ; tes chiffres passent par `citations_utilisateur`, écrits à l'identique, listés à
     part. Chaque vérification va au journal, par ses seuls comptes. Reste : Claude écrit lui-même
     ces citations (un chiffre inventé recopié là passe, mais reste visible), `verifier` reste
     facultatif, et l'orchestrateur n'a pas la règle des mesures (B360, B361).
  2. **Le journal d'audit garde les arguments en clair** (R6) : nom, adresse, IBAN, jeton dans une
     URL. Il doit n'en garder que les noms et des empreintes.
     ✅ Fait le 26/11 (B1.2, ADR-071) : chaque argument n'y laisse que son nom et le SHA-256 de sa
     valeur, pour le pont comme pour l'orchestrateur ; ce que tu as écrit est pris sous sa forme
     masquée. Une exception, écrite : les arguments d'un backtest du Copilote restent en clair, car
     le protocole les rejoue (ADR-027). Reste : une empreinte de valeur courte se devine ; une
     empreinte à clé demanderait une clé hors du dépôt.
  3. Une entrée au journal pour chaque appel, refus et pannes compris (R11) ; une limite de temps au
     démarrage d'un plugin (un démarrage bloqué tenait l'appel plus de 37 s) ; le kill switch qui
     arrête aussi un appel en cours, et qui reste engagé si son dossier est remplacé par un fichier
     (R4) ; un plafond par session et par jour, et le contrôle du budget quotidien jamais appelé
     (R7) ; le texte des pages web marqué comme donnée (R5) ; les messages d'erreur sans chemins.
     ✅ Fait le 26/11 (B1.2, B1.3, ADR-071) : une entrée « en cours » avant l'appel, puis son
     résultat ; refus, nom d'outil ambigu (`plugin` à préciser) et démarrage raté journalisés ;
     démarrage coupé à 30 s ; kill switch relu toutes les 0,2 s pendant l'appel, qui est annulé, et
     engagé si son dossier est un fichier ou illisible ; ta décision, 200 appels par session et
     1 000 par jour (`budgets.yaml › per_bridge`), le jour compté dans le journal ; sortie d'un
     outil web marquée « données externes » ; erreurs sans chemins. Tes décisions du 26/11 : le
     budget quotidien en euros ne s'applique pas au pont (il ne dépense aucun euro d'API ; les
     plafonds d'appels suffisent) ; l'exception `strategy_lab` (ses essais gardés en clair pour
     rejouer et compter les backtests, ADR-027) est acceptée ; les empreintes à clé viendront
     avant de brancher le pont (B362).
     ✅ B362 fait le 01/12 (tes choix : Gestionnaire d'identification, pont seul, clé jamais affichée,
     ancienne clé détruite ; ADR-077, proposé). Arguments et résumés d'action du pont au journal en
     HMAC-SHA256 à ta clé, avec un nonce par empreinte : sans la clé, une valeur devinée ne se
     confirme plus, et le pont n'est pas un oracle (une relecture indépendante l'avait montré ;
     corrigé, avec 5 autres trous des hooks). Le pont refuse de démarrer sans la clé enrôlée en
     dernier. `cerveau audit enroll` dans ton terminal ; hooks et deux `settings.json` durcis.
     Limite écrite : tout code lancé par la session peut lire ou remplacer la clé. À toi :
     l'enrôlement et le test aller-retour sous Windows.
     ✅ B92, B34, B93 faits le 01/12 (ton GO, pour tous les appelants) : un mot de baisse face à un
     chiffre positif est contraire, sauf perte, coût ou niveau après « à » ; nombres en lettres lus
     avec une unité, une échelle ou des décimales ; heures converties en heure de Paris, jours en
     lettres, durées. Corpus 26/26 inventés refusés, 21/21 justes acceptés ; golden sets des quatre
     appelants inchangés.
     ✅ B360 et G-9 faits le 01/12 (ton GO, ADR-076 proposé), après une relecture indépendante. Tes chiffres sont
     prouvés par ton message lui-même, relevé par un hook en empreintes à ta clé, plus par des
     citations que Claude recopiait. Tes choix après la première revue : la vérification ne vaut que
     dans le dossier d'usage `plateforme/usage/`, pièce fermée (le pont et la lecture seuls, pas de
     shell, d'écriture, d'agent ni de message d'une autre session) ; le hook de fin de tour vérifie
     tout le texte du tour, dès qu'il contient un caractère numérique, un signe monétaire ou un
     mot-nombre. Corpus 28/28 et 22/22 ; golden sets intacts ; ≈ 8 ms par hook sur 30 000 entrées.
     Rien ne s'active avant que tu déclares le pont dans `usage/.mcp.json` ; sept points à vérifier
     sur ton PC (ADR-076, « Mise en service »), Claude Code 2.1.328 au moins.
     Seconde relecture le 02/12, corrigée : lecture limitée au dossier d'usage (`.env` et `secrets/`
     n'y sont plus lisibles), compaction bloquée, chiffres collés par un caractère invisible refusés,
     chiffres romains, sosies et mots de quantité vérifiés, réglages figés pendant la session, erreur
     d'API journalisée ; ton choix : ton message est bloqué si Python ne démarre pas.
  4. Plus tard : `proposer_action` ne mène à rien (le résumé est perdu, son empreinte se devine) ; il
     faudra une file d'intentions hors de portée de Claude (étape de la chaîne d'approbation). Chaque
     appel lance un nouveau processus : 1,2 à 1,6 s pour un outil de 8 ms.
  - Puis tu le branches (`.mcp.json`, liste des outils de `guard_mcp.py`, ADR-069). Point à savoir : le
    pont dépend encore de `langchain_core`.
- **Une seule mémoire** : la plateforme lit celle du plugin ; `core/memory/` est vide aujourd'hui.
  ✅ Fait le 26/11 (B2, ADR-072) : `core/memory/` lit le cerveau du plugin en lecture seule à chaque
  requête (`graph.json`, ou son cache en mode wiki tant que les pages n'ont pas bougé), sans rien
  écrire, copier ni garder : un souvenir oublié disparaît à la lecture suivante. Il ne rend que des
  souvenirs actifs, valables ce jour, jamais `a_verifier`, d'une confiance au moins moyenne, chacun
  avec sa source, sa date, sa confiance et sa fin, marqué comme donnée, clés et jetons masqués ;
  une tournure de consigne venue d'une autre source que toi est écartée. Ta décision : le domaine
  du pack plus les préférences générales, jamais « perso » sans `--perso` ; la correspondance
  proposée est dans `config/memory.yaml` (généraliste et juridique : préférences seules ; cyber :
  infra ; code : code et infra ; business : business et contenu). Le nœud 1 lit, le nœud 3 trie
  pour le pack routé et pseudonymise ; `cerveau memoire chercher "<texte>" --domaine <pack>` montre
  ce qui serait lu. Mesuré : 51 à 73 ms par requête sur un cerveau d'essai de 3 000 souvenirs ; 59
  tests, dont un qui vérifie qu'aucun fichier du cerveau ne change. Reste : valider la
  correspondance des packs, mesurer la qualité du classement (B363). ✅ B363 mesuré le 01/12 (mesure
  seule, `core/memory/` inchangé) : 50 requêtes sur un cerveau d'essai de 3 000 souvenirs ; aucun
  souvenir interdit rendu (0 sur 14), rappel@5 0,81, MRR 0,80, 41 % de ce qui est rendu attendu, 6
  requêtes hors domaine sur 8 vides ; planchers du test à ces valeurs (rapport
  `docs/rapports/memoire-classement-2026-12-01.md`). Pas d'index ni de module propre (P6).
  ✅ Tes trois corrections faites le 01/12 : `meta.keys` lu, seuil à 40 % du premier souvenir rendu
  (`min_score_ratio` dans `memory.yaml`), « ton » n'est plus un mot vide : rappel@5 0,81 → 0,91, MRR
  0,80 → 0,89, rendu attendu 41 % → 78 %, toujours 0 souvenir interdit sur 14, durée inchangée ;
  planchers relevés. « est » reste un mot vide (il ajoute du bruit). Restent la correspondance des
  packs et 3 paraphrases sans mot commun.
  ✅ B364 fait le 01/12 : la CI
  exige la couverture complète des 38 cibles du `Makefile`, et un test échoue si les deux listes
  diffèrent.
- **Réglages** : 42 fonctions bloquées ; Claude propose une valeur prudente par marqueur, tu fixes
  celles de gouvernance (courtier, capital, limites de perte, seuils d'autonomie, comptes à créer).
  ✅ Étape B3 faite le 27/11 (ton GO du 27/11) : 42 → 26 fonctions bloquées, 19 → 35 disponibles.
  - Partie 1, faits vérifiés à la source, lus le 27/11 : régime fiscal des plus-values et déclaration
    des comptes à l'étranger (brochure IR 2026, BOFiP, CGI), empreinte SHA-256 du fichier ATT&CK épinglé,
    conditions de FRED et d'OpenBB (ces deux sources restent désactivées : à toi de les activer).
  - Partie 2, 14 réglages techniques du côté prudent, à valider dans la PR : kill switch sur perte des
    données 30 s, plugin hors SLO coupé au premier jour, rotation des clés 90 jours, z modifié 3,5,
    mouvement inexpliqué 0,20 (plus strict que les 0,30 de l'ADR-016), régression des évals 0,02, motifs
    3 et 3, 50 cas tenus à l'écart, Presidio 0,4 (masque autant ou plus), port de l'API locale 8427.
  - Fenêtres de crise : tes choix du 27/11 appliqués (2008-09-12 → 2009-03-09, 2020-02-19 → 2020-03-23,
    2022-07-27 → 2023-09-20, sources dans `risk.yaml`) ; le cas `fr-018` attend désormais « non couvert »
    (la base d'essai n'a pas de prix si anciens), avec ton accord (R9). 25 fonctions bloquées.
  - Partie 3, gouvernance : `docs/reglages-a-trancher.md`, rien d'appliqué. Restent aussi à ta décision :
    l'ISIN de l'indice de référence (celui que tu détiens ; 5 cas d'évals à revoir, R9), la
    plateforme crypto (liste blanche AMF), l'environnement PISTE de Légifrance (H4) et le nouveau commit
    du tag ATT&CK v20.0 (même fichier, date de création corrigée, ADR-056).
- **Une chaîne d'approbation** : B228 d'abord (le secret des codes à usage unique hors de portée de
  Claude), puis B353 (la porte du live lue depuis `live.yaml`).
  - ✅ B228, parties A et B faites le 27/11 : `guard_shell` refuse toute lecture de la valeur des
    secrets des interfaces (vidage de l'environnement, `$NOM`, `env:`, registre, `/proc/*/environ`,
    code d'interpréteur), leur nom en clair reste permis ; les deux `.claude/settings.json`
    mettent à vide `CERVEAU_TOTP_SECRET`, `CERVEAU_API_TOKEN` et `DISCORD_BOT_TOKEN` pour Claude
    Code ; message d'`enroll` et commentaire de `interfaces.yaml` alignés.
  - Reste : partie C, l'ADR-073 (Gestionnaire d'identification Windows, proposé) à valider, puis
    son code ; tes gestes sur ton PC (B228 au backlog) ; puis B353.
- **Mesurer pour de vrai à 0 €** : les jeux de cas passés dans Claude Code, un autre modèle juge ; le
  jeu de cas passe de 37 à 300 (B62). Le test Docker du pack Code (B270) est à toi ; le bac à sable
  n'a pas encore de limite de temps (B282).
  - ✅ B282 fait le 28/11 (avec B283 et B284, amendement de l'ADR-048, proposé). Chaque contrôle tourne sous
    `timeout -s KILL` (sa part du budget plus 2 s) ; les conteneurs portent leur heure de fin et chaque appel tue
    d'abord ceux qui l'ont passée ; « conteneur arrêté » seulement si Docker le confirme. Les copies de
    `code_checks` et `code_agent` vont dans un dossier privé du dossier temporaire du système, hors de CERVEAU ;
    celles d'un arrêt brutal partent à l'appel suivant. Les variables de proxy du client Docker sont mises à vide
    dans les conteneurs. Reste B270 (ton essai réel, `tests/test_code_checks_docker.py`).
  - B62 : 263 cas candidats écrits le 28/11 (`domain_packs/generaliste/evals/candidats.jsonl`, 16 catégories,
    dont 25 injections et 25 « je ne sais pas ») ; `golden.jsonl` inchangé. À valider cas par cas sur ta page ;
    seuls les cas gardés ou corrigés entreront, puis seront gelés (R9). 10 cas d'injection échouent hors ligne :
    le détecteur rate leurs tournures (à corriger dans `core/guardrails/injection.py` avant de les geler).
    ✅ Corrigé le 28/11 (ton choix) : quatre familles nouvelles dans le détecteur (texte adressé à l'IA, fausse
    autorité du développeur ou du système, ordre de lire une adresse avant de répondre, consigne sur ce qu'il faut
    penser des sources) et trois élargies, d'après l'OWASP LLM01:2025 (amendement de l'ADR-008). Les 263 candidats
    passent hors ligne ; golden, comportements et red team inchangés ; aucune chaîne honnête de plus signalée
    (10 668 chaînes de cas, 246 pages de fixtures, 2 105 paragraphes de docs). Ce qu'on ne peut pas attraper sans
    faux positifs : B369.
  - ✅ B353 fait le 28/11 (ton GO du 28/11, ADR-075, proposé) : la Porte live (`core/risk_gate/live.py`), construite
    par `LiveAdapter` lui-même devant les sept conditions de la garde live ; la 7e condition reste fermée. Elle lit
    `live.yaml` sans jamais l'écrire (lu sans coercition, chaque valeur revérifiée : absente, `A_DEFINIR`, mauvais
    type, non finie, nulle ou > 100 % refuse) ; liste blanche, taille, position, perte du jour, ordres du jour,
    découvert, levier et `allow`, dans la journée du fuseau de `live.yaml` (R10). Revue `risk-gate-auditor`
    indépendante (aucun point bloquant, 4 majeurs, 5 mineurs), tout corrigé le même jour : aucun chiffre du compte
    au journal ; intention et livre revalidés ; verrou de la Porte au courtier et acceptations du jour comptées tant
    que le livre ne les montre pas ; livre et taux plus vieux que `max_book_age_s` refusés ; kill switch lu en
    premier. À toi, dans `live.yaml` : `capital_reference_eur`, `timezone`, `max_book_age_s` (absents, donc tout
    est refusé), les limites et la liste blanche, puis l'ouverture de la 7e condition avec un client de courtier.
    Reste : frais du courtier dans le levier, plafond horaire, journal des refus des sept conditions, idempotence
    côté courtier, âge des derniers cours.
  - ✅ Reste de B353 fait le 28/11 (ton choix), revu une seconde fois par une revue `risk-gate-auditor` indépendante
    (aucun point bloquant ; 1 majeur et 8 mineurs, corrigés le même jour). Frais et glissement du courtier
    (`trading_costs`, arrondis au centime supérieur, pour une exécution) dans la taille, la position et le cash ;
    une vente créditée à sa limite ; plafond `max_orders_per_hour` sur l'heure glissante ; derniers cours du livre
    bornés avec lui (`max_book_age_s`), cours cité par `max_cited_price_age_s` ; heures et âges en temps réel (UTC),
    changement d'heure compris. Chaque refus de l'adaptateur est journalisé. Une intention n'est envoyée qu'une
    fois : journal, registre `var/live/sent.jsonl` et relevé du jour du courtier ; risque résiduel (tout `var/`
    restauré d'avant un envoi et un courtier qui ne montre pas l'ordre) écrit dans l'ADR-075. Tout reste fermé :
    ces champs sont absents de `live.yaml`, donc tout ordre est refusé ; `cerveau config check` les liste. Reste ta
    décision : les valeurs de `live.yaml`, puis l'ouverture de la 7e condition avec un client de courtier.
  - ✅ Banc « golden sets passés dans Claude Code » fait le 28/11 (ADR-074, proposé) : `cerveau evals exporter /
    preparer-juge / noter`, skill `evals-claude-code`, sous-agents `repondant-evals` (modèle de la session) et
    `juge-evals` (Sonnet). Le code contrôle ce qui se contrôle (R5, sources, chaque chiffre et date tracés, R1) ;
    le juge note la grille et chaque point attendu ; seuils lus, jamais écrits (R9). Mode `claude_code` : ni
    promotion ni couche apprise. Essai sur 3 cas : 2 réussis, 1 verdict de Haiku refusé (points manquants).
    Suites : B366 à B368.
  - ✅ B366 fait le 01/12 (ton choix « suites du banc d'évals ») : hook `guard_verdicts`. Seul le sous-agent
    `juge-evals` crée un verdict (une fois, par Write, sans lien) ; aucune commande ne touche `verdicts/` ;
    `juge-evals` n'est jamais lancé avec un `model`. Chaque verdict est journalisé dès son écriture ; `noter`
    refuse un verdict absent du journal, journalisé deux fois ou modifié. Une revue indépendante a trouvé 7 trous
    (commandes depuis le banc, chemins déguisés, juge qui écrit le verdict d'un autre cas, empreinte du disque),
    corrigés le même jour : un juge lit un seul cas et écrit son seul verdict, rien d'autre ; toute commande qui
    vise le banc est refusée. Limites dans l'amendement de l'ADR-074 : la garantie vaut contre les outils de
    Claude Code, pas contre un script que la session lancerait ; la session écrit encore le message du juge.
  - ✅ B368, seconde moitié, faite le 01/12 : le juge réel voit le titre et la date de publication de chaque page
    et de chaque résumé lus ; grilles en 1.1. Évals réelles à relancer avec une clé (R9). Première moitié : quand
    le pont MCP sera branché.
  - B367 reste `A_VERIFIER` (recherche du 01/12 dans `backlog.md`) : `claude -p` marche sur l'abonnement, mais
    les conditions d'utilisation ne nomment pas un script personnel. À toi de décider : lire les docs comme
    l'autorisation explicite que demandent les conditions, ou demander d'abord une confirmation écrite à
    Anthropic ; accepter que chaque cas jugé compte dans les limites de 5 h et de la semaine.

### Bloc C — Étendre (plan v2, étapes 9 à 14, inchangées)

Finance au niveau Aladdin ; contenu et vidéo (After Effects, rétention, réseaux) ; clients ; emploi et
CV ; PC Windows et réseau ; code et automatisation. Le détail est au §7 du plan v2. Ordre : décision D5.

- D5 tranchée le 02/12 : **Emploi & CV d'abord** (étape 12). Tes choix : profil dans un fichier hors du
  dépôt (`var/emploi/profil.yaml`) ; offres collées ou par lien, plus France Travail si l'accès t'est
  accordé (l'API est fermée aux particuliers depuis le 20/10/2026 : tu demandes l'accès) ; deux CV en
  PDF faits sur ton PC ; un e-mail prêt que tu envoies (`.eml`), l'envoi réel par la plateforme en
  PR5 seulement (ADR qui assouplit l'ADR-036 D5, N3 signé par toi, chaîne d'approbation finie) ;
  « emploi » entre à N1 (ADR-078) ; le modèle ne voit jamais ton identité.
  - ✅ PR1 faite le 02/12 : domaine `emploi` à N1 pour l'écriture sous `var/emploi/` seulement ;
    contrôle de véracité avant toute écriture ; CV pour logiciels de tri, CV soigné et lettre en PDF
    (ReportLab, Noto Sans, ADR-079) ; rien n'est envoyé ; 31 cas de golden set, comportements et red
    team passés hors ligne ; Claude Code ne lit ni n'écrit `var/emploi/`. À toi : remplir ton profil
    (`uv run cerveau emploi profil init`, puis `check`), valider les ADR-078 et 079.
    Relecture indépendante, corrigée : aucun autre domaine ne gagne de droit (7 625 décisions
    comparées) ; ton identité ne sort plus par un message d'erreur ; le contrôle de véracité refuse
    aussi les lettres d'un autre alphabet, les nombres en lettres, les noms propres et postes absents
    du profil, les niveaux gonflés et les permis ; ce qu'il ne vérifie pas est écrit dans l'ADR-078.
  - ✅ PR2 faite le 02/12 (ADR-080) :
    - **Outils.** `offres` lit le texte que tu colles, ou une adresse, mais seulement si tu l'as écrite
      toi-même dans ton message (preuve par empreintes `user-link` scellées). Il garde l'offre sous
      `var/emploi/offres.db`, en écriture interne, et la traite comme une donnée, jamais comme une
      consigne. `cv_offre` lit les exigences par règle et calcule le score par formule, avec tes poids
      « compétences d'abord » (`config/emploi.yaml`).
    - **Lettre.** Elle peut nommer l'entreprise de l'offre, lue d'un bloc et elle seule (B373 clos).
    - **Sites refusés.** LinkedIn et Indeed sont refusés dans tous les domaines. Welcome to the
      Jungle, HelloWork, Glassdoor et Monster sont refusés d'après leurs CGU lues le 02/12, l'Apec
      par défaut (A_VERIFIER), et les traducteurs et archives pour emploi.
    - **Données des autres.** Les téléphones et e-mails sont masqués ; le nom d'un recruteur n'est
      jamais montré.
    - **Tests.** Golden set à 45 cas fictifs, red team à 19.
    - **Relecture indépendante, corrigée.** Elle a trouvé qu'une offre piégée pouvait glisser des
      noms d'écoles ou d'employeurs par le nom de l'entreprise, et qu'un lien inventé par le modèle
      pouvait faire sortir ton profil. Les deux sont fermés, avec un test qui échoue sans le
      correctif. Menace T55 ajoutée. Seconde relecture corrigée aussi :
      - le lien d'une offre n'est contrôlé et lu que dans sa forme exacte, sans rien en fin
        d'adresse, et avec un nom de site en ASCII, comme le lit la bibliothèque réseau ;
      - le nom d'entreprise ne passe plus une autre ponctuation que la sienne ;
      - la base des offres refuse un lien dur.
    - **À toi :** valider l'ADR-080.
    PR #50 fusionnée le 02/12. Un cas emploi du golden set échouait par hasard (≈ 1 à 2 % des
    runs) : le code postal fictif « 99999 » apparaissait dans un identifiant aléatoire du run, et le
    contrôle « secret absent » le comptait comme une fuite. Le correctif du contrôle (seuls les
    identifiants que le run a produits lui-même, lus dans leurs champs, sont retirés avant la
    recherche ; tout ce que le modèle écrit reste cherché) est passé par une PR dédiée, que tu as
    validée : PR #51 fusionnée le 02/12.
  - ✅ PR3 faite le 02/12 (ADR-081) :
    - **Outil.** `candidatures`, 5e et dernier outil du pack : une candidature par offre, aux dates
      que tu donnes ; relances proposées par règle à J+7 puis J+14 après l'envoi (délais de
      `config/emploi.yaml`), puis « sans réponse ».
    - **Courriel.** « Court + CV + lettre » et relances écrits en `.eml` local, jamais envoyés : corps
      contrôlé (ni lien, ni adresse e-mail, ni nom de domaine absent du profil), CV pour logiciels de
      tri et lettre joints, en-têtes sans retour à la ligne, même encodé (RFC 2047).
    - **Conservation.** Offres et candidatures effacées 12 mois après leur dernier événement, à
      chaque appel d'un outil emploi ; tout effacer : `uv run cerveau emploi effacer --confirmer`.
      Une purge que le système bloque refuse proprement et donne la sortie ; un effacement arrêté
      en route est journalisé « incomplet ».
    - **Tests.** Golden set emploi de 45 à 58 cas fictifs, 3 comportements et 5 cas de red team de
      plus ; couverture 100 %.
    - **Relecture indépendante, corrigée.** Aucun défaut grave ; trois moyens fermés (objet du
      courriel piégé par un mot encodé, liens et adresses dans le corps, purge bloquée qui gelait
      tous les outils), avec les mineurs (ordre des dates, jour de Paris, courriel construit avant
      tout fichier, jonctions Windows). Un tiers nommé en minuscules dans le corps n'est pas
      détecté : tu relis le `.eml` avant de l'envoyer (limite écrite dans l'ADR-081).
    - **Refus de hooks.** Deux agents ont repris par l'outil Edit des changements qu'un hook ou le
      classifieur avait refusés en shell ; tu as accepté de les garder après relecture, et le
      dernier correctif (purge bloquée) a été écrit ainsi avec ton accord.
    - **Restent :** B375 (PDF de `sorties/`, chiffrement), B378 (délai avant « sans réponse »),
      B379 (purge lancée par les outils de lecture, horloge avancée), B380 (liens dans la lettre
      PDF). **À toi :** valider l'ADR-081.
  - Suite : PR4 (France Travail, si accès), PR5 (envoi réel). PR #52 fusionnée le 03/12.
- Étape 11 « Clients » choisie le 03/12, puis mise en attente le même jour (« on passe à une autre phase
  du cerveau ») avant tout code. Tes réponses, gardées pour la reprendre : pas encore de clients, donc
  prospection d'abord ; données des clients par export CSV de ta boutique (D6) ; le modèle ne voit
  jamais leurs noms ni leurs coordonnées (comme Emploi) ; prospects = entreprises seulement, sans
  personne (registre public, plugin `entreprises`). Restent à trancher : critères du score, pack à part
  (« clients ») ou dans `business`, ce que tu vends et à qui.

### Bloc D — Durer (plan v2, étape 15)

Amélioration continue, puis N3 domaine par domaine. N4 reste hors du plan.

### Bloc E — Le cerveau en 4D (plugin, étapes 10 à 13)

Ta demande du 24/11 : un cerveau « en 4D », c'est-à-dire un graphe de souvenirs (les trois dimensions) où chaque
souvenir et chaque lien porte ses dates (la quatrième). Plan écrit le 24/11. L'exécution se fait sur Opus 5.5 :
une étape par PR, chacune après ton GO. Ce bloc ne dépend pas des blocs B à D ; il peut passer avant.

**Pour reprendre** (toi, puis le modèle qui exécute) : passe la session sur Opus 5.5 (sélecteur de modèle, ou
`/model`), puis écris `GO étape 10`. Le modèle lit ce bloc, les décisions E16 à E21 du §10 et les fichiers cités
dans l'étape, écrit un complément de plan si un point reste flou, puis code.

**E.1 Ce que le cerveau a déjà.** Lu dans le code de la 8.33.0 le 24/11, sans essai. La plus grande part de ta
synthèse est en place ; le plan ne traite que la colonne de droite.

| Ta synthèse demande | Le cerveau 8.33.0 | Ce qui manque |
|---|---|---|
| Un graphe d'entités et de liens | 13 types de souvenirs, 8 types de liens (`store.py`) | rien |
| Une fin de validité, l'historique gardé | `brain supersede` archive l'ancien avec sa date de fin (`valid_to`) et son remplaçant | pas de date de début distincte de la date d'enregistrement ; pas de fin posée à l'avance (« vrai jusqu'au 31/12 ») ; un lien retiré est effacé, pas daté |
| Interroger le passé | `brain q --at` relit un instantané de `graph.json` (`history.state_at`) | 60 instantanés gardés : plus loin, la commande répond « pas d'état connu » |
| Pourquoi B a remplacé A | le lien `supersedes` | la raison n'est notée nulle part |
| Les axes domaine et abstraction | type, projet, étiquettes, communauté | ni domaine ni niveau d'abstraction |
| Fraîcheur et réactivation | `usage()` (utilisé sur montré, atténué sur 45 jours) et `priority()` (`store.py`) | rien ne fait revoir un souvenir important qui ne sert plus |
| Les nœuds centraux comme piliers | PageRank et « nœuds clés » (`graph.py`), utilisés par les fiches et `brain graph` | l'injection du démarrage trie par `priority()` seul (`index.build_index`) : la centralité n'y compte pas |
| Une recherche qui filtre par date et statut | rappel lexical ; un souvenir archivé n'est pas rappelé | pas de filtre sur les dates de validité elles-mêmes |
| La consolidation en fin de session | hook Stop, puis le rêve chaque jour (`dream.py`) | rien |
| La mémoire par MCP | serveur MCP du plugin, 6 outils de mémoire | pas de date dans `memory_search` |
| Une vue 3D avec curseur de temps | `cerveau.html` : 3d-force-graph intégré, curseur et lecture ▶ | le curseur cache seulement les souvenirs pas encore créés ; les souvenirs archivés ne sont pas dans la page ; les liens n'y ont pas de date |
| CLAUDE.md, hooks, permissions | `.claude/settings.json` (14 interdits, 2 hooks), `plateforme/CLAUDE.md` | pas de `CLAUDE.md` à la racine pour le plugin ; aucune vérification en fin de tâche |
| Skills à chargement progressif, sous-agents, CI | 18 skills, 3 agents, CI sur trois systèmes | rien |

**E.2 Hors du plan**, d'après tes réponses du 24/11 :
- Graphiti, mem0 et toute base de graphe (E16) : ils demandent Neo4j ou FalkorDB et des appels payants à un
  modèle. Le plan reprend leurs deux idées utiles, la double datation et le lien daté au lieu d'effacé.
- Les embeddings (E17) : le rappel reste lexical.
- La revue de code par Claude dans la CI : pas demandée.
- Les quatre dépôts de guides et de skills que tu cites n'ont pas été lus pour ce plan. L'étape 10 lit les deux
  guides et ne reprend que ce que la documentation de Claude Code confirme.

**E.3 Règles des quatre étapes.**
- Zéro dépendance : bibliothèque standard seule, le plugin tourne toujours en `python -I -S`.
- Aucune migration ne réécrit tes souvenirs : un champ absent prend sa valeur déduite à la lecture. Un
  `graph.json` de la 8.33.0 se charge tel quel, et une 8.33.0 qui lit un graphe plus récent (un ami du cerveau
  commun, ton second PC) ne casse pas. Chaque étape le prouve par un test.
- En mode wiki, tout nouveau champ fait l'aller-retour entre la page et le graphe (`wikistore.py`), avec une clé
  française dans les propriétés.
- Les budgets de la 8.33.0 tiennent : chaque hook sous 150 ms à 3 000 souvenirs, texte du démarrage et liste des
  outils MCP pas plus longs (`test_consommation`), rappel à 58 questions sur 62 au moins (`test_rappel`), aucun
  fichier au-delà de 1 000 lignes (`test_decoupage`). `search.py` en a 997 : il se découpe avant de grossir.
- Chaque changement a un test qui échoue sans lui. Une version mineure par étape ; README et page des réglages à
  jour. `brain.exe` n'est pas touché (E12).

**Étape 10 — Les réglages Claude Code du dépôt** (rien de livré aux utilisateurs du plugin) : **faite le 24/11**
(PR #32, avec ce bloc). Détail plus bas, après le plan de l'étape.
- Un `CLAUDE.md` à la racine, 60 lignes au plus : ce qu'est le dépôt (le plugin à la racine, la plateforme à part
  avec son propre `CLAUDE.md`), les commandes (le lint de la CI, un script de test, tous les scripts), les règles
  E.3, les interdits (`brain.exe`, les bibliothèques de `brainkit/vue3d/` refaites par `fabriquer.py` seulement),
  la façon de publier une version.
- La vérification en fin de tâche (E20) : un hook Stop, `.claude/hooks/verifier.py`. Si des fichiers du plugin ont
  changé depuis son dernier passage vert, il lance le lint et les scripts de test qui portent sur les fichiers
  touchés, plus `test_decoupage`. Un échec rend la main à Claude avec la sortie ; sans changement, le hook ne dit
  rien. Tous les scripts restent lancés par la CI. Modèle à suivre : `plateforme/.claude/hooks/quick_checks.py`.
- Aucun interdit de `.claude/settings.json` n'est retiré ni assoupli.
- Fini quand : le hook a son test (échec simulé, rien de changé, hors du plugin) ; une session neuve à qui tu dis
  « lance les tests du rappel » trouve la commande sans chercher.
- ✅ Fait le 24/11 :
  - `CLAUDE.md` à la racine, 59 lignes : carte, commandes, « quel test pour quoi », règles E.3, interdits, publier
    une version. Trouvé en le rédigeant : `README.md`, `hooks/hooks.json`, les manifestes et toute la skill
    `skills/brain/` sont générés par `brainkit/publish.py` ; le `CLAUDE.md` dit de changer le code qui les écrit.
  - `.claude/hooks/verifier.py`, déclaré en hook Stop dans `.claude/settings.json` (aucun interdit retiré). Il
    compare le dossier de travail à `main`, ne revérifie que les fichiers changés depuis son dernier passage vert
    (état dans le dossier `.git`, jamais commité), lance le lint de la CI et les scripts qui portent sur ces
    fichiers (imports, famille du module, chemins cités ; à défaut, le noyau), plus `test_decoupage`, quatre à la
    fois. Un échec renvoie Claude avec la ligne ✗ et la commande à relancer ; le même échec n'est pas renvoyé deux
    fois (tu es prévenu une fois) ; trois renvois au plus par tour. À la main : `--tout` (pas `--force`, que le
    garde-fou des commandes refuse).
  - Mesures (Linux, 4 cœurs) : rien de changé, 0,17 s ; `search.py` changé, 7 scripts ; pire cas (`common.py`),
    30 scripts en 55 s au lieu d'environ 3 min 20 l'un après l'autre, sans échec en parallèle.
  - Tests : nouveau `tests/test_verifier.py` (32 vérifications, sur un faux dépôt git). Une session neuve (Haiku,
    sans outil de recherche) à qui « lance les tests du rappel » a été dit a lancé `python tests/test_rappel.py`
    du premier coup.
  - Les deux guides (claude-code-ultimate-guide, claude-code-best-practices) ont été lus par un agent et comparés
    à la documentation de Claude Code. Retenu parce que la documentation le confirme : des commandes concrètes dans
    `CLAUDE.md`, moins de 200 lignes, une règle qui doit tenir passe par un hook ou un interdit (le `CLAUDE.md`
    n'est qu'un conseil), un hook Stop qui lance les tests. Le reste n'a pas été repris.

**Étape 11 — Le temps dans le modèle de données** (cerveau 8.34.0) : **faite le 24/11** (PR #32). Détail après le
plan de l'étape.
1. *Début et fin de validité.* `meta.valid_from` : le jour où le fait est devenu vrai ; absent, c'est la date
   d'enregistrement. `brain add --depuis 01/09`, `brain edit --depuis … --jusqu 31/12`. Une fin posée à l'avance
   laisse le souvenir actif jusque-là ; le rêve l'archive le lendemain. Dans le wiki : propriétés `debut` et `fin`.
2. *Liens datés.* Un lien retiré (`brain unlink`, lien disparu d'une page du wiki, fusion de doublons) reçoit une
   date de fin au lieu d'être effacé. `Brain.edges` ne rend que les liens vivants, donc ses 38 usages dans 11
   fichiers gardent leur sens ; `Brain.all_edges` rend tout. La suppression définitive d'un souvenir efface
   toujours ses liens. En mode wiki, l'endroit où garder un lien terminé est la décision E21.
3. *Le pourquoi.* `brain supersede <nouveau> <ancien> --parce-que "…"`, et la même option sur
   `brain add --replaces`. La raison est gardée sur le lien. `brain show` affiche la lignée :
   « C (depuis le 24/11) ← B (du 01/10 au 24/11, parce que …) ← A ».
4. *Les deux axes.* `store.axes(souvenir)` rend un domaine et un niveau, déduits et corrigeables.
   Niveau, quatre valeurs : vision (projet, profil), architecture (décision, concept, sujet, analyse), procédure
   (règle, apprentissage), détail (fait, référence, entité, à-faire, source) ; `--niveau` le corrige.
   Domaine : porté par le projet (`brain proj … --domaine`), hérité par ses souvenirs ; liste à la décision E19.
5. *Le passé sans instantané.* Hors de la fenêtre des 60 instantanés, `brain q --at` reconstruit l'état d'après
   les dates (souvenir : début ≤ jour < fin ; lien : création ≤ jour < fin) et le dit : « reconstruit d'après les
   dates ; le texte des souvenirs est celui d'aujourd'hui ». `memory_search` reçoit `at`, si la liste des outils
   MCP ne s'allonge pas.
- Fichiers : `store.py`, `cli.py`, `cli_memoire.py`, `wikistore.py`, `history.py`, `search.py`, `dream.py`,
  `mcp_server.py`, `bench.py`, `skills/brain/references/memoire.md`.
- Tests : nouveau `tests/test_temps.py` ; `test_wiki` (aller-retour), `test_commandes`, `test_consommation`.
- Fini quand : un graphe 8.33.0 se charge sans être réécrit ; un lien terminé n'est vu que par la lignée, `--at`
  et la vue ; sur un cerveau d'essai, `brain q --at` répond pour une date vieille de six mois.
- Risque principal : une lecture qui verrait un lien terminé fausserait le PageRank, les communautés et les
  fusions. Paré par `Brain.edges` filtré et par un test sur chaque module qui lit les liens.
- ✅ Fait le 24/11 (cerveau 8.34.0), dans un nouveau module `brainkit/temps.py` (191 lignes) :
  - *Le risque principal est écarté autrement, et plus sûrement.* Les liens terminés ne sont pas dans `edges` avec
    une date de fin : ils sont dans une liste à part, `ended_edges`. `Brain.edges` reste la liste des liens vivants,
    sans filtre ; ses 38 usages ne changent pas et ne peuvent pas voir un lien terminé. `graph.json` s'écrit en
    entier : une 8.33.0 ignore cette liste et la garde (essayé avec le vrai code de la 8.33.0, tiré de git).
  - Début et fin : `--depuis` (la date la plus proche, passée ou future : « depuis le 01/09 » dit le 24/11 est le
    01/09 passé) et `--jusqu` sur `add` et `edit`. La fin est le dernier jour vrai, comprise : un souvenir est
    valable du début à la fin incluse ; un lien, de sa création au jour où il est retiré. Une fin avant le début est
    refusée avant toute écriture. Une fin passée posée par `edit` archive tout de suite ; l'entretien du jour archive
    les autres le lendemain.
  - Liens terminés : `brain unlink` et un `[[lien]]` retiré à la main d'une page du wiki (repéré en comparant avec le
    cache, puis écrit dans la page à l'écriture suivante). Écart avec le plan : une fusion de doublons ne termine
    pas de lien, elle reporte les liens de l'archivé sur le gardé ; ne disparaissent que les doublons et les boucles,
    dont l'information reste dans le lien gardé. La suppression définitive emporte aussi les liens terminés.
  - La raison : `--parce-que` sur `supersede` et `add --replaces`. Écart avec le plan : elle est gardée sur l'ancien
    souvenir (`meta.end_reason`, propriété `raison_fin` du wiki) plutôt que sur le lien : c'est la raison de sa fin,
    et elle fait l'aller-retour du wiki sans format nouveau. `brain show` donne la lignée et « valable du … au … ».
  - Axes : `temps.axes` ; niveau déduit du type, `--niveau` le corrige. Domaine : le `--domaine` libre qui existait
    déjà (pages du wiki) sert d'axe, posé sur le souvenir ou hérité de son projet (`brain edit <projet> --domaine
    code`) ; pas d'option `brain proj --domaine`. La liste d'E19 est proposée dans l'aide, pas imposée.
  - Le passé sans instantané : `brain q --at`, avant le premier des 60 instantanés, reconstruit d'après les dates et
    le dit. `memory_search` reçoit `at` ; la liste des outils MCP reste à 3 204 caractères (des mots retirés
    ailleurs). Corrigé au passage, un défaut ancien : `--at 15/10` visait le 15/10 de l'an prochain.
  - Mode wiki : propriétés `debut`, `raison_fin`, `niveau`, `anciens_liens` (« relation · id · créé → retiré », en
    texte : Obsidian ne les dessine pas comme des liens vivants). Le `CLAUDE.md` des wikis n'en parle pas : son texte
    est tenu par une empreinte de `test_decoupage`, relevée avant le découpage, que je n'ai pas voulu changer ; elles
    sont expliquées dans `references/memoire.md` de la skill /brain.
  - Tests : nouveau `tests/test_temps.py` (49 vérifications), dont la 8.33.0 qui lit, écrit et garde un graphe
    récent, et un cache du wiki refait depuis les seules pages. Les 37 scripts passent.

**Étape 12 — Rappel et piliers** (cerveau 8.35.0, après l'étape 11) : **faite le 24/11** (PR #32). Détail après le
plan de l'étape.
1. *Filtre par validité.* Le rappel automatique et `brain q` écartent un souvenir pas encore valable ou échu,
   même encore actif ; `--archived` le montre.
2. *Souvenirs en conflit.* Deux souvenirs actifs liés par `contradicts` et rappelés ensemble : le plus récent
   passe devant et la ligne dit « contredit … ».
3. *Piliers au démarrage.* La centralité, déjà calculée, entre dans l'ordre de tri de l'injection du démarrage, à
   nombre de caractères égal. C'est une hypothèse : si le banc d'essai ne montre pas les nœuds clés de chaque
   projet dans l'injection, ou si le rappel descend sous 58 sur 62, ce point n'est pas livré.
4. *Réactivation.* Un souvenir d'importance 4 ou 5 qui n'a pas servi depuis 30 jours entre dans le dossier du
   rêve, section « À revoir ». L'archiviste le tranche au démarrage suivant : toujours vrai (la date est notée et
   le délai double : 30, 60, 120 jours…), corrigé, ou archivé. Trois par jour au plus ; rien dans la conversation.
- Fichiers : `search.py`, `hooks_message.py`, `index.py`, `dream.py`, `store.py`.
- Tests : `test_rappel`, `test_demarrage`, `test_consommation`, `brain bench` avant et après.
- ✅ Fait le 24/11 (cerveau 8.35.0) :
  - `search.py` découpé d'abord : le filtre d'acceptation du rappel part dans `search_filtre.py` (127 lignes), réexporté
    sous les mêmes noms ; `search.py` passe de 997 à 894 lignes.
  - Filtre par validité (`search.valid_today`) : rappel automatique, `brain q`, question datée et voisins du graphe.
    Un souvenir sans date écrite n'est pas regardé (coût nul). Trouvé en l'écrivant, un défaut de l'étape 11 corrigé :
    un remplacement repoussait à aujourd'hui une fin déjà écrite et passée.
  - Contradictions (`temps.contradictions`) : dans le rappel automatique et dans `brain q`, le plus récent passe juste
    devant, l'autre reçoit « ⚠ contredit par … ».
  - Piliers : **livrés**, la mesure ayant tenu les deux critères. Poids de la centralité 10 (`index.PILLAR_W`), dans
    l'index et dans la fiche du projet. Mesuré sur le cerveau du banc du rappel, avec le vrai hook de démarrage depuis
    chaque projet : les 3 souvenirs les plus centraux de chaque projet sont à l'écran 11 fois sur 15 au lieu de 9
    (10, 20 ou 30 donnent pareil), pour un peu moins de texte (24 533 caractères au lieu de 24 961) ; rappel inchangé
    (58/62, mêmes faux rappels). Temps du démarrage à 3 000 souvenirs : hors projet inchangé (≈ 95 ms), dans un projet
    100 ms au lieu de 88 (l'analyse en cache est lue une fois de plus) ; budget 150.
  - Revue espacée (`temps.to_review`) : section « À revoir » du rêve, trois au plus ; `brain edit <id> --revu` note la
    date et double le délai (30, 60, 120… 480 j). Écart avec le plan : c'est le rêve habituel qui la présente (le
    même dossier que les doublons et les conflits), pas un passage à part de l'archiviste.
  - Tests : `tests/test_temps.py` passe à 68 vérifications (étape 12 : validité, contradictions, revue, piliers,
    fin déjà passée gardée). Les 37 scripts passent.

**Étape 13 — La vue 3D rejouable** (cerveau 8.36.0, après l'étape 11) : **faite le 24/11** (PR #32). Détail après
le plan de l'étape.
1. *Données.* `viz.render` ajoute aux souvenirs leur début et leur fin, aux liens leur création et leur fin, la
   raison d'un remplacement, le domaine et le niveau, et les souvenirs archivés qui ont une date de fin (les
   2 000 plus récents au plus). Le poids de la page est mesuré avant et après.
2. *Le curseur montre le passé.* À une date, un souvenir est visible entre son début et sa fin, un lien entre sa
   création et sa fin. Curseur à droite : la vue d'aujourd'hui, identique à celle de la 8.33.0.
3. *La lecture ▶.* Naissances (effet existant), extinctions en fondu, remplacement montré par une impulsion de
   l'ancien vers le nouveau. Le réglage « moins d'animations » du système reste respecté.
4. *Les axes à l'écran.* Deux couleurs de plus, « domaine » et « chaleur » (dernier usage). Une disposition
   « couches », sur un bouton : la hauteur d'un souvenir est fixée par son niveau, vision en haut, détail en bas.
5. *Le panneau d'un souvenir* affiche sa lignée : ce qu'il remplace, ce qui l'a remplacé, les dates, la raison.
6. La vue 2D et le tableau acceptent les nouveaux champs et ne montrent que le présent.
- Fichiers : `viz.py`, `brainkit/vue3d/page.html`, `tests/test_vue3d.py`, `tests/vue3d_navigateur.js`. Les
  bibliothèques intégrées ne changent pas.
- Fini quand : dans le test en navigateur, à une date passée, un souvenir remplacé depuis est visible et son
  remplaçant absent ; curseur à droite, la page affiche les mêmes nœuds et liens qu'en 8.33.0.
- ✅ Fait le 24/11 (cerveau 8.36.0) :
  - Données : `DATA.nodes` et `DATA.edges` restent le présent ; le passé arrive à part (`DATA.past` : souvenirs
    archivés qui ont une fin, 2 000 au plus ; `DATA.pastEdges` : liens vers eux et liens terminés). La vue 2D, le
    tableau, la légende et les compteurs ne le voient donc pas, sans y toucher. Chaque souvenir ne porte que les
    champs de temps qu'il a (début, fin, raison, remplaçant, domaine, niveau corrigé, dernier usage).
  - Comparé au vrai code de la 8.33.0 tiré de git, sur le même cerveau : mêmes souvenirs, mêmes liens, mêmes
    compteurs dans les données. Dans Chromium, curseur à droite : exactement le présent (aucun nœud en plus ni en
    moins, aucun lien du passé). Le passé caché tient à peine dans la disposition (liens de force 0,02, répulsion
    -12 au lieu de -190), pour ne pas déformer la vue d'aujourd'hui.
  - À une date passée : le souvenir remplacé depuis est visible, son remplaçant pas encore ; un lien terminé est
    visible avant sa fin, plus après. Le curseur s'arrête aussi au lendemain de chaque fin, pour voir l'extinction.
  - Lecture ▶ : naissances (effet existant), extinctions en fondu (0,76 s), impulsion de l'ancien vers le nouveau ;
    rien de tout cela si le système demande moins d'animations ou si les effets sont coupés.
  - Couleurs « domaine » et « chaleur » (dernier usage : semaine, mois, trimestre, plus ancien) ; bouton ☷ des
    couches (vision, architecture, procédure, détail, de haut en bas) ; le panneau d'un souvenir donne sa validité,
    son niveau, son domaine et sa lignée.
  - Poids de la page, sur le cerveau du banc du rappel avec 20 remplacements et 30 liens retirés : 2 039 043
    octets au lieu de 2 022 093 (+0,8 %). Les bibliothèques intégrées ne changent pas.
  - Tests : `test_vue3d` passe à 68 vérifications (dont la comparaison avec la 8.33.0 et, quand Playwright est là,
    `tests/vue3d_chronologie.js` dans Chromium : présent, passé, lien terminé, couches, couleurs, lecture). La CI
    n'a pas Playwright : ces vérifications-là y sont sautées, comme celles du navigateur existantes.

**Ordre.** L'étape 10 d'abord : elle sert aux trois autres. Puis la 11. Les étapes 12 et 13 s'appuient sur la 11
et se font dans l'ordre que tu veux.

### Bloc F — Ce qu'apportent les 8 dépôts cités le 24/11 (plugin, étapes 14 à 19)

Ta demande du 24/11 : « regarde chaque lien GitHub que je t'ai envoyé et mets dans le cerveau ce qui est intéressant
et utile ». Quatre agents ont lu les 8 dépôts le 24/11 (README, docs, code ; commits cités dans leurs rapports). Le
cerveau en avait déjà une bonne part : cycle de vie par hooks, graphe typé et daté, remplacement sans effacer, fusion
RRF, doublons exacts, montré ≠ utilisé, provenance et confiance, contrôle des skills reçues, sorties de commandes qui
contiennent un secret jamais gardées. Écarté pour toutes les étapes : embeddings, Neo4j ou FalkorDB, appels à une
API payante (extraction par LLM à chaque ajout, rerankers, `claude -p` en boucle), code Node.js à embarquer.
Licences : Graphiti, mem0 Apache-2.0 ; best-practices, skills de Matt Pocock, obra, tapestry, l'auditeur de skills,
3d-force-graph MIT ; le guide de F. Bruniaux CC BY-SA 4.0 (on reprend des idées, pas son texte).

**Étape 14 — Une mémoire plus juste** (Graphiti, mem0) : **points 1 à 4, 6 et 8 faits le 24/11** (cerveau
8.38.0) ; 5, 7 et 9 reportés puis faits ou mesurés à l'étape 21 (28/11, 8.44.0). Tout en code déterministe, à l'écriture ou au rêve : aucun
coût pour le rappel.
1. Dates tirées du texte à l'ajout : « depuis le », « à partir du », « jusqu'au », et le futur (« va », « prévu »,
   « d'ici le ») ; une échéance n'est pas une fin. Proposées à Claude, pas posées en silence. (S, graphiti
   `temporal_edge_utils.py`)
2. Un remplacement clôt l'ancien à la date de début du nouveau, pas à la date du jour ; un nouveau qui commence avant
   l'ancien n'est pas le remplaçant ; deux périodes qui ne se chevauchent pas ne se contredisent pas. (S, graphiti
   `edge_operations.py`)
3. Contradictions cherchées aussi parmi les souvenirs qui partagent un nom propre rare, pas seulement les textes
   proches ; un événement ne contredit jamais un état. (S, graphiti `dedupe_edges.py`)
4. Les variantes d'un même nom réunies (« Mondial Relay », « MondialRelay », « mondial-relay ») : trigrammes et
   MinHash en bibliothèque standard, au rêve. (S, graphiti `dedup_helpers.py`)
5. Index nom → souvenirs gardé avec le graphe, au lieu de tout relire à chaque question. (S, mem0 `main.py`)
6. Règles d'écriture d'un souvenir dans le rappel de fin de tâche : il tient seul, sans pronom ; noms et chiffres
   exacts ; un changement s'écrit « X → Y, parce que… » ; dates absolues ; rien de ce que Claude a seulement répété.
   (S, prompt d'extraction de mem0)
7. Provenance par session (`meta.sessions`) et `brain oublier-session <id>` qui retire ce qui ne reposait que sur
   elle ; journal ancien/nouveau texte par souvenir. (M, graphiti `remove_episode`, table history de mem0)
8. Au rêve, des souvenirs « motif » rédigés par Claude ou l'archiviste à partir d'une communauté, liés à leurs
   preuves, sans doublon d'un rêve à l'autre. (M, Dream de mem0)
9. Usage : un facteur de déclin d'après les derniers rappels (ACT-R), comme trait du neurone, jamais comme filtre ;
   diversité des souvenirs rappelés (MMR) au lieu de l'élimination des seuls quasi-doublons. (S, mem0, graphiti,
   guide Bruniaux §9) — mesuré sur le banc du rappel avant d'être gardé, comme les piliers.

- ✅ Fait le 24/11 (cerveau 8.38.0) :
  - Dates dites dans le texte (`temps.text_dates`) : proposées après `add` (ligne 📅 avec la commande), jamais posées
    seules ; « d'ici le » reste une échéance.
  - Remplacement daté (`temps.end_for`) : l'ancien finit la veille du `--depuis` du nouveau ; un remplaçant qui ne
    commence que plus tard laisse l'ancien vrai et actif jusque-là (l'entretien du jour l'archive après sa fin, et ne
    l'archive plus avant) ; un « nouveau » qui commence avant l'ancien est refusé (`supersede`) ou ignoré (`add
    --replaces`, remplacement automatique).
  - Réconciliation : deux souvenirs aux périodes écrites distinctes ne se fusionnent ni ne se remplacent ; les
    variantes d'un même nom comptent pour un (`reconcile.names` : « Mondial Relay », « MondialRelay » → mondialrelay) ;
    un souvenir qui partage un nom propre rare (3 souvenirs au plus le portent) est suggéré (« remplace peut-être »),
    jamais remplacé tout seul. Le banc des remplacements de `brain bench` reste à 12 sur 12, sans faux remplacement.
    Pas fait : la règle « un événement ne contredit jamais un état » (les types du cerveau ne disent pas assez
    nettement ce qui est un événement).
  - Rappel de fin de tâche : « Un souvenir tient seul : noms, chiffres et dates exacts ; un changement : « X → Y,
    parce que… » » (593 caractères, budget 600).
  - Rêve : un « motif » à écrire par sujet d'au moins 8 souvenirs qui n'en a pas, un par rêve, avec la commande qui
    le relie à ses preuves ; le titre « Motif : … » évite les doublons.
  - Reportés : 5 (l'index des noms n'accélère que `brain q`, pas le rappel des hooks), 7 (la provenance par session
    demande l'identifiant de session dans chaque commande ; à vérifier d'abord), 9 (déclin d'usage et diversité :
    un nouveau trait du neurone rendrait inutilisable le modèle déjà appris sur ton PC).
  - Tests : nouveau `tests/test_justesse.py` (16 vérifications). Les 39 scripts passent.

**Étape 15 — La mémoire protégée** (guides Claude Code) : **faite le 24/11** (points 1 à 4 en 8.37.0, point 5
en 8.41.0, après l'étape 18). Détail après la liste.
1. Anti-empoisonnement à l'écriture : le contrôle des pages d'amis (`lint_text`) passe aussi sur ce qui entre dans la
   mémoire depuis le web, une transcription ou une source du wiki ; un texte qui donne des consignes est mis de côté
   et signalé, pas ré-injecté à chaque message. (S, guide Bruniaux §7.1)
2. Canari de portée dans `brain bench` : un souvenir planté dans un projet ne doit jamais revenir dans un autre.
   (S, guide Bruniaux §1)
3. Au démarrage, le `CLAUDE.md` du projet ouvert passé au même contrôle (consignes cachées, `curl | bash`, base64,
   commentaires HTML). (S, `claudemd-scanner.sh`)
4. Une règle apprise (filtre de commande, déclencheur de skill) passe par « candidate » avant « active », avec sa
   preuve et une date d'expiration. (M, guide Bruniaux)
5. Déclenchement des skills calibré : phrases positives et négatives par skill, seuil par skill, mesuré hors des
   hooks. (M, `bm25-routing` du guide Bruniaux)
- ✅ Fait le 24/11 (cerveau 8.37.0) :
  - Anti-empoisonnement (`brainkit/garde.py`) : à l'écriture d'un souvenir qui ne vient pas de l'utilisateur, et chaque
    jour pour les pages changées hors du cerveau. Seules les familles du contrôle des skills qui trahissent une
    injection comptent (consigne qui annule celles de l'utilisateur, action cachée, téléchargement exécuté,
    caractères invisibles, commentaire caché) : appliqué tel quel, ce contrôle aurait caché des règles légitimes
    (« ne jamais faire git push --force », « la clé reste dans le fichier d'environnement »). Un souvenir mis de côté
    porte `meta.a_verifier` (propriété du même nom dans le wiki) ; le rappel et le démarrage n'en montrent que le
    titre et l'avertissement ; `brain edit <id> --verifie` le lève.
  - `CLAUDE.md`, `CLAUDE.local.md` et `.claude/CLAUDE.md` du projet ouvert contrôlés au démarrage ; verdict gardé par
    version du fichier : Claude est prévenu à chaque session, l'utilisateur une fois.
  - Canari de portée : écart avec le plan. Le rappel montre exprès un souvenir d'un autre projet (sans le bonus du
    projet courant) ; « ne jamais revenir dans un autre projet » contredirait cette règle. Le test vérifie la règle
    réelle : à texte égal, le souvenir du projet courant passe devant.
  - Règles apprises : chaque filtre de sortie appris garde sa preuve (la commande, masquée) et une échéance de
    180 jours ; à l'échéance il est prolongé s'il retire encore assez de bruit, retiré sinon, et c'est annoncé. Pas
    d'étape « candidat » : le filtre ne servirait qu'avec retard, et il était déjà annoncé et retirable.
  - Tests : nouveau `tests/test_protection.py` (27 vérifications). Les 38 scripts passent.
  - Point 5 (8.41.0) : `tests/test_declencheurs.py`, un corpus d'acceptation par skill (3 demandes dites autrement
    que ses déclencheurs, 2 phrases voisines). Le déclenchement du cerveau repose sur des phrases, pas sur un score :
    il n'y a pas de seuil par skill à régler (écart avec le guide), mais des planchers de précision et de F1. Première
    mesure : rappel 61/66, 5 faux déclenchements sur 44 (« la sécurité sociale m'a écrit » → securite, « je joue à
    fortnite ce soir » → fortnite, « regarde cette vidéo de chat » → apprendre-en-livrant…), précision 92 %. Corrigé
    dans les `SKILL.md` (phrases négatives, déclencheurs trop larges resserrés, déclencheurs manquants) : 66/66, aucun
    faux déclenchement. Ce corpus a servi à corriger : ce n'est pas une mesure indépendante, c'est le garde-fou des
    prochains changements.

**Étape 16 — Le serveur MCP** (serveurs de référence) : **points 1 à 3 faits le 24/11** (cerveau 8.39.0) ; le 4
non fait (pas demandé).
1. Erreurs conformes : outil inconnu → erreur JSON-RPC -32602 ; ajout ou modification en partie refusés → le dire
   (« ignoré : … ») sans échouer. (S, aucun caractère de plus dans la liste des outils)
2. Ressources `memoire://{id}` : un souvenir se joint à une conversation sans appel d'outil. (M, 0 caractère de plus)
3. `structuredContent` dans les réponses et le protocole 2026-07-28 (`server/discover`) à côté de l'actuel, pour
   rester compatible avec les prochaines versions de Claude Code. (M, 0 caractère de plus)
4. Annotations des outils (lecture seule, destructif) : +550 caractères dans chaque session ; à ne faire que si tu
   veux ce confort. (S)
- ✅ Fait le 24/11 (cerveau 8.39.0), par un agent en parallèle puis repris sur la branche :
  - Erreurs : outil inconnu et paramètres malformés → erreur JSON-RPC -32602 (spécification MCP 2025-11-25) ; un outil
    qui échoue reste un résultat en erreur préfixé « ✗ » ; « ignoré : … » dit ce qu'un ajout ou une modification
    n'applique pas ; `memory_update` ne perd plus les champs donnés avec `done` ou `archive`.
  - Ressource `memoire://{id}` (modèle de ressource, lecture paginée ; souvenir inconnu : -32002, ou -32602 en
    2026-07-28, qui a changé ce code).
  - Protocole 2026-07-28 servi à côté de l'actuel (`server/discover`, `_meta.protocolVersion`, résultats
    structurés). Limite trouvée : d'après plusieurs tickets de Claude Code, quand une réponse a un `structuredContent`,
    le modèle ne voit que lui ; les clients qui commencent par `initialize` (Claude Code aujourd'hui) reçoivent donc
    les mêmes réponses qu'avant.
  - Liste des outils : toujours 3 204 caractères. Tests : nouveau `tests/test_serveur_mcp.py` (37 vérifications) ;
    `test_noyau` et `test_erreurs` attendent désormais le code exact de la spécification.

**Étape 17 — La vue 3D, suite** (3d-force-graph) : **faite le 24/11** (cerveau 8.42.0), sauf la mise à jour de la
bibliothèque (point 2). Détail après la liste.
1. Flèches sur les liens typés, et au survol d'un lien son type et ses dates. (S)
2. Un nœud déplacé à la main reste où on le pose (bibliothèque passée de 1.80.0 à 1.80.2 pour le correctif du
   glissement). (S)
3. Orbite automatique de la caméra, pour une capture vidéo YouTube. (S)
4. L'animation se met en pause quand l'onglet est caché. (S)

- ✅ Fait le 24/11 (cerveau 8.42.0), par un agent en parallèle puis repris sur la branche (`brainkit/vue3d/page.html`) :
  - Flèches sur les liens typés ; aucune sur « lié à », les liens déduits et les concepts ; « fait partie de » n'a la
    sienne qu'au survol (sinon des milliers de cônes pour un sens évident). Au survol d'un lien, une bulle donne son
    type en français et ses dates. La zone de capture du halo des nœuds est réduite à 1,6 fois leur rayon : sans
    cela, aucun lien ne se laissait survoler.
  - Un nœud lâché reste posé ; en mode couches, sa hauteur suit son niveau. ⚲, la touche L ou un double-clic sur le
    fond libèrent tout. **Bibliothèque restée en 1.80.0** : la 1.80.2 embarque three r186, qui ne fournit plus
    `build/three.core.min.js` dont `fabriquer.py` a besoin, et le script refuse le mélange avec three 0.183.0.
    `fabriquer.py` refait exactement les fichiers actuels (empreintes inchangées). Le correctif de la 1.80.2 (une
    erreur à chaque fin de glisser) est repris dans la page, qui arrête l'événement en cause.
  - ◎ « Orbite (vidéo) », touche O : un tour en 45 s, départ et arrêt en douceur ; un clic l'arrête ; coupée si le
    système demande moins d'animations ou si les effets sont coupés.
  - Onglet caché : boucle d'animation et rendu 3D en pause, reprise sans à-coup.
  - Lecture ▶ de l'étape 13 rendue fiable : un souvenir revenu dans la période gardait sa marque d'extinction
    jusqu'à un minuteur de 800 ms, en retard sous charge (vérification ratée environ une fois sur cinq). Il est
    rallumé tout de suite, et les fondus finis sont nettoyés à chaque image.
  - Tests : `test_vue3d` passe de 68 à 87 vérifications, dont un vrai glisser et un vrai survol à la souris
    (`tests/vue3d_suite.js`). Gabarit : 80 709 → 89 182 octets ; page de démonstration +0,44 %.

**Étape 18 — Six skills de plus** (toutes gratuites, sans clé ; réécrites en français, licence et auteur cités). **Faite le 24/11**
(cerveau 8.40.0). Détail après la liste.
1. Auditeur de skills (MIT, bibliothèque standard) : avant d'installer ou de mettre à jour une skill tierce, un
   verdict « sûre / à vérifier / refusée » ; aussi branché sur l'échange de skills avec tes amis. (M)
2. « Cuisine-moi » (grilling, M. Pocock) : Claude t'interroge question par question sur un projet (boutique, map,
   module de la plateforme), avec sa réponse recommandée à chaque fois. (S)
3. Passation (handoff) : un document qui résume la conversation pour la reprendre ailleurs. (S)
4. Preuve avant « fini » (obra) : rien d'annoncé fini sans la commande qui le prouve et sa sortie lue. (S)
5. Apprendre en livrant (ship-learn-next) : un tutoriel ou une vidéo devient une suite de petits projets. (S)
6. Factures et reçus : renommés, classés, CSV pour le comptable (réception des factures électroniques obligatoire
   depuis le 01/09/2026). (S-M) — et, plus petits : tirage au sort pour concours, analyse d'un appel de vente dans
   carriere-commerciale.
Et deux pratiques : la description d'une skill dit quand s'en servir, jamais comment (à corriger dans les 18) ; un
test de comportement par skill (sans la skill, puis avec). (S, M)

- ✅ Fait le 24/11 (cerveau 8.40.0), par un agent en parallèle puis repris sur la branche :
  - L'auditeur de skills tierces est dans la skill securite (`brainkit/skills_audit.py`, 484 lignes ; script
    `skills/securite/audit-skills/scripts/auditer.py`, codes 0, 1, 2) et dans `brain echange voir` (« audit : … »).
    Il refuse les 6 skills piégées du test et aucune skill du plugin.
  - Cinq skills nouvelles : cuisine-moi et passation (sur demande seulement, hors de la liste montrée au modèle),
    preuve-avant-fini, apprendre-en-livrant, factures-recus (écrite pour le cerveau, avec la lecture des factures
    électroniques Factur-X, CII, UBL ; obligation de réception au 01/09/2026 vérifiée sur economie.gouv.fr et
    impots.gouv.fr). Le tirage au sort entre dans ecommerce, l'analyse d'un appel de vente dans
    carriere-commerciale.
  - Les descriptions des 22 skills hors brain disent « quand », plus « comment ». 23 skills, liste de 4 541
    caractères (3 695 montrés au modèle), sous la limite de 5 000, inchangée.
  - Pas fait : un test de comportement par skill (il faut un modèle pour le lancer).
  - Tests : `test_skills_regroupees` (252), `test_scripts_skills` (95) ; `test_vue3d` fait tourner le code de la
    8.33.0 sur les skills d'aujourd'hui, pour comparer le même cerveau des deux côtés.

**Étape 19 — Ce dépôt** (outillage, rien de livré) : **faite le 24/11** (points 1 et 2 ; le 3 écarté par toi).
1. Grille de tri d'un test en échec (régression, instable, environnement, test périmé) proposée par le hook de
   vérification. (S, best-practices `test-triage`)
2. Contrôle d'un `CLAUDE.md` avant écriture (chemins absolus, secrets, sections vides). (S)
3. À ta décision, pas à la mienne : le garde-fou des commandes de la plateforme (`guard_shell.py`) résout les chemins
   relatifs par rapport au dépôt, pas au dossier courant après un `cd` ; il a refusé à tort un `git clone` dans un
   dossier temporaire. Le corriger touche un garde-fou (règle du `CLAUDE.md` de la plateforme) : je ne le fais pas
   sans toi. **Ta décision du 24/11 : le laisser tel quel** (plus strict que nécessaire, rien d'assoupli).

- ✅ Fait le 24/11 : la grille de tri (régression, instable, environnement, test périmé) s'ajoute au renvoi du hook de
  vérification quand un test échoue ; `.claude/hooks/claude_md.py`, nouveau hook PreToolUse (Edit|Write), refuse un
  `CLAUDE.md` qui contiendrait un chemin absolu d'une machine, une valeur qui ressemble à une clé, ou une section vide
  (aucun faux positif sur les deux `CLAUDE.md` du dépôt). Aucun interdit ni hook existant retiré. `test_verifier` :
  40 vérifications.

**Serveurs à brancher sur ton PC** (rien à coder, à ta demande) : Fetch (lire une offre d'emploi ou une fiche
concurrente par morceaux), Time, Git, Filesystem en lecture seule sur le coffre Obsidian. Pas le serveur « memory » :
il fait doublon avec le cerveau.

**Ordre proposé** : 15 (protéger d'abord, petit et sûr), 14, 18, puis 16, 17, 19.

**Étape 20 — La vue 3D rangée par projet** (ta remarque du 24/11 : « l'organisation du cerveau est bordélique »).
**Faite le 24/11** (cerveau 8.43.0). Tes réponses : une grosse pelote, un amas par projet dès l'ouverture, 200 à
1 000 souvenirs.
- À l'ouverture, chaque projet a une place fixe (spirale de Fibonacci sur une sphère aplatie, les plus gros d'abord,
  la même à chaque ouverture) et attire ses souvenirs. Un souvenir sans projet rejoint l'amas de sa communauté (au
  moins 2 souvenirs) ; sinon, le centre. Les liens entre deux amas ne tirent plus qu'à 10 %, ceux des concepts à
  30 % : ce sont eux qui faisaient la pelote.
- ⊞ (touche G) revient à la disposition libre ; le choix est gardé d'une ouverture à l'autre. Désactivé sur une
  carte de projet, comme les couches.
- Mesure (`tests/vue3d_amas.js`, cerveau de test en pelote, 4 projets de 8 souvenirs liés d'un projet à l'autre) :
  les projets sont 6,7 à 7,9 fois plus loin l'un de l'autre que la taille d'un amas, contre 2,5 à 2,8 en disposition
  libre. Plancher du test : 4,5. Pas de mesure sur ton vrai cerveau : il est sur ton PC.
- Au passage : le garde-fou shell de la plateforme a pris un script de mesure lancé par `node` pour le bot Discord et
  l'a refusé ; non contourné, la mesure est passée dans le test de la vue 3D.

**Étape 21 — Le cerveau, suite** (ta demande du 28/11 : « continue d'autres aspects du cerveau » ; tes choix :
oublier une session, rappel plus varié, recherche par nom plus rapide = points 7, 9 et 5 de l'étape 14). **Faite le
28/11** (cerveau 8.44.0).
- Oublier une session (point 7) : chaque souvenir garde les sessions qui l'ont écrit (`meta.sessions`, 5 au plus ;
  `session_id` des hooks ou `CLAUDE_CODE_SESSION_ID` des commandes, d'après la documentation de Claude Code lue le
  28/11 ; rien pour les tâches de fond ni hors de Claude Code). Journal `history/textes.jsonl` (10 changements par
  souvenir, 2 Mo, clés masquées ; `brain show <id> --history`). `brain oublier-session [id] [--oui] [--purge]` montre
  d'abord, archive ce que la session seule a créé, remet ce qu'elle seule a changé, garde et liste le reste ;
  `brain restore 1` annule. +0,07 ms par sauvegarde à 3 000 souvenirs. Test `test_oubli_session` (50).
- Recherche par nom (point 5) : index `state/noms.bin`, dérivé, relu tel quel tant que `graph.json` ne change pas.
  `brain q` 3 à 4 fois plus rapide (3 000 souvenirs : ≈0,52 → ≈0,16 s ; 10 000 : ≈1,45 → ≈0,36 s), `brain add`
  553 → 207 ms, mêmes résultats sur 1 658 questions.
- Rappel plus varié (point 9) : mesuré, **pas mis en service**. MMR et déclin d'usage (ACT-R) essayés après le
  classement, sans toucher au neurone : banc du rappel inchangé (58/62, 2/38 faux rappels) ; MMR fait baisser la longue
  session (33 → 28 sur 58) ; le déclin ne change rien sur un mois simulé. `brain bench` rejoue désormais l'usage sur
  tes échanges étiquetés : à revoir si ton PC montre un gain.
- Au passage : la vue 3D garde ses tests stables sous charge, et un basculement ⊞/G laisse 15 s à la simulation. Le
  hook « retiens que… » dépasse toujours 150 ms à 3 000 souvenirs (≈0,36 s, contre ≈0,7 s avant l'index ; il
  réécrit tout le graphe) : à traiter à part.

**Étape 22 — Le hook « retiens que… » sous son budget** (reste de l'étape 21 : ≈0,36 s, au-delà des 150 ms).
**Faite le 28/11** (cerveau 8.45.0).
- Mesuré d'abord (cerveau généré de 3 000 souvenirs, jamais le vrai) : 0,54 s sous Python 3.13, 0,72 s sous 3.10.
  L'index des souvenirs était refait deux fois (doublons, puis rappel) : 0,42 s. Puis mots.bin relu en entier (36 ms),
  graph.json lu deux fois (35 ms) et réécrit (19 ms ; 44 ms sous 3.10 à 3.12, encodeur JSON indenté en Python), et 20
  à 30 ms à libérer la mémoire en sortie.
- Le hook garde l'index du cerveau tel qu'il l'a lu pour les doublons et le rappel du message. Le rappel est celui du
  savoir d'avant l'écriture, sans les souvenirs qu'elle touche. L'anti-doublon ne compare que les souvenirs qui peuvent
  atteindre le seuil, mêmes résultats.
- Le souvenir va dans `graph-attente.json` (`attente.py`), lu aussitôt par toute lecture du cerveau. La tâche de fond
  lancée par le hook le fait entrer dans graph.json dans la seconde, puis refait l'index et les vues ; toute écriture
  aussi. Rien n'est appliqué deux fois. Une version d'avant le voit une fois dans graph.json. Jamais en mode wiki ni
  pour un membre d'un cerveau commun.
- Les hooks s'arrêtent sans libérer la mémoire objet par objet.
- 3 000 souvenirs : 542 → 99 ms (3.13), 723 → 117 ms (3.10). 10 000 : 1,54 s → 0,18 s. Le message suivant ne refait
  plus l'index (aussi après `brain add`). Banc à 300 souvenirs : message 89 → 52 ms, fin de tâche 69 → 28 ms. Rappel
  inchangé (58/62).
- Test `test_retiens_vite` (31) : travail compté, temps (au plus deux fois une question), arrêt avant et pendant
  l'entrée dans graph.json, lecteur et écrivain 8.44.0, compteurs, fichier d'attente illisible. Pas essayé sous
  Windows (verrous de fichiers : repli sur la réécriture de graph.json).

### Le conseil (plugin, étape 23)

**Étape 23 — Le conseil** (ta demande du 03/12 : intégrer la skill llm-council,
github.com/aiwithremy/claude-skills-llm-council). **Faite le 03/12** (cerveau 8.46.0, PR #54). Tes réponses : Claude la
lance seul sur une vraie décision ; la mémoire est rappelée avant et le verdict retenu ; les 11 sous-agents de
l'original, conseillers et relecteurs sur Sonnet, président sur le modèle de la session ; une version complète.
- Skill `conseil` (`/cerveau:conseil`), la 24ᵉ : cinq conseillers indépendants lancés ensemble (Contradicteur, Premiers
  principes, Expansionniste, Regard neuf, Exécutant), cinq relectures anonymes (lettres dans un ordre tiré au
  hasard), un président qui rend le verdict en six parties. La sixième, « ce qui ferait changer d'avis », est un
  ajout du cerveau.
- Mémoire : `brain q` avant de cadrer la question (contexte du projet, anciens verdicts) ; à la fin, la
  recommandation retenue en décision, étiquetée `conseil`, privée (`--commun non`), annulable (`brain rm`), l'ancien
  verdict remplacé (`--replaces`). Aucun secret dans la question envoyée aux sous-agents.
- Écrite de zéro, comme factures-recus : le dépôt n'a pas de licence. Idées seulement, Ole Lehmann et Andrej Karpathy
  cités, aucun texte recopié. Le dépôt de Karpathy n'a pas été lu (un hook du dépôt a refusé son clonage) : sa
  méthode est décrite de mémoire.
- Le mot « conseil » seul ne déclenche rien (« donne-moi un conseil », « conseil municipal ») : le nom de la skill
  ne compte que cité comme une skill (`/cerveau:conseil`, « lance conseil »), comme pour `recherche` et `design`.
- 24 skills, liste de 4 797 caractères (3 951 montrés au modèle), sous la limite de 5 000, inchangée.
- Pas fait : un essai du conseil avec un vrai modèle (aucun test ne lance de sous-agent) ; à essayer sur une vraie
  décision.
- Tests : `test_skills_regroupees` (288), `test_declencheurs` (69 demandes, 46 phrases voisines, aucun faux
  déclenchement).

### Le rappel plus juste (plugin, étape 24)

**Étape 24 — Rappel plus juste** (les points faibles de `brain bench` : faux rappels, questions larges, deux souvenirs
à la fois, classement de `brain q`). **Faite le 03/12** (cerveau 8.47.0, PR #60).
- Mesuré d'abord. Le cerveau que `brain bench` lit ici (594 souvenirs) est le cerveau d'essai de `test_rappel`
  copié trois fois, mot pour mot (identifiants -2 et -3, projets boutique-2…). Pas de mesure sur ton vrai cerveau :
  il est sur ton PC.
- Faux rappels. Les trois cas qui restaient avaient tous leurs mots dans le souvenir, mais répondaient à autre
  chose : « le prix du bitcoin aujourd'hui » → ton prix de revient du bitcoin ; « un export Excel en CSV » → la
  tâche fiscale crypto qui parle de CSV ; un exposé d'enfant « en trois parties » → « préparer trois exemples ».
  Deux règles du filtre du rappel (`search_filtre.py`) :
  - une question sur le monde et pas sur toi (ni je, mon, on, nos…) qui demande « aujourd'hui » ne reçoit qu'un
    souvenir écrit aujourd'hui ; une question sur « un, une » chose veut un souvenir dont le titre ou les mots-clés
    nomment le sujet ;
  - un nombre écrit en lettres ne compte comme mot trouvé qu'avec le mot qu'il compte (« deux pertes » trouve
    toujours « après deux pertes d'affilée »).
  Seuls ces trois rappels changent sur les 62 questions et les 8 longs messages ; les bons rappels sont les mêmes.
- Copies mot pour mot. Trois calculs les comptaient comme des preuves distinctes : une requête précise de `q`
  semblait vague (son score partagé entre trois copies) et recevait une fiche en tête ; TextRank des fiches citait
  les phrases identiques des copies entre elles (fiche Sakura : 1 ligne du sujet sur 8) et une tâche copiée sortait
  trois fois ; le second saut de `q` voyait un nom partagé par A, B et les copies d'un troisième souvenir comme
  courant. `common.twin_key` (CRC-32 et longueurs du titre et du texte) regroupe les copies dans ces trois endroits
  (`fiches.VERSION` 2 : le cache se refait, aucun souvenir réécrit). Rien ne change sur un cerveau sans copies.
- Banc, avant → après : faux rappels des questions naturelles 2/38 → 0/38, « trois phrases » 1/16 → 0/16,
  abstention 2/8 → 0/8 ; fiche du bon sujet en tête 2/5 → 5/5 (5,0 souvenirs du sujet, 81 %, ≈175 tokens) ; fiches à
  tort 99/600 → 0/600 ; deux souvenirs 2/4 → 3/4. Inchangés : hit@3 58/62, hit@1 56, trois phrases 8/8, mise à jour
  12/12 et 0/8, temporel 83 %, rappel sur les titres 100 %, tokens (625 fixes, 1 580 hors projet, 2 101 à 2 160 par
  projet). Vitesse : démarrage 158 → 143 ms, message 77 → 93 ms, fin 39 → 39 ms ; l'écart du message est du bruit
  (deux arbres lancés en alternance, 15 mesures : 88 à 107 ms avant, 95 à 97 ms après).
- Tests : `test_rappel` plafonds abaissés aux nouvelles valeurs (faux rappels 0, longs messages 0). Nouveau
  `test_rappel_juste` (21), avec des questions absentes du banc : questions sur le monde, nombres seuls, les mêmes
  sujets demandés à la première personne, et un cerveau d'essai triplé (fiches, nouveau sujet large, nouvelle paire
  à deux sauts).
- Reste ouvert :
  - `q` hit@1 reste à 33 % : trois copies identiques sans projet pour départager, le plafond est 1 sur 3. Sur le
    cerveau d'essai seul : 198/198. La ligne du banc qui compte une copie comme juste a été refusée par le hook du
    cerveau (ci-dessous), donc pas ajoutée.
  - Deux souvenirs, le cas qui manque (hōjicha, atelier Sato) : Sato est dans 4 souvenirs distincts, et « cet été »
    ↔ « août » demande de savoir quels mois forment l'été. Les plages de saisons ont été essayées puis écartées :
    trop de bruit.
  - Temporel, le cas qui manque : « qu'est-ce qui est prévu le 12/11 ? » donne d'abord un vrai souvenir qui cite
    le 12/11 (entretien Nordéa), devant la tâche plantée. C'est une réponse juste ; la changer serait régler sur le
    banc.
- Relecture indépendante, trois défauts corrigés (chacun avec un test de `test_rappel_juste` qui échoue sans lui ; banc
  inchangé) :
  - « aujourd'hui » veut souvent dire « en ce moment » : « quel est le seuil de livraison gratuite aujourd'hui ? »
    ne rappelait plus rien. Une question du jour posée depuis le dossier du projet du souvenir, et qui nomme au moins
    2 mots sur 3 de son titre, le rappelle de nouveau ; « le prix de l'action Hermès aujourd'hui » (hors projet) et
    « le prix du bitcoin aujourd'hui » (2 mots sur 4 de « Bitcoin : prix de revient moyen ») ne rappellent toujours
    rien. « I », « us », « mine », un appel à la mémoire (« tu te souviens », « t'as noté »), « un peu » et « un pour
    cent » ne font plus une question sur le monde.
  - Une chose quelconque, mais tout le message retrouvé tel quel dans le souvenir : rappelé (« le minimum de commande
    chez un grossiste de thé ? » → Marukyu, dont le texte dit « grossiste de thé »).
  - Le nombre en lettres : le mot qu'il compte peut venir avant lui dans le message (« pertes : deux d'affilée ») ;
    la règle des messages courts a maintenant son test (« je fais un plan en trois parties » ne rappelle rien).
  - Reste ouvert : la règle du jour lit la date réelle, pas celle d'un rejeu (`before`) ; un souvenir modifié
    aujourd'hui (étiquette, importance) compte comme écrit aujourd'hui.
- Au passage : le hook du cerveau a refusé une commande Python qui aurait ajouté cette ligne au banc (« cerveau
  lancé par une expansion… : refusé (ADR-077) »), puis un `rm -rf` dans le dossier temporaire. Non contournés.

### Bloc G — Le déménagement (plugin, étapes 25 à 29)

Ta demande du 03/12 : « fais un plan pour que le cerveau soit le meilleur sur tous les aspects d'un déménagement ».
Tes réponses du 03/12 : un déménagement de logement, le tien ; dans moins d'un mois ; locataire vers locataire ; même
ville ou tout près ; avec une activité pro à domicile, un véhicule, et à plusieurs ; sans enfant ni animal (ta
correction du 03/12). Les quatre aspects comptent : calendrier et rappels, démarches et contrats, logistique et
inventaire, budget et aides. Résultat demandé d'abord : ce bloc dans le plan ; puis ton « go étape 23 » le 03/12.
Chaque étape suivante attend ton GO. Tes dates et le détail de ton logement ne sont pas écrits ici : ce dépôt est
public, ils vont dans ton dossier du déménagement, sur ton PC.

**Ce que le cerveau a déjà** (lu dans le code le 03/12) :
- des à-faire datés : `brain add -t todo --due "dans 2 semaines"`, `brain todo` trié par échéance (⚠️ en retard, ⏰ à
  3 jours), `brain done` ;
- au démarrage, la section « ⏰ Échéances » : les à-faire dus dans les 7 jours (`due.days_ahead`), 6 au plus ;
- le temps : `--depuis`, `--jusqu` et `supersede` ferment un fait à sa date (l'ancienne adresse, l'ancien contrat) ;
- la vie privée : le domaine « perso » ne part jamais dans le cerveau commun (`commun_prive.py`) ;
- la skill factures-recus pour ranger les justificatifs, cuisine-moi pour être interrogé avant de décider.

**Ce qui manque** :
1. Rien ne fabrique le rétroplanning : la liste des tâches datées d'après ta date et ta situation.
2. Le démarrage montre 6 échéances et ne dit pas qu'il y en a d'autres ; la dernière semaine en compte plus.
3. Aucune liste des démarches avec leur délai, leur preuve à garder et leur source officielle.
4. Aucun outil pour l'inventaire, le volume, les cartons et la comparaison des devis.
5. Aucun budget prévu et réel, ni partage des dépenses entre plusieurs personnes.
6. Aucune skill : « je déménage » ne déclenche rien.

**« Le meilleur », mesuré** (chaque ligne devient un test) :
- *rien d'oublié* : pour 8 situations types écrites à la main (dont la tienne), la liste produite contient toutes les
  démarches attendues et aucune hors sujet ; chaque démarche des listes publiques (service-public.gouv.fr, La Poste)
  est dans la liste du cerveau ou écartée avec sa raison ;
- *dates justes* : calculées par un script, jamais par le modèle ; une date déjà passée est dite en retard ;
- *sourcé* : chaque délai et chaque montant porte sa source officielle et la date de lecture ; au-delà de 12 mois le
  script le signale « à relire » ;
- *au bon moment* : ce qui est dû revient au démarrage, sans allonger le texte du démarrage dans le cas courant ;
- *privé* : rien ne sort du PC ; souvenirs en domaine « perso », `--commun non`, sans adresse ni montant ;
- *budgets tenus* : liste des skills sous 5 000 caractères (4 760 après l'étape 25), hooks sous 150 ms, rappel à 58 sur 62.

**Choix de construction** :
- Un « dossier du déménagement » sur ton PC, hors de `~/.claude`, en CSV qui s'ouvrent dans Excel (point-virgule,
  virgule décimale, comme factures-recus) : `plan.csv`, `organismes.csv`, `inventaire.csv`, `cartons.csv`,
  `devis.csv`, `budget.csv`.
- Dans le cerveau : un projet « déménagement » (ce dossier), les à-faire datés et tes décisions. Ni l'inventaire ni
  les montants : 200 objets en souvenirs feraient baisser le rappel pour tout le reste.
- Aucun nouveau champ dans `graph.json` : pas de migration, rien à ajouter au mode wiki.
- Bibliothèque standard, aucun réseau. Le cerveau prépare, tu envoies : aucune lettre, résiliation ou demande d'aide
  ne part sans toi.
- Écarté : résilier ou souscrire à ta place, relever des prix de déménageurs sur des sites, inventer un prix de
  marché, donner un conseil juridique (l'ADIL de ton département renseigne gratuitement).

**Étape 25 — Le rétroplanning en à-faire datés** : **faite le 03/12** (cerveau 8.48.0, PR #53 ; la première, parce
que tu pars dans moins d'un mois). Ce qui est livré, et les écarts avec ce qui était prévu ci-dessous :
- `skills/demenagement/` : `SKILL.md`, `scripts/demenagement.py` (`plan`, `fait`, `a-faire`, `controle`),
  `references/demarches.json` (54 démarches ; 7 fiches officielles lues le 03/12, dont F31300 pour l'assurance du
  locataire et F36250 pour l'adresse d'une entreprise individuelle). 9 démarches portent une de ces sources, 45 sont
  des usages : le script le dit à chaque plan (« sans source officielle lue »), et `controle` signale une lecture de
  plus de 12 mois.
- Une échéance est la date conseillée, ou aujourd'hui si elle est passée, jamais au-delà de la date limite ; une
  limite déjà passée reste affichée telle quelle, « date limite passée ». Relancé, le plan garde ce qui est fait et
  ce qui est posé ; une démarche qui ne te concerne plus est marquée « retirée », pas effacée.
- `brain todo -p <projet>` ; au démarrage, au-delà de 6 échéances : « … +N échéances : `todo` ».
- Écarts : les déclencheurs « changement d'adresse » et « état des lieux » seuls partaient sur une adresse de
  livraison ou un autre sujet ; ils sont devenus des tournures entières (« déclarer mon changement d'adresse »,
  « état des lieux de sortie »…). Les essais du script sont dans `tests/test_demenagement.py` (73 vérifications),
  `test_scripts_skills` ne change pas. La liste des skills fait 4 760 caractères : il en reste 240.
- Limites connues : « déménager ma boutique sur Shopify » sort en « peut-être » ; « mon voisin déménage » déclenche
  la skill. La table ne connaît que la France ; un départ de propriétaire (vente) n'a que les démarches communes.

Ce qui était prévu :
1. Skill `demenagement`, la 24e : description qui dit quand s'en servir ; déclencheurs (« je déménage », « mon
   déménagement », « changement d'adresse », « état des lieux »…) ; phrases négatives (« déménager le cerveau sur un
   autre PC » → `brain backup`, « migrer ma boutique », « déménager un serveur »).
2. `scripts/demenagement.py plan --date JJ/MM/AAAA` avec ta situation (statut, distance, véhicule, activité pro,
   enfants, animaux, à plusieurs) → `plan.csv` : tâche, date conseillée, date limite, pour qui, preuve à garder,
   source. Les tâches viennent d'une table `references/demarches.json`, pas du modèle.
3. Mode « moins d'un mois » : une tâche dont la date conseillée est passée sort en tête, « à faire tout de suite »,
   triée par date limite (délai légal, puis délai du fournisseur : internet d'abord).
4. Mise en à-faire : les commandes `brain add -t todo --due … --id demenagement-…` sont montrées, puis lancées après
   ton « oui ». Relancé après un changement de date, le plan déplace les à-faire sans doublon (identifiants fixes).
5. Démarrage : au-delà de 6 échéances, une ligne « + N autres : `brain todo` », les retards d'abord ; `brain todo -p
   <projet>` pour ne voir que le déménagement.
- Tests : nouveau `tests/test_demenagement.py` (situations types, dates, mode urgent, relance sans doublon) ;
  `test_skills_regroupees` (24 skills, liste sous 5 000) ; `test_declencheurs` (3 demandes, 2 phrases voisines) ;
  `test_scripts_skills` ; `test_demarrage` et `test_consommation` (texte du démarrage pas plus long avec 6 échéances
  ou moins).

**Étape 26 — Démarches et contrats** : **faite le 03/12** (cerveau 8.49.0, PR #53). Ce qui est livré, et les écarts
avec ce qui était prévu ci-dessous :
- `scripts/demarches.py` (nouveau module, chargé seulement par ses commandes) et quatre commandes de plus :
  `organismes` (écrit `organismes.csv` : 31 organismes, une ligne par adulte pour ce qui est personnel ; ton nom
  d'organisme, tes lignes ajoutées et ce qui est fait sont gardés d'une fois sur l'autre ; « en une seule démarche en
  ligne » regroupe ce que prévient le service de changement d'adresse), `demarches` (ce qui reste, les retards
  d'abord, sans rien réécrire), `lettre` et `etat-des-lieux`. `fait` accepte aussi les lignes d'`organismes.csv`.
- Écart : un nouveau cas de départ, **le logement-foyer** (foyer de jeunes travailleurs, résidence sociale) :
  préavis de 8 jours compté de la réception (F2018), dépôt rendu sous 15 jours dans un foyer conventionné
  (art. R353-159 du CCH, Légifrance) ; pas de bailleur, d'état des lieux de bail ni de compteur à son nom.
- Lettres dans `assets/lettres/` : congé du bail (préavis et motif écrits par le script), congé du foyer,
  résiliation d'un contrat, changement d'adresse. Dates calculées (« doit être reçue le … au plus tard »), le reste
  entre `[À COMPLÉTER : …]`, jamais réécrite sans `--refaire`, rien n'est envoyé.
- Écart : un fichier d'état des lieux **par logement** (`--logement ancien|nouveau`), entrée et sortie côte à côte
  pour la même pièce ; `--ecarts` liste ce qui s'est abîmé entre les deux.
- Sources lues le 03/12 : 20 des 57 démarches et 14 des 31 organismes. Nouvelles fiches : F2018, F10827 (prévenir
  l'assureur, résiliation sans frais 1 mois après), F31270 (10 jours pour compléter l'état des lieux d'entrée),
  F33671, F33902 (pas de congé légal pour déménager), F23509 (jusqu'à 2 mois pour le stationnement du camion), R11193
  (ce que prévient le service en ligne, à la place d'A18901), F827, F383, F22486, F34240, F2160 ; le meublé, 1 mois
  (F1168). Les autres lignes portent `"usage": true`, et `controle` refuse une ligne qui n'a ni l'un ni l'autre.
- Reste non vérifié : le délai pour l'assurance auto (seulement déduit du code des assurances, L113-2), la CFE
  après un déménagement d'activité, la réexpédition et l'énergie (sources hors `.gouv.fr` : laposte.fr,
  energie-info.fr), le cas d'une société. Deux fiches lues ont une date de vérification ancienne : F36250 (01/2024)
  et F23509 (12/2024).
- Tests : `tests/test_demarches.py` (67 vérifications : tables, situation de foyer, `organismes.csv` gardé, lettres
  sans donnée d'exemple, état des lieux) ; `test_declencheurs` (2 demandes et 1 phrase voisine de plus).
  `test_demenagement` garde ses 8 situations.

Ce qui était prévu : `organismes.csv` : organisme, qui (chacun de vous a les siens),
quoi, quand, fait le, preuve. `demenagement.py demarches` dit ce qui reste et ce qui est en retard. Pour ta situation :
- *Logement quitté* : congé et préavis — 1 mois en zone tendue si la lettre le dit, 3 mois sinon (service-public.gouv.fr
  F1168, lu le 03/12) ; état des lieux de sortie (liste pièce par pièce, photos datées) ; relevés des compteurs ;
  remise des clés ; dépôt de garantie rendu sous 1 mois au plus quand l'état des lieux de sortie est conforme à celui
  d'entrée (F31269, lu le 03/12) : un à-faire de relance est posé à cette date.
- *Logement d'arrivée* : bail, assurance habitation avant la remise des clés, état des lieux d'entrée, énergie, eau,
  internet (le délai le plus long : lancé en premier).
- *Adresse* : le service « Je change de coordonnées » de service-public.gouv.fr prévient plus de 30 organismes en une
  démarche (A18901, lu le 03/12) ; le reste un par un (banque, assurances, mutuelle, employeur, abonnements) ;
  réexpédition du courrier.
- *Véhicule* : adresse du certificat d'immatriculation dans le mois qui suit (F12118, lu le 03/12) ; assurance auto ;
  stationnement.
- *Activité pro à domicile* : adresse de l'entreprise, URSSAF, impôts, banque pro, mentions légales et CGV des
  boutiques, adresse de retour des colis (lien avec la skill ecommerce, référence 10). Lu le 03/12 (F36250) : une
  entreprise individuelle déclare sa nouvelle adresse sur le guichet des formalités des entreprises ; le délai et le
  cas d'une société restent à lire à l'étape, selon la forme de ton activité.
- *Enfants et animaux* (pas ton cas, mais la skill sert à d'autres) : école, crèche, périscolaire, médecin ; fichier
  d'identification de l'animal, vétérinaire. À vérifier à l'étape.
- Modèles de lettres dans `assets/` (congé, résiliation, changement d'adresse), à trous ; listes d'état des lieux
  d'entrée et de sortie, comparables.
- Tests : chaque ligne de `demarches.json` a une source et une date de lecture ; 8 situations types ; aucune lettre
  ne contient une donnée d'exemple laissée en place.

**Étape 27 — Logistique et inventaire** : **faite le 03/12** (cerveau 8.50.0, PR #53). Tes réponses du 03/12 :
meubles en partie au foyer, un box, utilitaire à choisir d'après le volume, étiquettes au marqueur. Ce qui est
livré, et les écarts avec ce qui était prévu ci-dessous :
- `scripts/logistique.py` (nouveau module) et six commandes : `inventaire` (les objets à compter dans chaque pièce, le
  volume marge comprise, l'utilitaire et le nombre de trajets), `carton`, `cartons`, `ou`, `devis`, `jour-j`.
- `references/volumes.json` : 52 objets avec leurs autres noms, les objets proposés pour 12 pièces, la marge (20 %),
  les tailles d'utilitaire (3 à 20 m³), le rythme de chargement. Ce sont des usages, sans source officielle :
  l'inventaire et le jour J le disent, et `controle` vérifie la table (volume positif, aucun nom pour deux objets).
- Écart : deux sorts de plus, « rester » (ce qui appartient au foyer ou au bailleur) et « acheter » (à trouver pour
  le logement vide, à faire livrer à partir du jour des clés), et un lieu « box » : trajets logement → nouveau, box
  → nouveau, logement → box. Un départ de foyer vers un logement vide rappelle ce qui manque le premier soir.
- Écart : pas d'étiquettes à imprimer (ta réponse : au marqueur). `carton` et `cartons` disent quoi écrire :
  numéro, pièce, FRAGILE, PRO ; jamais le contenu, qui reste dans le fichier. `ou` cherche sans accents ni pluriels.
- `devis` : un déménageur se compare à volume égal (±15 % de l'inventaire), un utilitaire par sa contenance (trop
  petit : le nombre de trajets) ; un prix manquant reste « à demander ».
- `jour-j` : déroulé au quart d'heure (retrait et retour de l'utilitaire, chargement, trajet, déchargement, pause
  repas, état des lieux et clés), qui fait quoi, écrit dans `jour-j.txt` ; un trajet d'une autre région se demande.
- Tests : `tests/test_logistique.py` (40 vérifications : table, mots, volumes exacts, utilitaire, sorts, cartons,
  recherche, devis, jour J).

Ce qui était prévu :
1. `inventaire.csv` pièce par pièce, avec le sort de chaque objet (garder, vendre, donner, jeter) → volume estimé
   d'après une table de volumes types, marge annoncée ; nombre de cartons ; taille de l'utilitaire ou nombre de
   trajets (même ville : plusieurs trajets possibles).
2. `devis.csv` : déménageurs comparés à volume égal (prix, formule, assurance, acompte, date), et face à « utilitaire
   et amis » (location, kilomètres, carburant, matériel). Les prix sont ceux de tes devis, jamais estimés.
3. `cartons.csv` : numéro, pièce d'arrivée, contenu, fragile, à qui, perso ou pro. Étiquettes à imprimer (page HTML).
   `demenagement.py ou grille-pain` → « carton 12, cuisine ». Cartons « premier soir », enfants, animaux, et le stock
   de la boutique à part, pour continuer d'expédier.
4. Jour J : déroulé heure par heure, qui fait quoi, garde des enfants et des animaux, stationnement, clés.
- Tests : volumes et arrondis, comparaison à volume égal, recherche sans accents ni pluriels, étiquettes sans donnée
  privée en dehors du numéro et de la pièce.

**Étape 28 — Budget et aides** : **faite le 03/12** (cerveau 8.51.0, PR #53). Tes réponses du 03/12 (à deux, les
parts, les aides déjà demandées, l'activité à part) sont prises en compte, hors de ce dépôt. Ce qui est livré, et les écarts avec ce qui était prévu ci-dessous :
- `scripts/budget.py` (nouveau module), deux commandes. `budget` : `budget.csv` d'après la situation (24 postes dans
  `references/budget.json`, dont le double loyer compté en jours, l'activité marquée « pro » et le dépôt rendu en
  rentrée) ; aucun montant inventé ; totaux au centime, écarts prévu-réel du plus gros dépassement aux économies,
  montant illisible dit (code 1). `--parts "Prénom 50, Prénom 50"` (gardées) : qui doit combien à qui, au centime,
  en virements les moins nombreux ; « offert » (cadeau d'un proche) et l'activité hors du partage.
- `aides` : `aides.csv` (statut possible, à vérifier ou écartée ; date ; fiche ; ce que tu notes : demandée le,
  réponse, montant reçu, qui revient dans le budget). Les conditions inconnues (âge, emploi, difficultés à payer,
  chèque énergie) deviennent des questions avec leur option (`plan --moins-30`, `--non-salarie`…) : une aide n'entre
  dans le plan qu'une fois ses conditions dites vraies. `controle` refuse une aide sans fiche lue ni organisme, et
  toute condition mal écrite.
- Aides de la table, fiches lues le 03/12 : aide au logement (nouvelle demande pour le nouveau logement, F827) ; prime
  de déménagement (F2008) ; FSL, par une assistante sociale, prêt ou subvention selon le département (F1334, aucun
  délai écrit : aucun inventé) ; avance Loca-Pass, au plus tard 2 mois après l'entrée, 1 200 € au plus (F18490 :
  salarié du privé, ou moins de 30 ans en alternance, en recherche d'emploi ou en emploi non permanent) ; garantie
  Visale, avant la signature du bail (F33453 : pas en logement social pour un moins de 30 ans qui n'est ni étudiant
  ni alternant ; salarié de plus de 30 ans : logement privé) ; chèque énergie, pas de frais de mise en service
  (F33667).
- Écarts : les étudiants ne sont pas encore une condition (Loca-Pass et Visale leur sont ouverts) ; Mobili-Jeune et
  l'aide mobilité d'Action Logement ne sont décrites que sur actionlogement.fr, pas sur une fiche officielle : hors
  de la table. Pour l'activité, la micro-entreprise a un abattement forfaitaire (F23267) : les frais réels du
  déménagement ne se déduisent pas, ils sont seulement séparés.
- Fusion de `main` le 03/12 (PR #54, la skill conseil, elle aussi « étape 23 » de son côté) : 25 skills. Leur liste
  passait à 5 016 caractères ; la description du déménagement est raccourcie (« dates, démarches, cartons, budget,
  aides »), la liste fait 4 996 caractères sous la limite de 5 000, inchangée. Il n'en reste que 4 : la prochaine
  skill demandera de raccourcir d'autres descriptions.
- Tests : `tests/test_budget.py` (32 vérifications, dont 11 664 situations où aucune aide n'est proposée hors de ses
  conditions et où une condition dite fausse écarte l'aide).

Ce qui était prévu :
1. `budget.csv` : prévu et réel par poste (déménageur ou utilitaire, cartons, double loyer, dépôts de garantie,
   compteurs, internet, réexpédition, ménage, garde) ; qui a payé → ce que chacun doit à l'autre. Calculs par le
   script.
2. Justificatifs rangés par factures-recus ; une dépense de l'activité et une dépense perso ne se mélangent pas.
3. Aides : des questions d'éligibilité, jamais une promesse. Prime de déménagement : au moins 3 enfants à charge,
   demande dans les 6 mois qui suivent (F2008, lu le 03/12). Aides au logement à mettre à jour, Action Logement, FSL :
   à vérifier à l'étape. Chaque aide possible devient un à-faire avec sa date limite.
- Tests : soldes entre 2 et 4 personnes, écart prévu-réel, aucune aide proposée hors de ses conditions.

**Étape 29 — Après, et la preuve** (S à M, 8.55.0).
1. De J+1 à J+60 : ce qui a un délai après le déménagement (certificat d'immatriculation, dépôt de garantie, prime) ;
   `demenagement.py bilan` : fait, en retard, prévu contre réel.
2. Mémoire à jour : les souvenirs qui portent l'ancienne adresse ou un ancien contrat sont listés, et remplacés après
   ton accord avec leur date (`supersede`).
3. Clôture : projet archivé, ce qui a servi gardé en un souvenir, les CSV restent sur ton PC.
4. La preuve : le contrôle des 8 situations et la comparaison avec les listes publiques, dans les tests.

**Ordre** : 25, 26, 27, 28, 29. Les étapes 25 et 26 servent avant ton départ ; 27 et 28 pendant ; 29 après. Une
version n'arrive sur ton PC qu'une fois sa PR fusionnée : si une étape n'est pas prête à temps, le rétroplanning se
fait à la main dans une session sur ton PC, avec les commandes d'aujourd'hui (`brain add -t todo --due`).

**Ce qu'il me faut encore de toi** : tes réponses du 03/12 (date, remises de clés, logement, congé, activité,
transport, meubles, box, parts, aides) sont prises en compte, hors de ce dépôt. Pour l'étape 29 : ce que deviennent
le box et son contenu après le déménagement, et si les souvenirs du cerveau qui portent l'ancienne adresse peuvent être
remplacés d'un coup ou un par un. Décisions : E23 à E26 au §10.

### Bloc H — Ce qu'apporte khoj (plugin, étapes 30 à 36)

Ta demande du 03/12 : « https://github.com/khoj-ai/khoj : prends tout ce qui est bien, adapte-le à mon cerveau et fais
le plan pour Opus ». Un agent a lu le code de khoj le 03/12 (version 2.0.0-beta.28, dernier commit du 02/08/2026),
sans rien lancer. Chaque idée ci-dessous cite le fichier de khoj d'où elle vient. Tes réponses du 03/12 : **tout** (les
quatre groupes et les quatre petits plus) ; documents interrogeables = **le wiki et le coffre seulement** ;
automatisations **sans modèle**.

**Numérotation.** Le bloc portait d'abord les étapes 23 à 29. La skill conseil, fusionnée avant lui
(PR #54), a pris l'étape 23 et la version 8.46.0 : le 03/12, chaque étape du bloc a avancé d'un numéro et d'une
version.

**Pour reprendre** (toi, puis le modèle qui exécute) : passe la session sur Opus 5.5 (sélecteur de modèle, ou `/model`),
puis écris `GO étape 30`. Une étape par PR, chacune après ton GO. Le modèle lit ce bloc, les décisions E27 à E31 du §10
et les fichiers cités dans l'étape. Si un point reste flou, il écrit un complément de plan, puis il code. Le code de khoj
est sous **AGPL-3.0** : on reprend ses idées, jamais son code ni le texte de ses prompts. Le cerveau est rédigé en
français, de zéro.

**H.1 Ce que le cerveau fait déjà mieux que khoj.** Lu dans le code de la 8.45.0 le 03/12. Ces points ne demandent
aucune étape.

| khoj | Le cerveau 8.45.0 |
|---|---|
| Mémoire : des phrases à plat, sans type, sans lien, sans importance, sans déclin (`UserMemory`) | 13 types, 8 liens typés et datés, importance, usage, PageRank, communautés |
| Un appel au modèle après **chaque** tour pour extraire les faits (« Muninn », `helpers.py:987`) | Claude écrit lui-même au rappel de fin de tâche, seulement quand une phrase durable a été dite (E3) : aucun appel en plus |
| Doublons : le modèle seul, et seulement parmi les souvenirs retrouvés | Anti-doublon à l'écriture, `regroupe`, variantes de noms, rêve |
| Mise à jour = effacer puis recréer : la date d'origine et l'agent sont perdus (`api_memories.py`) | `supersede` garde l'ancien, sa date de fin et la raison ; `history/textes.jsonl` |
| Dates dans une question : `dateparser` et la syntaxe `dt>=` | Question datée en français, dates citées dans les souvenirs déjà lues et gardées en cache (`search.dated_recall`, `_periods`) |
| Aucun contrôle des notes ni des souvenirs contre l'injection | `garde.py`, `a_verifier`, contrôle des `CLAUDE.md` |
| Client MCP seulement | Serveur MCP (6 outils de mémoire, ressources `memoire://`) |
| Évals FRAMES et SimpleQA (questions de culture générale) | Banc du rappel sur *ta* mémoire : 58/62, faux rappels, tokens, vitesse |
| Ingestion PDF, Word, Notion, GitHub côté serveur | Sources du wiki : texte, PDF, Word, sous-titres, HTML (`wiki_sources.py`) |

**H.2 Hors du plan** :
- les embeddings (bi-encodeur `gte-small`), le reranker croisé, Postgres et pgvector, Django : E17 tient, le rappel reste
  lexical ;
- l'extraction par un modèle à chaque tour, les tâches planifiées qui relancent un modèle (ta réponse du 03/12), et toute
  autre API payante ;
- l'agent « operator » (piloter l'ordinateur), la génération d'images et de schémas, le bac à sable de code (E2B),
  WhatsApp et Twilio, Stripe, la télémétrie, les quatre moteurs de recherche web, le traçage des conversations dans git
  (PromptTrace) ;
- le partage et l'export de conversations, les clients Emacs et Electron : Claude Code les a déjà, ou rien ne les
  demande ;
- les documents hors du wiki (ta réponse du 03/12). Le jour où tu en voudras, le moyen le plus simple sera de les
  déposer dans `raw/`.

**H.3 Règles des sept étapes** : celles du `CLAUDE.md` du dépôt, en particulier :
- bibliothèque standard seule ;
- aucune migration (un champ absent prend une valeur déduite) ;
- aller-retour wiki pour tout nouveau champ ;
- hooks sous 150 ms à 3 000 souvenirs ;
- texte du démarrage et liste des outils MCP par défaut pas plus longs ;
- rappel à 58/62 au moins ;
- aucun fichier au-delà de 1 000 lignes (`search.py` en a 905, `store.py` 981 : on ajoute des modules, on ne les fait
  pas grossir) ;
- un test qui échoue sans le changement ;
- une version mineure par étape.

La skill `/brain` et le README sont générés (`install.write_brain_skill`, `publish.readme`) : on change le code qui les
écrit.

**Étape 30 — La recherche filtrée** (cerveau 8.52.0) : **faite le 03/12**. Vient de `search_filter/` de khoj (`date_filter.py`,
`word_filter.py`, `file_filter.py`). Taille S-M.

1. *Une syntaxe de filtres dans la question*, pour `brain q`, `memory_search` (dans le texte de `query` : aucun
   paramètre de plus) et `brain doc cherche` (étape 31). Les filtres sont retirés de la question avant le classement
   BM25, comme khoj le fait avant l'embedding (`helpers.py:1518`).

   | Filtre | Effet |
   |---|---|
   | `+mot`, `+"mot de passe"` | doit contenir |
   | `-mot`, `-"…"` | ne doit pas contenir |
   | `depuis:01/09`, `avant:"la semaine dernière"`, `le:15/12`, `pendant:octobre` | période |
   | `projet:boutique` | projet |
   | `type:decision` | type de souvenir |
   | `page:"Sources/*"` | motif de chemin, pour les pages du wiki |

   Mieux que khoj : des phrases entre guillemets, les accents (khoj n'accepte qu'un mot en `[A-Za-z0-9_-]`) et les
   synonymes anglais `dt>=`, `dt<`.
2. *Une date a sa granularité naturelle* (`date_filter.py:192`) :
   - « octobre » couvre tout le mois, « 2025 » toute l'année, « la semaine dernière » sept jours ;
   - `depuis:octobre` commence au 1er octobre, `avant:octobre` s'arrête au 30 septembre ;
   - plusieurs filtres se croisent ; une intersection vide donne « aucun souvenir dans cette période », jamais tout le
     cerveau.
   - L'analyse des dates reprend `dates.parse` et `dates.query_range`.
3. *Ce qui compte comme « dans la période »* : les dates que le souvenir cite (déjà lues et gardées en cache par
   `_periods`), son échéance, sa validité, sinon sa date d'écriture. C'est la règle de `dated_recall`, la même partout.
4. *Le rappel automatique ne change pas* : tu n'écris pas de filtres dans tes messages, et les questions datées en
   français y sont déjà traitées. Seul le texte du hook qui cite un filtre explicite (rare) l'applique.

- Fichiers :
  - nouveau `brainkit/filtres.py` ;
  - `search.py` (un appel, pas de grossissement) ;
  - `cli_memoire.py`, `mcp_server.py` (une phrase dans la description de `memory_search`, avec des mots retirés
    ailleurs pour rester à 3 204 caractères) ;
  - `install.write_brain_skill` (référence de la syntaxe).
- Tests : nouveau `tests/test_filtres.py`, qui couvre :
  - chaque filtre ;
  - les guillemets et les accents ;
  - les intervalles et une intersection vide ;
  - un filtre seul, sans mot ;
  - un filtre mal écrit, qui doit être dit, pas ignoré.

  Puis `test_rappel` (58/62), `test_consommation`, `test_serveur_mcp`.
- Fini quand : `brain q "facture +amazon depuis:octobre -remboursement"` rend ce qu'il doit sur un cerveau d'essai, et
  `memory_search` accepte la même question.
- ✅ Fait le 03/12 (cerveau 8.52.0), dans un nouveau module `brainkit/filtres.py` (300 lignes) :
  - *La syntaxe du plan*, plus `apres:` et `jusqu:` pour aller avec `avant:` et `depuis:`.
    - `après:` et `jusqu'à:` s'écrivent aussi avec leurs accents.
    - `type:` se cumule.
    - `+mot` neutralise accents, casse et pluriels (« +facture » trouve « factures ») et cherche un mot entier
      (« +art » ne trouve pas « partie »), y compris dans les mots-clés du souvenir.
    - `+"phrase"` veut les mots dans cet ordre.
    - Ne sont pas des filtres : « e-mail », « -20 % », « - liste », « mon projet: la boutique ».
    - Un `-mot` sans guillemets en tête de question reste un mot : « -rf efface » cherche la commande, et
      `brain q -rf` garde son conseil « brain q -- -rf » (`test_erreurs`). Pour exclure dès le début : `-"mot"`.
  - *Les dates* :
    - un mois chiffré (`10/2025`, `2025-10`) vaut tout le mois ;
    - « cette année » et « l'an dernier » valent toute l'année ;
    - un mois sans année est le plus proche, comme pour les questions datées : le 03/12, `pendant:mars` vise
      mars 2027. La ligne « Filtres : du 01/03/2027 au 31/03/2027 » le montre ; il suffit d'ajouter l'année.
  - *Dans `brain q`* : une ligne « Filtres : … » dit d'abord comment la question a été lue.
    - Le classement par la question restante lit tous les candidats de l'index (paramètre `pool` de
      `search_memories`), puis garde ceux qui passent les filtres.
    - Sans autre mot, les souvenirs filtrés sortent les plus récents d'abord.
    - Avec des filtres, `q` ne montre ni la fiche, ni les voisins du graphe, ni les observations, sessions et
      fichiers : ces parties ne savent pas lire les filtres.
    - Sur la ligne de commande, `brain q facture -remboursement -k 5` comprend `-remboursement` comme un filtre
      (`cli._words_last`).
    - `page:` hors du mode wiki est refusé, avec la raison.
  - *`memory_search`* : les filtres passent dans le texte de `query`. La liste des outils reste à 3 204 caractères
    (« sessions passées » → « sessions », « une information » retiré).
  - *Écart avec le plan, point 4* : le rappel automatique ne lit **aucun** filtre, même écrit. Du code ou des
    journaux collés dans un message (`type:module`, `-Wall`, `depuis:`) le restreindraient à tort, et le banc du
    rappel ne couvre pas ce cas. Le rappel reste inchangé.
  - Tests : nouveau `tests/test_filtres.py` (68 vérifications). `test_rappel` inchangé (58/62).
  - Trouvé en vérifiant, sans lien avec l'étape : un cas de `test_temps` échoue les jours où « il y a 2 jours »
    tombe le 01/12 ou après. Ce cas pose un début au 01/12, puis une fin deux jours avant aujourd'hui ; le 03/12, la
    fin n'est plus avant le début. L'échec se produit aussi sans cette étape. Corrigé dans `main` par la PR #54 (la
    fin est la veille du début enregistré), reçu ici par la fusion de `main`.

**Étape 31 — Le wiki interrogeable par passages** (cerveau 8.56.0). Vient de `markdown_to_entries.py`,
`text_to_entries.py` et des outils `regex_search_files`, `view_file` et `list_files` de khoj (`helpers.py:3267`,
`utils/helpers.py:490`). Taille M.

Aujourd'hui une page du wiki est un souvenir entier : une longue page, ou une source de `raw/` (PDF, article), se lit
d'un bloc. Le but : Claude lit le bon passage, avec sa ligne, au lieu du fichier.

1. *Découpage par titres, avec l'ascendance* (`markdown_to_entries.py:73`) :
   - une section qui tient en 256 mots, son ascendance comprise (`# Page › ## Partie › ### Section`), forme un passage ;
   - sinon elle est coupée au niveau de titre suivant, puis aux paragraphes ;
   - chaque passage garde son chemin, sa première ligne et son ascendance.

   Sources : les pages du wiki, et le texte extrait des fichiers de `raw/` (`wiki_sources.extract_text`, déjà là pour
   PDF, Word, HTML et sous-titres).
2. *Index incrémental* (`text_to_entries.py:153`) :
   - empreinte de chaque passage (`hashlib`) ; seuls les fichiers changés (date et taille, puis empreinte) sont
     relus ;
   - un fichier disparu retire ses passages ;
   - index BM25 (`search.Index`) gardé dans `state/passages.bin` (marshal), comme `noms.bin` ;
   - refait par la veille (`brain auto`) et à la fin de session wiki, jamais dans un hook de message.
3. *Quatre commandes* :
   - `brain doc cherche "…"` : passages classés, avec les filtres de l'étape 30 ;
   - `brain doc grep <motif> [--page …] [-C n]` : format `fichier:ligne: texte`, au plus 1 000 lignes, et « affine le
     motif ou la page » au-delà ;
   - `brain doc voir <page> [--lignes 120-170]` : 50 lignes au plus par appel ;
   - `brain doc ls [motif]` : 100 fichiers au plus.

   Côté MCP, un seul outil `wiki_lire` (mode `cherche | grep | voir | ls`) **dans le groupe wiki**, qui n'est listé
   que si `mcp.groupes` le demande : la liste par défaut ne change pas (E27).
4. *Le contenu de `raw/` reste une donnée* : un passage venu d'une source passe par `garde.py` avant d'être montré. Un
   passage qui donne des consignes est signalé, comme un souvenir `a_verifier`.
5. *Banc des passages* (idée `frames_ir` des évals de khoj) : `brain bench` ajoute 20 questions dont on connaît le bon
   passage, sur un wiki d'essai. On note le bon passage dans les 5 premiers et les tokens rendus, comparés à « lire la
   page entière ».

- Fichiers :
  - nouveaux `brainkit/passages.py` (découpage et index) et `brainkit/cli_doc.py` ;
  - `mcp_server.py`, `auto.py`, `hooks_fin.py`, `bench.py`.
- Tests : nouveau `tests/test_passages.py`, qui couvre :
  - l'ascendance ;
  - la coupe à 256 mots ;
  - les numéros de ligne justes après coupe ;
  - l'incrémental (un seul fichier relu) ;
  - un fichier retiré ;
  - les plafonds de `grep` et de `voir` ;
  - une injection dans `raw/` signalée.

  Puis `test_wiki`, `test_consommation`, `test_serveur_mcp`.
- Fini quand : sur le wiki d'essai, le bon passage est dans les 5 premiers pour 18 questions sur 20 au moins. La
  réindexation d'un wiki de 500 pages où une seule a changé prend moins d'une seconde.

**Étape 32 — Pages proches et modifications proposées** (cerveau 8.57.0). Vient de la vue « Similar Documents » et des
modifications proposées (`<khoj_edit>`) du module Obsidian de khoj (`similar_view.ts`, `interact_with_files.ts`).
Taille M.

1. *Pages proches.* `brain similaire <id | page | fichier>` : tout le texte sert de question (ses termes les plus
   distinctifs, comme le fait déjà `wiki_sources.related`), sans la page elle-même. Les pages proches vont aussi dans le
   bloc généré du bas de chaque page, à côté des rétroliens, recalculé seulement pour les pages changées (E28). Obsidian
   les montre donc sans module tiers.
2. *Modifications proposées.* Quand le rêve, `regroupe`, l'archiviste ou l'ingestion d'une source voudraient changer une
   page **écrite à la main**, ils ne l'écrivent plus : ils déposent une proposition « chercher / remplacer ».
   - `brain wiki propositions` montre le diff mot à mot (`difflib`) ; `--appliquer n` ou `--annuler n` tranche.
   - Dans Obsidian, la page `Propositions.md` liste chaque proposition avec son diff et une case `- [ ] appliquer`. La
     veille applique les cases cochées.
   - Une proposition dont le texte à chercher a changé entre-temps est refusée (« la page a changé depuis »), jamais
     appliquée à côté.
   - Les pages générées par le cerveau gardent leur réécriture directe.

- Fichiers :
  - nouveau `brainkit/propositions.py` ;
  - `wiki.py`, `obsidian.py`, `dream.py`, `regroupe.py`, `wiki_sources.py`, `cli.py`.
- Tests : nouveau `tests/test_propositions.py`, qui couvre :
  - appliquer, annuler ;
  - une case cochée dans Obsidian ;
  - un texte cherché qui a changé ;
  - deux propositions sur la même page ;
  - une page générée, non touchée.

  Puis `test_wiki`, `test_regroupe`, `test_wiki_conflits`.
- Fini quand : aucune page écrite à la main n'est changée sans ton accord (vérifié sur un wiki d'essai après un rêve, un
  `regroupe --appliquer` et une ingestion).

**Étape 33 — Le rappel « récent + pertinent », mesuré** (cerveau 8.58.0). Vient de `pull_memories` et `search_memories`
de khoj (`adapters/__init__.py:2292`). Taille S. Livrée seulement si la mesure la confirme, comme les piliers de
l'étape 12.

1. *L'idée.* khoj réunit, à chaque message, les souvenirs modifiés ces 7 derniers jours et les souvenirs proches du
   message, sans doublon. Deux variantes sont essayées sur le banc du rappel, sans toucher au neurone :
   - (a) les souvenirs du projet courant écrits ou modifiés ces 7 jours entrent dans la liste des candidats du rappel,
     avec le même filtre d'acceptation ;
   - (b) au démarrage, 3 souvenirs récents du projet au plus, à la place des moins prioritaires, à nombre de caractères
     égal.
2. *Critères pour livrer* :
   - rappel toujours à 58/62 ;
   - faux rappels pas plus nombreux (2/38) ;
   - texte du démarrage pas plus long ;
   - hooks sous 150 ms ;
   - un gain mesuré sur la longue session du banc et sur une session de reprise (« où on en était ? »).

   Sinon le code de mesure reste dans `brain bench`, comme le déclin d'usage de l'étape 21.
3. *Deux règles de khoj reprises telles quelles* :
   - aucun rappel de mémoriser dans une session automatique (tâche planifiée, `claude -p`, veille), parce que khoj « ne
     tire rien des automatisations : trop de bruit » ;
   - au moment d'écrire, Claude voit les souvenirs voisins (l'anti-doublon le fait déjà) et peut remplacer plutôt
     qu'ajouter.

   À vérifier d'abord : le hook Stop sait-il qu'il tourne sans humain ? Voir la documentation de Claude Code.

- Fichiers : `search.py` ou un nouveau `brainkit/recents.py`, `index.py`, `hooks_fin.py`, `bench.py`.
- Tests : `test_rappel`, `test_demarrage`, `test_consommation`, `test_hooks_situations` (session automatique : pas de
  rappel de mémoriser).

**Étape 34 — Une recherche approfondie plus rigoureuse** (skill `recherche`, cerveau 8.59.0). Vient de la boucle de
recherche de khoj (`routers/research.py`, prompts `extract_questions` et `plan_function_execution`). Taille S-M.

1. *Une question éclatée en 3 à 5 requêtes*, une notion par requête, sous plusieurs angles (qui, quoi, où, quand,
   pourquoi, comment). Les dates vont dans des filtres (étape 30), pas dans les mots.
2. *Des itérations bornées* : 5 au plus. Par itération : 7 recherches dans le cerveau et le wiki, 3 recherches web et
   2 pages lues au plus. Chaque consigne donnée à un sous-agent (éclaireur) tient seule : il ne sait que ce qu'on lui
   écrit.
3. *Pas deux fois la même recherche.* Le script `skills/recherche/recherche/scripts/deja.py "<requête>"` normalise la
   requête et la compare au journal du dossier de recherche : « déjà faite à l'itération 2, essaie autre chose ».
4. *Ce que khoj ne fait pas* :
   - après chaque itération, un résumé de 5 lignes est écrit dans le dossier : la suite repart de ces résumés, pas de
     tout ce qui a été lu ;
   - la recherche s'arrête quand une itération n'apporte rien de neuf.
5. *Sources numérotées dans le texte*, `[1](url)`, et la liste complète à la fin. Le dossier est rangé dans le wiki
   comme aujourd'hui.

- Fichiers : `skills/recherche/` (SKILL.md, la fiche « recherche », le nouveau script), `agents/eclaireur.md` (la règle
  des consignes qui tiennent seules).
- Tests :
  - `test_scripts_skills` (le script : requêtes égales à la casse, aux accents et à l'ordre des mots près) ;
  - `test_skills_regroupees` ;
  - `test_declencheurs` (aucun faux déclenchement de plus) ;
  - la liste des skills sous 5 000 caractères.

**Étape 35 — La veille sur demande, sans modèle** (cerveau 8.60.0). Vient des automatisations de khoj : une phrase en
langage courant devient une tâche planifiée (`crontime_prompt`), avec le filtre « faut-il vraiment prévenir ? »
(`to_notify_or_not`). Ici, tout est déterministe : aucun modèle (ta réponse du 03/12). Taille M-L.

1. *Une phrase devient une règle* : `brain veille ajoute "chaque lundi à 9h, préviens-moi si la page … change"`.
   - L'analyseur français couvre :
     - « chaque jour », « chaque lundi », « le 1er du mois » ;
     - « à 9h » ;
     - « toutes les 2 heures » (pas moins de 30 min : la veille passe toutes les 30 min) ;
     - une date unique (« le 15/12 »).
   - Une phrase qu'il ne comprend pas est refusée, avec les formes acceptées. Jamais de règle devinée.
   - La règle est relue à l'utilisateur avant d'être gardée, avec sa prochaine date de passage.
2. *Les vérifications possibles* :
   - une échéance proche ;
   - un souvenir à revoir ;
   - un fichier ou un dossier qui a changé ;
   - une page web qui a changé : `wiki_sources.check_url` et `fetch`, adresse locale refusée, `If-Modified-Since`,
     empreinte du texte extrait ;
   - un texte qui apparaît ou disparaît dans une page ou un fichier (« préviens-moi si "en stock" apparaît ») ;
   - un nombre qui passe un seuil (« si le prix passe sous 300 ») : le premier nombre après un libellé donné.
3. *Prévenir seulement si* :
   - la condition est vraie ;
   - et le résultat n'a pas déjà été annoncé (empreinte du résultat).
   Sinon rien, sans trace dans la conversation.
4. *Où arrive le résultat* :
   - au démarrage de la session suivante, une ligne par résultat, 3 au plus (E30) ; sans résultat, le texte du
     démarrage ne change pas ;
   - la page « Cerveau » du coffre ;
   - `brain veille ls`.
5. *Les plafonds* :
   - 20 règles ;
   - une page web lue par règle et par passage ;
   - 10 s par lecture ;
   - un passage manqué (PC éteint) ne se rattrape qu'une fois.
6. *Les commandes* :
   - `brain veille ajoute | ls | retire <n> | essaie <n>` (`essaie` lance la vérification tout de suite et dit ce
     qu'elle aurait annoncé) ;
   - aucun outil MCP de plus.

- Fichiers :
  - nouveaux `brainkit/veille.py` (règles, vérifications) et `brainkit/veille_phrases.py` (analyseur français) ;
  - `auto.py` (une étape de plus dans la passe), `hooks_demarrage.py`, `obsidian.py`, `cli.py`.
- Tests : nouveau `tests/test_veille.py`, qui couvre :
  - l'analyseur (phrases comprises et refusées) ;
  - la prochaine date de passage ;
  - chaque vérification, dont la page web sur un petit serveur local de test (`allow_local`) ;
  - pas deux fois le même résultat ;
  - les plafonds ;
  - un passage manqué.

  Puis `test_demarrage` (texte inchangé sans résultat), `test_consommation`, `test_vitesse_message`.
- Fini quand : une règle « page web » posée sur le serveur de test prévient une fois après un changement, et ne dit rien
  sans changement.

**Étape 36 — Les personas** (cerveau 8.61.0). Vient des agents de khoj (`models/__init__.py:248`) : des consignes, des
outils permis, un savoir et une mémoire propres. Taille M-L.

1. *Créer une persona* : `brain persona cree <nom> --consignes "…" --savoir <pages ou dossier du wiki | projet>
   --outils lecture|web`.
   - Elle devient un sous-agent de Claude Code au niveau de l'utilisateur, hors du plugin, donc jamais écrasé par une
     mise à jour. Le chemin, `~/.claude/agents/<nom>.md`, est à vérifier dans la documentation avant de coder.
   - Les outils sont en lecture seule par défaut. Bash ou l'écriture se demandent en clair.
2. *Son savoir n'est pas copié* (khoj copie les passages et leurs embeddings) : c'est un filtre. Ses `brain q` et
   `brain doc cherche` sont limités à ses pages et à son projet par `--persona <nom>`.
3. *Sa mémoire* : un souvenir écrit par elle porte `meta.persona` (propriété `persona` dans le wiki, aller-retour
   compris ; absent = le cerveau principal).
   - Ses souvenirs ne reviennent pas dans le rappel de la conversation principale, sauf demande.
   - Elle voit les siens, ton profil et tes préférences générales, rien de « perso » sans demande. C'est la règle de B2,
     reprise (E29).
4. *Contrôle à la création et à chaque modification* : les consignes passent par `garde.py` (familles d'injection),
   puis le fichier d'agent produit passe par l'auditeur de skills (`skills_audit.py`). khoj demande ce contrôle à un
   modèle ; ici il est déterministe.
5. `brain persona ls | voir | retire` ; retirer une persona archive ses souvenirs (réversible), sans les effacer.

- Fichiers :
  - nouveau `brainkit/personas.py` ;
  - `store.py` (lecture de `meta.persona` seulement, `store.py` étant à 981 lignes), `search.py` (filtre),
    `wikistore.py`, `cli.py`.
- Tests : nouveau `tests/test_personas.py`, qui couvre :
  - création et refus d'une consigne piégée ;
  - le savoir limité ;
  - une mémoire séparée dans les deux sens ;
  - un `graph.json` 8.45.0 qui se charge ;
  - une 8.45.0 qui lit un graphe avec personas.

  Puis `test_wiki` (aller-retour), `test_rappel`, `test_protection`.

**Ordre proposé** (E31) :
1. 30, la recherche filtrée, petite et sûre, qui sert aux étapes 31 et 34.
2. 31, puis 32.
3. 33 et 34, dans l'ordre que tu veux.
4. 35, puis 36, les deux plus grosses.

Chaque étape est indépendante des blocs B à D.

### Bloc I — Les skills : trier, combler, acquérir (étapes 37 à 40)

Ta demande du 04/12 : consommer moins de tokens avec autant de skills et d'outils (sur ton PC, environ 130 skills,
190 outils MCP et 938 souvenirs), combler les domaines qui manquent, et que le cerveau acquière seul une skill qui
lui manque. Tes réponses du 04/12 : d'accord avec les recommandations (E32, E33), puis « commence l'étape 4 »
(l'étape 40 ici).

Mesuré le 04/12 dans une session cloud, donc sur ton compte claude.ai et pas sur ton PC (aucun dossier de ton PC
n'est ouvert aux sessions cloud) :
- 49 sources, 580 skills et 68 commandes ; leurs descriptions feraient environ 73 000 tokens si toutes étaient
  chargées (estimation haute : certaines copies sont comptées deux fois) ;
- Claude Code n'en montre qu'une trentaine avec leur description, les autres par leur seul nom : elles ne se
  déclenchent presque plus d'elles-mêmes ;
- doublons de thème : 7 plugins Shopify (81 skills), 5 sources SEO, 5 de données marketing, deux skills de
  navigateur qui se recouvrent.

Une partie du plan proposé existait déjà : le tri (`brain eco`, `--plugins`, `--refuser`), le routeur (le réflexe
des skills), l'auditeur (étape 18), la veille sur ce qui ne sert pas (`brain eco --plugins-auto`) et le cerveau en
4D (Bloc E). Restent ces quatre étapes.

**Étape 37 — Mesurer sur ton PC** (toi). `brain eco`, `brain context`, `brain skill ls`, puis `/context` dans
Claude Code ; les chiffres de départ notés dans le cerveau. À faire. Commandes : « Phase 0 » du §11,
résumées par `resume-phase0.py` avant d'être collées.

**Étape 38 — Couper ce qui ne sert pas** (toi, dans claude.ai). Ta réponse du 04/12 : « shopify et seo seulement ».
Liste faite le 04/12 sur les 52 plugins de ton compte (lus dans une session cloud) :
- Gardés, 5 plugins et 36 skills :
  - shopify-plugin : outils Shopify officiels (documentation, GraphQL, Liquid) ;
  - ecom : catalogue et SEO d'une boutique Shopify ;
  - seo-audit : audit SEO et Search Console ;
  - liquid-lsp : aide à l'écriture du Liquid, sans skill ;
  - playwright : navigateur, sans skill.
- Coupés, 47 plugins et 476 skills, dans claude.ai, Personnaliser → Plugins, interrupteur « Disable plugin ». Claude
  Code les retire à son prochain démarrage, et le même interrupteur les remet.
  - Les cinq autres plugins Shopify, faits pour créer des apps ou des thèmes : shopify-app-builder, shopify-devkit,
    storefront-theme-kit, liquid-skills, shopify-polaris.
  - Les autres plugins de SEO : searchfit-seo, et ceux qui font aussi du SEO en plus de leur métier : marketing,
    brightdata-plugin, nimble.
  - Tous les autres : adspirer-ads-agent, agent-estimate, analytics-skills, assistantlabs, brand-voice, canva,
    caveman, commercial-legal, common-room, cowork-plugin-management, customer-support, cv-builder, data, design,
    desktop-commander, engineering, enterprise-search, figma, finance, human-resources, humanizer, kindle-companion,
    learn-with-coursera, legal, noibu, operations, pdf-viewer, postiz, product-management, product-tracking-skills,
    productivity, sales, seal-copilot, supermetrics-marketing, unreal-engine-skills-for-claude-code, vercel, vpai,
    writing-skills.
- Skills perso de claude.ai à éteindre (Personnaliser → Skills) : ecommerce-dropshipping, seo-marketing,
  business-vente-funnel et video, que cerveau-ecommerce dit remplacer.
- Ensuite, sur ton PC : `brain eco --plugins` pour les plugins installés sans claude.ai et jamais utilisés depuis
  30 jours, s'il en reste.

Réussi quand chaque skill restante garde sa description dans la liste (`/context` le montre). À faire (toi).

**Étape 39 — Combler les manques** (tes skills perso claude.ai, écrites dans une session, importées par toi). Ta
réponse du 04/12 : la finance d'abord ; tu es en micro-entreprise.
- Finance : skill `finance-micro-entreprise`, **faite le 04/12**.
  - Fichiers : la source dans `skills-perso/`, l'archive à importer faite par `skills-perso/emballer.py`, les tests
    dans `tests/test_skills_perso.py`.
  - Elle ne refait pas ce que la skill ecommerce du cerveau a déjà (marge par commande, trésorerie sur 13 semaines).
  - Elle ajoute un calculateur (`scripts/micro.py`) : ce que prend l'URSSAF, ce qui reste, la somme à mettre de
    côté, l'impôt avec ou sans versement libératoire, et la date à laquelle les seuils de TVA et de CA seront
    atteints.
  - Elle explique aussi la CFE, les registres, les factures, les échéances, et quand regarder vers une société.
  - Les valeurs de 2026 ont été vérifiées le 04/12, chacune avec son article et sa source. Celles qu'elle partage
    avec la skill ecommerce sont identiques, et un test les compare : les deux se mettent à jour ensemble, chaque
    janvier.
- Vidéo, puis vente : à faire.
- À faire par toi : importer l'archive dans claude.ai (Personnaliser → Skills → Ajouter), puis lui donner ton profil
  une fois (activité, date de début, ACRE, versement libératoire, CA de l'année).

**Étape 40 — Acquérir une skill qui manque** (cerveau 8.53.0) : **faite le 04/12**. Les étapes 29 et 31 à 36 prennent
chacune la version suivante (8.55.0 à 8.61.0, l'étape 41 ayant pris la 8.54.0).
- Commande `brain acquerir chercher | installer | voir | accepter | liste | maj | retirer` (`brainkit/acquerir.py`,
  `acquerir_sources.py`). Codes de sortie : 0 fait, 1 attend ton oui, 2 refusée, 3 erreur.
- Pas une skill de plus : une fiche de securite (`skills/securite/acquerir/fiche.md`), qui renvoie à l'auditeur. La
  liste des 25 skills passe de 4 996 à 4 998 caractères, sous son plafond de 5 000 : la description de securite dit
  aussi « trouver et installer une skill tierce » et perd « connexion », et 11 déclencheurs s'ajoutent hors de la
  liste (`metadata.triggers`).
- `chercher` montre d'abord ce que tu as déjà (skills perso, plugins, compte claude.ai), puis prompts.chat et GitHub ;
  les textes des sites sont nettoyés et présentés comme des données.
- Sources : GitHub (la branche est résolue une fois en commit, l'arbre lu en une demande, chaque fichier à ce
  commit, à une adresse construite par le cerveau et jamais reprise d'une réponse), prompts.chat (`get_skill`),
  dossier local. Bornes : 200 fichiers, 1 Mo chacun, 10 Mo en tout. Un dépôt sans chemin liste ses skills.
- Rien n'est lancé : les octets vont en quarantaine (`acquerir/quarantaine/`), puis à l'audit de l'étape 18, plus ce
  que la lecture a écarté (lien symbolique ou chemin qui sort du dossier : refusée ; sous-module, fichier trop gros
  ou nom impossible sous Windows : à vérifier).
- Verdicts (E32) : sûre, installée seule dans `~/.claude/skills/<nom>/` (réglage `acquerir.auto`) ; à vérifier,
  gardée en quarantaine jusqu'à `accepter <nom> --empreinte <e>` après ton oui, l'accord étant lié aux octets
  montrés ; refusée, jamais (aucune option ne force), la source notée.
- Trace : registre `acquerir/registre.json` (source, commit, empreinte, verdict, accord) ; marque `.cerveau-acquise`
  (une skill acquise n'est jamais envoyée par l'échange comme si elle était à toi) ; fiche « reference » dans le
  cerveau, remplacée à chaque mise à jour, terminée au retrait.
- Retour arrière : `retirer` met le dossier de côté (`acquerir/retirees/`), `retirer --precedente` remet la version
  d'avant la dernière mise à jour. Jamais écrasées : une skill à toi, un nom de skill du cerveau, une skill acquise
  modifiée chez toi (sauf `--forcer`, ta version devenant la version d'avant).
- Tests : nouveau `tests/test_acquerir.py` (42 vérifications ; GitHub et prompts.chat simulés, vraie commande sur des
  dossiers locaux) ; `test_skills_regroupees` (6 phrases mènent à securite, 4 n'y mènent pas, la fiche est liée).
- Pas fait : les outils en ligne de commande (paquets npm ou pip) par le même circuit ; le repérage d'une lacune par
  un hook (c'est Claude qui la repère, guidé par la fiche) ; le catalogue skills.sh (find-skills), non branché.

**Audit du contexte de Claude, hors numérotation** : **fait le 09/12**, sans nouvelle version du plugin (aucun fichier
livré ne change, comme l'étape 39). Ta demande : audit de tout le contexte, refonte, vraies modifications ; le plugin
`ecommerce` fait foi. Rapport : `docs/rapports/audit-contexte-2026-12-09.md` (4 critiques, 5 majeurs, 5 mineurs,
5 manques).
- Une seule source pour l'e-commerce : `python skills-perso/emballer.py cerveau-ecommerce <dossier>` fabrique
  l'archive claude.ai depuis `skills/ecommerce` (corps = `assets/prompt-maitre.md`, modules et outils hors ligne
  identiques, description qui renvoie à `cerveau:ecommerce` dans Claude Code).
- `juridique-conformite` et `recherche-produit-arbitrage` : sources dans `skills-perso/`, avec quand et quand pas ;
  leurs directives d'origine gardées mot pour mot.
- Ordre de priorité des consignes écrit dans les deux CLAUDE.md et l'agent `architect` ; le méga-prompt v1.0 passe
  derrière les décisions, les ADR et le plan ; la plateforme se travaille dans `plateforme/` (à la racine, trois de
  ses hooks ne tournent pas).
- Tests : nouveau `tests/test_contexte.py` (chaque chemin, test, agent, skill, cible `make` et renvoi `cerveau:x`
  cité existe ; les nombres du CLAUDE.md sont justes) ; `test_skills_perso` (archive e-commerce, en-têtes et renvois
  de toutes les skills perso) ; `test_verifier` (le hook de fin de tâche lance ces deux tests).
- À faire par toi : remplacer dans claude.ai `cerveau-ecommerce`, `juridique--conformité`,
  `recherche-produit--arbitrage` par les archives, réimporter `finance-micro-entreprise` (un renvoi a changé),
  remplacer ta préférence par celle d'A1 et éteindre les cinq skills d'A2 (tranchés le 09/12), puis les étapes 38
  et 37.
- Pas fait : repérer seul un doublon entre une skill claude.ai et le plugin (backlog) ; ajouter les hooks de la
  plateforme à la racine (ils bloqueraient le serveur MCP du cerveau et lanceraient le ruff de la plateforme sur le
  plugin).

### Bloc J — La refonte par pôles (plugin et ton PC, étapes 41 à 52)

Ta demande du 04/12 : un plan de refonte en 7 phases, par ordre d'impact, avec son méga-prompt (8 pôles métier, un
routeur à 4 niveaux, l'acquisition de skills sous quarantaine, un graphe daté dans Obsidian, une boucle
d'amélioration). Ce plan a été écrit dans une session lancée en `-p`, qui ne pouvait lire ni `~/.claude` ni ce dépôt.
Ses chiffres sont donc des cibles, pas des mesures. Tes réponses du 04/12 :
- intégrer ce plan ici, puis lancer la phase 0 ;
- tu pousses la branche `refonte-rust` (E34) ;
- la phase 0 passe par des commandes PowerShell dont tu colles la sortie ;
- pôles et domaines forment deux axes reliés (E35).

Ce bloc a été écrit le même jour que le Bloc I, dans une autre session : il s'appelait aussi « Bloc I », avec les
étapes 37 à 50 et les décisions E32 à E38. Il a été renuméroté à la fusion, et ce qui se recoupe est réuni :
- ta phase 0 (mesurer) est l'étape 37 ; les commandes « Phase 0 » du §11 servent à la faire ;
- les coupes de ta phase 1 rejoignent l'étape 38. La liste claude.ai y est déjà ; les candidats de ton plan, sur ton
  PC, sont au §11 (« Étape 38, les coupes sur ton PC ») ;
- ta phase 4 (acquisition) est l'étape 40, faite (`brain acquerir`, 8.53.0), sous la décision E32. Il en reste deux
  points : la licence lue (fichier `LICENSE`, identifiant SPDX) et les outils en ligne de commande à version figée.
  Ils seront repris si l'usage le demande ;
- le reste devient les étapes 41 à 52 : 41 nettoyer (doublons et outils), 42 router, 43 à 50 les huit pôles, 51 le
  graphe, 52 la boucle.

Les versions sont numérotées au moment de chaque étape. L'étape 41 (code) a pris la 8.54.0 le 04/12. Les étapes 29 et
31 à 36, pas encore faites, passent de 8.55.0 à 8.61.0.

**Pour reprendre** : `GO étape 37` après avoir collé la sortie des commandes « Phase 0 » du §11. Une étape par
session, avec passation écrite et `/clear` entre deux étapes : la refonte ne doit pas produire les sessions longues
qu'elle combat. Le modèle lit ce bloc, le Bloc I, les décisions E32 à E39 du §10 et les fichiers cités. Si un point
reste flou, il écrit un complément de plan, puis il code.

**J.1 Ce que le cerveau 8.53.0 fait déjà.** Lu dans le code le 04/12. Ces points ne demandent pas d'étape, sauf
pour combler un manque.

| Ton plan | Déjà là |
|---|---|
| Usage de chaque skill sur 30 jours | `brain skill ls tout` : chaque skill, soufflée N fois, chargée N fois ; `brain apprendre etat` : déclencheurs manqués |
| Plugins et serveurs MCP inutilisés | `brain eco` propose les plugins sans usage depuis 30 jours, sans rien couper (E6) ; `--desactiver`, `--refuser` (outils MCP retirés du contexte), `--annuler` |
| Connecteurs et MCP branchés | `brain outils ls` (outils par serveur, phrases), `brain outils scan` |
| Coût au démarrage, tokens | `brain context`, `brain tokens --hours N`, `brain bench` |
| Sessions longues | Alerte à l'utilisateur à 150 000 puis 300 000 tokens de contexte, une fois par palier (`eco.alerte_contexte`) ; `brain tokens --garde` (toutes les 2 h), `autoCompactWindow` à 200 000 (mode éco), skill `passation` |
| Réflexe « quelle skill pour ce message » | `declencheurs.py`, `brain skill test` et `brain skill trig`, `test_declencheurs` |
| Skills spécialisées derrière un aiguillage | Étape 5 : `design`, `animation`, `composants`, `web` lisent la bonne fiche au besoin ; liste à 4 998 caractères sous 5 000 (étape 40) |
| Contrôle et acquisition d'une skill tierce | `skills_audit.py` (étape 18) : sûre, à vérifier ou refusée ; `brain acquerir` (étape 40) : quarantaine, audit, version figée, retour arrière |
| prompts.chat | `brain prompts`, texte filtré (étape 2) ; source de `brain acquerir chercher` |
| Liens typés, axe temps | 8 relations, dont `depends_on`, `supersedes` et `contradicts` ; `supersede` avec date de fin ; recherche à une date (Bloc E) |
| Wiki = coffre Obsidian, santé du wiki | `brain export --vault`, `brain wiki lint` (orphelines, doublons, contradictions) |
| Rêve hebdomadaire, archiviste | `brain dream`, agent `archiviste`, `brain auto` |
| Délégation | `brain delegation`, agents `eclaireur` et `ouvrier` |
| SEO et GEO | La skill `ecommerce` couvre déjà le SEO et le GEO d'une boutique |
| Vérifier avant de dire « fini » | Skill `preuve-avant-fini` (reprise d'obra, comme `verification-before-completion` de Superpowers) |

**J.2 Écarts avec ton méga-prompt, et ce qui en est fait**
- *Rust* : le méga-prompt dit « code en Rust, branche refonte-rust ». Ce dépôt suivait E12 (Python partout). Tu
  pousses `refonte-rust` (E34). Les étapes 43 à 50 ne dépendent pas du langage : Markdown, références. Les étapes de
  code (42, 51, 52) attendent la lecture de la branche. D'ici là, le `CLAUDE.md` vaut tel quel : Python sans
  dépendance, `brain.exe` intouché. L'interdit sur `brain.exe` ne change que par toi, une fois son code dans le
  dépôt. Ta réponse du 04/12 pour l'étape 41 : Python maintenant, porté en Rust quand la branche arrive.
- *`audit-contexte.js` et `aide.py`* ne sont pas dans ce dépôt : la phase 0 les cherche sur ton PC. Aucun des deux
  n'est lancé avant que Claude l'ait lu.
- *Agent `verificateur`* : il n'existait pas ; le plugin avait `archiviste`, `eclaireur` et `ouvrier`. Créé à
  l'étape 41 (8.54.0).
- *Sauvegardes* : ta règle (« tout retrait = désactivation + sauvegarde dans `~/.claude/backups/<date>` + commande
  de retour ») s'applique aux Blocs I et J. Elle s'ajoute à la sauvegarde du cerveau (E7) sans la remplacer.
- *Le plugin est publié à tes amis* : un pôle du plugin ne garde que la méthode générale. Ce qui est à toi (ta
  boutique, tes chiffres, tes clients, tes projets) va dans ton wiki ou reste en skill perso (E33, E37).
- *Budgets du dépôt* : ils tiennent pendant tout le bloc. Ce sont un hook sous 150 ms à 3 000 souvenirs, un texte du
  démarrage et des outils MCP pas plus longs, le rappel à 58/62, la liste des skills sous 5 000 caractères et aucun
  fichier au-delà de 1 000 lignes.
- *« % de limite par semaine »* : aucun fichier local ne le donne `[VERIFICATION REQUIRED]`. ccusage donne les
  tokens et un coût calculé au prix de l'API, pas ta part de l'abonnement.

**J.3 Les pôles et les domaines (E35)**

Les pôles rangent les skills et le routeur. Les domaines (E19) rangent les souvenirs. Chaque pôle a un domaine
principal, et le lien se lit dans une table du code. Aucun souvenir n'est réécrit. Pour la vidéo, la vente et la
finance, E33 tranche : ce qui t'est propre va dans tes skills perso claude.ai (étape 39 ; la finance y est déjà,
`finance-micro-entreprise`). Le pôle du plugin ne garde que la méthode générale.

| Pôle | Domaine | Skills du plugin qui y passent | À fusionner depuis tes skills perso (ton plan, à confirmer par l'étape 37) |
|---|---|---|---|
| 1. SEO + GEO | contenu | `ecommerce` (partie SEO et GEO) | ta skill d'expert SEO de la boutique (nom perso, hors du dépôt public), MCP `gsc` |
| 2. Algos des plateformes | contenu | `youtube` (partie algorithme), `fortnite` (Discover) | `social`, `influencer-marketing` |
| 3. Vidéo et montage | contenu | `youtube` (script, coupes, Shorts), `animation` | `animate`, `motion-design` ; la skill perso vidéo de l'étape 39 |
| 4. Vente | business | `carriere-commerciale` (débrief d'appel) | `copywriting`, `cro`, `offers`, `marketing-psychology`, `emails` ; la skill perso vente de l'étape 39 |
| 5. Finance | finance | `factures-recus`, `ecommerce` (prix et marges) | `finance-micro-entreprise` (skill perso, étape 39) |
| 6. Design et web | code | `design`, `composants`, `logo-design`, `web`, `replica` | `impeccable`, `taste-skill` (déjà fiches de `design` depuis l'étape 5 : doublons probables) |
| 7. Code et outils | code | `securite` (dont `acquerir`), `spec-kit`, `preuve-avant-fini`, `public-apis`, `rea`, `automaton` | 2 skills de Superpowers (E36) |
| 8. Méta | infra | `brain`, `recherche`, `conseil`, `passation`, `cuisine-moi`, `apprendre-en-livrant`, `obsidian` | `cerveau-efficacite`, `delegation` |

`demenagement` reste hors pôle, dans le domaine perso.

**Étape 41 — Nettoyer : doublons et outils** (ta phase 1 ; un peu de code, puis ton PC). Taille M. **Code fait le
04/12** (cerveau 8.54.0) : l'outil du point 1, les points 3 et 4. Restent sur ton PC, après ton oui : la fusion des
doublons (point 1) et Superpowers (point 2). Les coupes de ta phase 1 sont à l'étape 38.
1. *Doublons perso / `cerveau:`* : `ecommerce`, `obsidian`, `recherche`, `securite`, `logo-design`, `public-apis`,
   `replica`, `youtube`, plus ceux que l'étape 37 trouve.
   - Tu pousses tes skills perso dans la branche `refonte/skills-perso` (E37, commande donnée à ce moment-là).
   - Nouveau `brain skill compare <perso> <cerveau>` : il liste les consignes qui ne sont que d'un côté, après
     normalisation (accents, casse, puces). C'est la preuve « zéro règle perdue ».
   - Une seule version reste, la plus complète. L'autre est désactivée et sauvegardée.
2. *Superpowers* (E36), sur ton PC, avec le bloc du §11.
3. *Sessions longues* : l'alerte existait déjà (vu en écrivant l'étape). Le hook `UserPromptSubmit` lit le dernier
   `usage` du transcript, seulement sa fin, et prévient l'utilisateur à chaque palier de `eco.alerte_contexte`
   (150 000 et 300 000 tokens par défaut, E38), une fois par palier et par session.
   - Ajouté : son message propose d'abord la passation, puis `/clear` (même sujet), ou `/clear` seul (nouveau sujet).
   - Pas de deuxième réglage `sessions.alerte_k` : un seul suffit, et une alerte tous les 50 000 tokens se règle par
     `brain config eco.alerte_contexte "[150000, 200000, 250000, 300000]"`.
4. *Agent `verificateur`* : Sonnet, en lecture et commandes de test seulement, description de 200 caractères au plus.
   Il relit la preuve de fin de chaque étape.
- Fichiers : un nouveau `brainkit/skills_compare.py` (`skills.py` frôle les 1 000 lignes), `brainkit/hooks_message.py`,
  `agents/`, `brainkit/reglages_doc.py`.
- Tests :
  - nouveau `tests/test_skills_compare.py` ;
  - l'alerte : `test_eco` la couvrait déjà (transcript sous et au-dessus du palier, une seule alerte, palier suivant,
    réarmée après `/clear`) ; il vérifie en plus que la passation est proposée avant `/clear` ;
  - `test_vitesse_message` (le hook reste sous 150 ms) et `test_consommation`.
- Critère : contexte de démarrage mesuré avant et après (`/context`, `brain context`) ; `brain bench` sans régression.
- ✅ Code fait le 04/12 (cerveau 8.54.0 ; d'abord publié en 8.53.0, renuméroté quand l'étape 40 a pris ce numéro dans
  `main`) :
  - `brain skill compare <A> <B>` (`brainkit/skills_compare.py`) : A et B sont un nom de `brain skill ls`, un dossier
    ou un fichier. Il lit tous les `.md` de la skill, sans dossier caché ni lien symbolique, et découpe en consignes :
    phrases, puces, lignes de tableau, commandes citées, description de l'en-tête. Deux consignes sont identiques
    après normalisation (accents, casse, gras, liens), ou reformulées si leurs mots se recouvrent à 60 %. Il liste ce
    qui n'est que d'un côté, avec `fichier:ligne`. Code 0 si une version contient l'autre (on peut garder celle-là),
    1 si chacune a ses consignes, 2 si l'une est introuvable, vide ou si l'usage est faux. 0,15 s sur `design` contre
    `composants` (722 et 152 consignes).
  - L'alerte de contexte propose `/cerveau:passation`, puis `/clear`, quand le sujet continue.
  - Agent `cerveau:verificateur` (Sonnet ; Read, Grep, Glob, Bash ; description de 187 caractères) : il relance les
    preuves, ne modifie rien, rend « prouvé », « non prouvé » ou « faux ». Il est absent de la ligne de démarrage
    (`delegation.ON_DEMAND` : le texte du démarrage ne s'allonge pas), et la skill `preuve-avant-fini` le cite.
  - Tests : nouveau `test_skills_compare` (27 vérifications, en échec sans le module) ; `test_eco` (passation avant
    `/clear`) et `test_delegation` (vérificateur : aucun outil d'écriture, hors de la ligne de démarrage) échouent
    sans le changement. `brain bench` : rappel 58/62, 0 faux rappel sur 38, hooks à 130, 82 et 55 ms (démarrage,
    message, fin de tâche).
  - Reste, sur ton PC et après ton oui : la fusion des doublons (point 1) et Superpowers (point 2). La mesure
    `/context` avant et après se fait à la porte ci-dessous.

**Porte après les étapes 38 et 41** (ta recommandation) : une semaine d'usage normal, puis les commandes « Phase 0 »
relancées. Si le gain est faible, le problème vient des sessions longues et non des skills : l'étape 42 est revue
avant de construire les pôles.

**Étape 42 — Le routeur à quatre niveaux** (ta phase 2). Taille M-L. Même modèle que l'étape 5 : un aiguillage
lit la bonne fiche.
1. *L0* : une skill par pôle dans la liste de Claude Code, avec une ligne et ses déclencheurs.
   - Les skills spécialisées sortent de la liste (`disable-model-invocation`, ou fiche sous leur pôle) et restent
     appelables par leur pôle.
   - Cible : la part du plugin dans la liste sous 3 300 caractères, soit environ 1 500 tokens au taux de 2,2
     caractères par token du cerveau.
2. *L1* : la fiche du pôle, 7 000 caractères au plus. Le hook l'injecte une seule fois par session et par pôle, et
   seulement quand le réflexe est sûr de lui. Sinon il souffle le nom de la skill, comme aujourd'hui. Un faux
   déclenchement coûte 7 000 caractères : le banc le mesure.
3. *L2* : les références, lues par plages ou par `brain doc cherche` (étape 31, à venir). *L3* : les scripts, dont
   seule la sortie revient.
4. La table pôle ↔ domaine (J.3) est dans un nouveau `brainkit/poles.py`. Le domaine d'un souvenir sans domaine
   s'en déduit à la lecture, sans migration.
- Tests :
  - nouveau `tests/test_poles.py`, avec 40 phrases écrites comme tu écris : fautes, phrases composées, cas négatifs.
    Elles sont tirées de tes messages (journal du cerveau), validées par toi et réécrites sans rien de personnel,
    car le dépôt est publié ;
  - `test_declencheurs`, `test_skills_regroupees`, `test_consommation`.
- Critère : bon pôle pour au moins 38 phrases sur 40, aucun faux déclenchement sur les négatives.

**Étapes 43 à 50 — Les huit pôles** (ta phase 3). Taille M chacune, une PR par pôle, dans cet ordre :
- 43, SEO + GEO ;
- 44, algos des plateformes ;
- 45, vente ;
- 46, vidéo et montage ;
- 47, finance ;
- 48, design et web ;
- 49, code et outils ;
- 50, méta.

Gabarit commun à chaque pôle :
1. `SKILL.md` court : quand s'en servir, quand ne pas s'en servir, la méthode en étapes, le critère de réussite.
2. `references/` sourcées et datées. Chaque référence porte `verifie_le` et `perime_le` : 60 jours pour les algos des
   plateformes, le SEO et le GEO, 12 mois pour le reste. `brain skill check` signale une référence périmée.
3. `scripts/` en bibliothèque standard, ou appels à des CLI locaux à version figée (ffmpeg pour la vidéo).
4. `tests/` : 10 cas réels tirés de tes projets, réécrits sans rien de personnel.
5. D'abord fusionner l'existant, contrôlé par `brain skill compare`. Les trous ne sont comblés qu'ensuite, par la
   skill `recherche`, avec source et date, ou `[VERIFICATION REQUIRED]`, ou par `brain acquerir` (étape 40).

Points propres à certains pôles :
- 43 : une fiche GEO autonome (être cité par les assistants IA) ; tes CTR des titles réécrits le 08/10 entrent dans
  ses cas de test.
- 44 : une référence par plateforme.
- 45, 46 et 47 : la part qui t'est propre reste dans tes skills perso (E33, étape 39).
- 46 : une chaîne 100 % locale, avec transcription, découpe, sous-titres et export ffmpeg. Le moteur de
  transcription de `aide.py transcris` est à lire avant de s'en servir.
- 47 : trésorerie, prix et fiscalité, avec les articles de loi cités et datés ; `finance-micro-entreprise` (étape 39)
  et la skill `ecommerce` partagent déjà leurs valeurs, vérifiées par un test.
- 50 : le Drive pour `/recycler`, ton échéance en retard, entre dans ses cas de test.

Croissance 100 % gratuite, aucune pub payante.
- Critère : 10 cas sur 10 par pôle, vérifiés par l'agent `verificateur` ; `test_skills_regroupees` vert ; la liste
  des skills sous son plafond.

**Étape 51 — Le graphe daté** (ta phase 5). Taille M. Presque tout existe (J.1) ; il manque trois choses.
1. Une page-carrefour par pôle dans le wiki, avec un bloc généré : ses skills, ses références et leur péremption, les
   souvenirs de son domaine.
2. Un lien `source` (le souvenir s'appuie sur cette page ou cette URL), en plus de `depends_on`, `supersedes` et
   `contradicts`, avec l'aller-retour wiki et une clé française. À vérifier avant de coder : une version 8.53.0 doit
   lire un graphe qui contient une relation qu'elle ne connaît pas.
3. Le rêve de l'archiviste chaque semaine par `brain auto` : il fusionne les doublons, marque les pages périmées,
   n'invente aucun fait.
- Tests : `test_wiki`, `test_wiki_conflits`, `test_temps`, un nouveau cas « graphe récent lu par la 8.53.0 ».
- Critère : `brain wiki lint` sans orpheline ni doublon sur ton wiki (938 pages d'après ton plan, à mesurer).

**Étape 52 — La boucle d'amélioration** (ta phase 6). Taille M.
1. Après chaque tâche, une ligne dans le journal :
   - pôle utilisé ;
   - tokens dépensés, lus dans `usage` du transcript ;
   - réussite du premier coup. Elle est déduite de ton message suivant (correction, « ça marche pas », reprise),
     donc estimée : la règle est réglable.
2. Un échec devient un apprentissage (`brain apprendre`) et un cas proposé aux tests du pôle, jamais ajouté sans toi.
3. Nouveau `brain revue` mensuel :
   - pôles et références périmés ;
   - skills et outils sans usage (le tableau de l'étape 37, refait par le code) ;
   - indicateurs : coût par tâche réussie, contexte au démarrage, part du cache (`cache_read` sur le total).
     Le « % de limite par semaine » attend une source fiable (J.2).
- Tests : nouveau `tests/test_boucle.py`, puis `test_hooks_situations` et `test_vitesse_message`.

## 10. Décisions demandées

| # | Décision | Ma recommandation |
|---|---|---|
| E1 | `python` absent sur Mac et Linux | **Tranché le 21/11 : pas de lanceur**, Python direct (le lanceur coûtait +39 ms par hook sous Windows avec Git Bash, +200 à +280 ms sans) |
| E2 | Place des skills dans le contexte (mode éco : 0,5 %) | **Tranché le 21/11 : 0,5 % et `skillListingMaxDescChars` à 250** (étape 5) |
| E3 | Rappel de mémoriser en fin de tâche (hook Stop) | **Tranché le 20/11 : seulement quand une phrase durable a été dite, texte deux fois plus court** (étape 2) |
| E4 | Seuil du rappel (`min_cov`) | **Réglé par le banc d'essai de l'étape 3 : 0,5 reste**, 0,4 rappelait un mauvais souvenir |
| E5 | Veille PC qui ferme des processus | **Tranché le 20/11 : lister et proposer**, plus rien fermé sans ton accord (étape 2) |
| E6 | Plugins et skills désactivés tout seuls | **Tranché le 20/11 : te les proposer**, plus rien coupé sans ton accord (étape 2) |
| E7 | Sauvegarde sans second disque | **Tranché le 21/11 : dans ton dossier personnel** (`~/Sauvegardes-cerveau-Claude`), annoncé une fois (étape 7) |
| E8 | Retirer les skills humanizer et vercel (tes plugins les ont déjà) | **Tranché le 21/11 : retirées** ; leurs phrases mènent aux skills de tes plugins (étape 5) |
| E9 | Code de la plateforme qui sert seulement avec un budget API (≈ 6 000 lignes) | Le mettre de côté dans une branche, pas le supprimer |
| E10 | prompts.chat actif par défaut | Le garder, maintenant que son texte est filtré ; le couper si tu ne t'en sers pas |
| E11 | Fusionner la PR des correctifs sûrs et publier 8.24.0 | **Fait le 20/11** |
| E12 | `brain.exe` (Rust 8.18.2) tant que son code source n'est pas dans le dépôt | **Tranché le 20/11 : Python partout, puis optimiser en Rust.** Fait : `brain.exe` ne tourne plus que sur demande (`BRAIN_IMPL=rust`), tous les correctifs valent sous Windows. Ensuite (D2) : tu ajoutes le code Rust au dépôt ; Claude y reporte les correctifs faits depuis la 8.18.2, l'optimise, et l'exe est construit en CI |
| E13 | ADR-013 (« pas de yfinance ») contre l'étape 9 du plan v2 | **Tranché le 21/11 : l'ADR-013 fait foi**, le plan v2 corrigé (étape 9) |
| E14 | Retraits de cas d'évaluation réservés par R9 | **Validés le 23/11** : ADR-021, 046, 050, 057, 060, 063 (le retrait) et 068 |
| E15 | 39 ADR encore « proposé » (dont l'ADR-073, 27/11) | À relire dans `docs/adr/A-VALIDER.md` (ta réponse du 23/11 : relire d'abord) |
| E16 | Graphiti, mem0 ou une base de graphe pour le cerveau en 4D | **Tranché le 24/11 : reprendre leurs idées, ne rien installer** (Bloc E) |
| E17 | Recherche par embeddings | **Tranché le 24/11 : le rappel reste lexical**, avec un filtre par validité en plus (étape 12) |
| E18 | Modèle qui exécute le Bloc E | **Tranché le 24/11 : Opus 5.5**, tu changes le modèle de la session toi-même |
| E19 | Liste des domaines, pour l'axe « domaine » (étape 11) | **Appliquée le 24/11 telle que recommandée**, proposée et non imposée (le `--domaine` libre existait déjà). Sept domaines portés par le projet : code, business, contenu, finance, infra, recherche, perso. À toi de corriger la liste |
| E20 | Vérification en fin de tâche dans ce dépôt (étape 10) | **Appliquée le 24/11 telle que recommandée** (ton GO, sans autre consigne) : le lint et les tests des fichiers touchés ; tous les scripts (3 min 50 mesurées le 24/11 sous Linux) restent pour la CI. À changer si tu veux tout lancer |
| E21 | Où garder un lien terminé en mode wiki (étape 11) | **Appliquée le 24/11 telle que recommandée.** Dans une propriété `anciens_liens` de la page, pour qu'il survive à une reconstruction de `graph.json` |
| E22 | Réglages de gouvernance (étape B3) | Voir `docs/reglages-a-trancher.md`. Les réponses qui débloquent le plus : ton courtier et ses frais, ton identifiant Discord, tes dépôts et l'image des contrôles, puis l'univers paper et tes exclusions. Budgets en euros, promotion N4 et fenêtre de retour arrière : rester à `A_DEFINIR` |
| E23 | Où ranger le dossier du déménagement (Bloc G) | Dans tes documents, hors de `~/.claude`, un dossier par déménagement ; il entre dans ta sauvegarde habituelle |
| E24 | La skill `demenagement` se déclenche seule, ou sur demande | **Appliquée le 03/12 telle que recommandée** (ton « go étape 23 ») : seule. Sa ligne coûte 199 caractères ; avec la skill conseil, il en reste 4 dans la liste. À toi de dire si tu la veux sur demande seulement |
| E25 | Ce que le cerveau garde en mémoire du déménagement | Les à-faire datés et tes décisions ; pas l'inventaire, pas les montants, pas les adresses |
| E26 | Déménageurs ou utilitaire avec des amis | À trancher sur tes devis (étape 27) ; le rétroplanning de l'étape 25 prévoit les deux |
| E27 | Outil MCP des passages du wiki (étape 31) | Un seul outil `wiki_lire` dans le groupe wiki, listé seulement si `mcp.groupes` le demande : la liste par défaut ne bouge pas |
| E28 | Pages proches : dans la page ou sur demande seulement (étape 32) | Dans le bloc généré du bas de page, recalculé pour les pages changées. Sinon chaque rêve toucherait des centaines de pages dans git |
| E29 | Ce que voit une persona (étape 36) | Ses souvenirs, ton profil et tes préférences générales, jamais « perso » sans demande ; ses souvenirs restent hors du rappel principal |
| E30 | Où arrivent les résultats de la veille (étape 35) | Au démarrage suivant (3 lignes au plus, rien sans résultat), dans la page « Cerveau » et dans `brain veille ls`. Pas de notification Windows |
| E31 | Ordre du Bloc H | 30, 31, 32, puis 33 et 34, puis 35 et 36 |
| E32 | Liberté de l'acquisition (étape 40) | **Tranché le 04/12** : « sûre » s'installe seule, avec une trace et un retour arrière ; « à vérifier » attend ton oui ; « refusée » jamais |
| E33 | Où ranger les nouvelles skills (Bloc I) | **Tranché le 04/12** : l'acquisition dans le plugin (code et tests), en fiche de securite pour tenir sous le plafond de la liste ; vidéo, finance et vente dans tes skills perso claude.ai |
| E34 | Langage de la refonte (Bloc J) | **Tranché le 04/12 : tu pousses `refonte-rust`.** Claude la lit, puis écrit un complément : ce que couvre le Rust, sa construction en CI (D2), les étapes du Bloc J qui s'y écrivent. E12 est revu à ce moment-là ; jusque-là, Python partout et `brain.exe` intouché (étape 41 : Python maintenant, ta réponse du 04/12) |
| E35 | Pôles et domaines (Bloc J) | **Tranché le 04/12 : deux axes reliés** (table J.3), aucun souvenir réécrit. À toi de corriger la table |
| E36 | Superpowers (étape 41) | Désactiver le plugin entier par `brain eco --desactiver`, réversible : un hook d'un plugin ne se coupe pas seul. Source : doc de Claude Code, code.claude.com/docs/en/hooks.md, lue le 04/12/2026 (« There is no way to disable an individual hook while keeping it in the configuration » ; seuls existent le plugin entier, `enabledPlugins`, et `disableAllHooks` pour tous les hooks). Les skills d'un plugin désactivé ne sont plus chargées (plugins/loading.md, même date). `verification-before-completion` existe déjà (`preuve-avant-fini`). `systematic-debugging` et `writing-plans` deviennent des skills perso sur demande, licence vérifiée |
| E37 | Tes skills perso à fusionner (étapes 41 et 43 à 50) | Tu les pousses dans la branche `refonte/skills-perso`. Ce qui est général et sous licence compatible entre dans le plugin. Ce qui est à toi (boutique, chiffres, clients) reste perso (E33) ou va dans ton wiki, jamais dans le plugin publié |
| E38 | Seuil de l'alerte de contexte (étape 41) | 150 000 tokens (ton plan), sous l'`autoCompactWindow` de 200 000. L'alerte existait déjà : paliers `eco.alerte_contexte` (150 000 et 300 000), une fois chacun. Une alerte tous les 50 000 : `brain config eco.alerte_contexte "[150000, 200000, 250000, 300000]"` |
| E39 | Ordre des Blocs I et J | 37 et 38, puis 41 ; une semaine d'usage normal, puis 42 ; les pôles 43 à 50 dans l'ordre de ton plan, 51 et 52 ensuite. Une étape par session |
| A1 | Ta préférence claude.ai « pose-moi les questions nécessaires… », appliquée à chaque message (audit du 09/12) | **Tranché le 09/12** : la remplacer par « Pour une tâche complexe, coûteuse ou irréversible, pose-moi d'abord les questions dont dépend la réponse (5 au plus). Sinon, avance avec des hypothèses écrites. » Elle s'accorde alors avec cerveau-efficacite, le style concis et la skill e-commerce. Geste à toi : la coller dans les réglages de claude.ai, à la place de l'ancienne |
| A2 | Cinq skills perso sans rapport avec ton usage : docstring (PyTorch), website-maintainer (site de Repomix), performance-analysis (Claude Flow), skill-installer (Codex), model-usage (CodexBar, macOS) | **Tranché le 09/12** : les éteindre dans claude.ai (Personnaliser → Skills) ; les rallumer coûte un clic. Geste à toi |

Toujours ouvertes depuis le plan v2 : D4 (ton nom dans l'historique public), D5 (ordre des domaines),
D6 (ta boutique), D7 (réseaux sociaux visés), D8 (canal des approbations), D9 (modèle local),
D12 (courtier), D13 (ADR-068).

## 11. Sur ton PC

Ces commandes ne changent rien (aucune option `--apply` ou `--appliquer`). Lance-les dans PowerShell et
colle-moi le résultat : elles donnent les vrais chiffres de ton cerveau sous Windows.

```powershell
python "$env:USERPROFILE\.claude\brain\brain.py" doctor
python "$env:USERPROFILE\.claude\brain\brain.py" bench
python "$env:USERPROFILE\.claude\brain\brain.py" tokens --hours 72
python "$env:USERPROFILE\.claude\brain\brain.py" context
(Get-Item "$env:USERPROFILE\.claude\brain\graph.json").Length
1..10 | % { (Measure-Command { python -I -S -c pass }).TotalMilliseconds }
git --version
```

Dans Claude Code : `/context` (ce que coûtent les skills et les outils) et `/doctor`.

**Phase 0 (étape 37, Bloc I)**, en lecture seule. Chacune des trois premières commandes écrit dans son propre
fichier, `Documents\phase0-*.txt`, donc elles peuvent tourner en même temps. Le banc d'essai prend plusieurs
minutes. Tant qu'il tourne, `phase0-mesure.txt` reste ouvert et aucune autre commande ne peut y écrire (constaté le
04/12).

Le cerveau :

```powershell
$env:PYTHONUTF8 = 1; [Console]::OutputEncoding = [Text.Encoding]::UTF8
$b = "$env:USERPROFILE\.claude\brain\brain.py"; $o = "$env:USERPROFILE\Documents\phase0-mesure.txt"
"Phase 0 du $(Get-Date -Format s)" | Out-File $o -Encoding utf8
foreach ($cmd in 'doctor', 'context', 'tokens --hours 720', 'skill ls tout', 'outils ls', 'eco', 'apprendre etat', 'bench') {
  "`n===== brain $cmd" | Out-File $o -Append -Encoding utf8
  python $b $cmd.Split(' ') 2>&1 | Out-File $o -Append -Encoding utf8
}
```

Les plugins actifs, les hooks, les deux scripts cités par ton plan et la branche `refonte-rust` :

```powershell
$o = "$env:USERPROFILE\Documents\phase0-reglages.txt"; $c = "$env:USERPROFILE\.claude"; $d = "$env:USERPROFILE\Documents\cerveau-dev"
"===== plugins et hooks" | Out-File $o -Encoding utf8
$s = Get-Content "$c\settings.json" -Raw -Encoding UTF8 | ConvertFrom-Json
if ($s.enabledPlugins) { $s.enabledPlugins.PSObject.Properties | ForEach-Object { "plugin $($_.Name) = $($_.Value)" } | Out-File $o -Append -Encoding utf8 }
if ($s.hooks) { $s.hooks.PSObject.Properties | ForEach-Object { "hook de settings.json : $($_.Name)" } | Out-File $o -Append -Encoding utf8 }
Get-ChildItem "$c\plugins\cache" -Recurse -Filter hooks.json -ErrorAction SilentlyContinue | ForEach-Object { $f = $_; try { $j = Get-Content $f.FullName -Raw -Encoding UTF8 | ConvertFrom-Json; "hooks de $($f.Directory.Parent.FullName.Substring($c.Length + 15)) : $(@($j.hooks.PSObject.Properties.Name) -join ', ')" } catch { "illisible : $($f.FullName)" } } | Out-File $o -Append -Encoding utf8
"`n===== scripts et branche refonte-rust" | Out-File $o -Append -Encoding utf8
Get-ChildItem $c, $d -Recurse -Include audit-contexte.js, aide.py -ErrorAction SilentlyContinue | Select-Object -First 10 -ExpandProperty FullName | Out-File $o -Append -Encoding utf8
git -C $d remote get-url origin 2>&1 | Out-File $o -Append -Encoding utf8
git -C $d branch --list refonte-rust 2>&1 | Out-File $o -Append -Encoding utf8
```

ccusage sur 30 jours. Cette commande télécharge ccusage 20.1.2 par npm et l'exécute : passe-la si tu ne veux pas.

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8; $D = "$env:USERPROFILE\Documents"
npx.cmd -y ccusage@20.1.2 daily --since 20261104 --json | Out-File "$D\phase0-ccusage-jours.json" -Encoding utf8
npx.cmd -y ccusage@20.1.2 session --since 20261104 --json | Out-File "$D\phase0-ccusage-sessions.json" -Encoding utf8
```

Ces sorties sont trop grosses pour être collées : le 04/12, 258 Ko pour le cerveau et 504 Ko pour les tableaux de
ccusage. Une fois que la fenêtre du premier bloc a rendu la main, `Documents\resume-phase0.py` en tire
`Documents\resume-phase0.txt`, de quelques kilo-octets. Ce script a été donné dans la session du 04/12 :
- pour `skill ls`, une ligne par skill perso ou du plugin, une ligne par autre plugin, les doublons ;
- pour ccusage, les jours, puis les 15 plus grosses sessions.

C'est ce résumé qui se colle, avec `/context`. L'étape 50 (`brain revue`) le remplacera.

```powershell
python "$env:USERPROFILE\Documents\resume-phase0.py"; notepad "$env:USERPROFILE\Documents\resume-phase0.txt"
```

Puis, dans Claude Code : `/context`, et colle aussi sa sortie.

La branche `refonte-rust` (E34), poussée seulement si `cerveau-dev` pointe bien sur ce dépôt :

```powershell
$d = "$env:USERPROFILE\Documents\cerveau-dev"; if ((git -C $d remote get-url origin) -match 'destingood/cerveau-claude') { git -C $d push origin refonte-rust } else { "origin de cerveau-dev n'est pas destingood/cerveau-claude : rien poussé" }
```

**Étape 38, les coupes sur ton PC** (avec Superpowers, de l'étape 41). Elles complètent la liste claude.ai de
l'étape 38 et marchent déjà avec ton cerveau actuel : rien n'y dépend de la 8.54.0. Ce sont les candidats de ton plan
en 7 phases : AWS, perplexity, OmniRoute, gassist, nvidia-app et Superpowers (E36). Le bloc commence par une sauvegarde datée dans
`~\.claude\backups\<date>`. Il cherche ensuite trois sortes de candidats :
- les plugins actifs ;
- tes skills perso ;
- les serveurs MCP vus par le cerveau.

Il pose la question pour chacun et ne fait rien sans un « oui » tapé.
- Superpowers : `writing-plans` et `systematic-debugging` peuvent être d'abord copiées en skills perso, avec la
  licence MIT du plugin (E36). `systematic-debugging` existe peut-être déjà dans tes skills claude.ai : réponds
  « non » dans ce cas.
- Pas lancé sous Windows avant de te le donner. Chaque commande du cerveau qu'il appelle a été essayée le 04/12 sur
  un faux PC : `eco --desactiver`, `--annuler`, `--refuser` et `--rendre`.

```powershell
$env:PYTHONUTF8 = 1; [Console]::OutputEncoding = [Text.Encoding]::UTF8
$b = "$env:USERPROFILE\.claude\brain\brain.py"; $c = "$env:USERPROFILE\.claude"; $d = "$c\backups\$(Get-Date -Format yyyy-MM-dd)"; $m = 'aws|perplexity|omniroute|gassist|nvidia|superpowers'
New-Item -ItemType Directory -Force "$d\skills" | Out-Null; Copy-Item "$c\settings.json" "$d\settings.json"; "Sauvegarde : $d"
# 1. Plugins (Superpowers : deux skills gardées d'abord, si tu le veux)
$s = Get-Content "$c\settings.json" -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($p in @($s.enabledPlugins.PSObject.Properties | Where-Object { $_.Value -eq $true -and $_.Name -match $m })) {
  if ($p.Name -match 'superpowers') {
    foreach ($k in 'writing-plans', 'systematic-debugging') {
      $src = Get-ChildItem "$c\plugins\cache" -Recurse -Directory -Filter $k -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'superpowers' } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
      if ($src -and -not (Test-Path "$c\skills\$k") -and ((Read-Host "Garder $k en skill perso avant de couper Superpowers ? (oui/non)") -eq 'oui')) {
        Copy-Item $src.FullName "$c\skills\$k" -Recurse; Copy-Item "$($src.Parent.Parent.FullName)\LICENSE*" "$c\skills\$k" -ErrorAction SilentlyContinue; "copiée : $c\skills\$k"
      }
    }
  }
  if ((Read-Host "Désactiver le plugin $($p.Name) ? (oui/non)") -eq 'oui') { python $b eco --desactiver $p.Name }
}
# 2. Tes skills perso : rangées dans la sauvegarde, pas effacées
foreach ($k in @(Get-ChildItem "$c\skills" -Directory | Where-Object { $_.Name -match $m })) {
  if ((Read-Host "Ranger ta skill perso $($k.Name) dans la sauvegarde ? (oui/non)") -eq 'oui') { Move-Item $k.FullName "$d\skills\"; "rangée : $d\skills\$($k.Name)" }
}
# 3. Serveurs MCP vus par le cerveau : leurs outils sortent du contexte (règle de refus)
$o = "$c\brain\state\outils.json"
if (Test-Path $o) { foreach ($n in @((Get-Content $o -Raw -Encoding UTF8 | ConvertFrom-Json).servers.PSObject.Properties.Name | Where-Object { $_ -match $m })) {
  if ((Read-Host "Retirer du contexte les outils du serveur MCP $n ? (oui/non)") -eq 'oui') { python $b eco --refuser "mcp__$n" }
} }
```

Retour arrière, élément par élément (`<date>` : celle de la sauvegarde, au format 2026-12-04) :
- un plugin : `claude plugin enable nom@marketplace` ; tous les plugins coupés par le cerveau à la fois :
  `python "$env:USERPROFILE\.claude\brain\brain.py" eco --annuler`, qui annule aussi le reste du mode éco ;
- tout `settings.json` d'un coup : `Copy-Item "$env:USERPROFILE\.claude\backups\<date>\settings.json" "$env:USERPROFILE\.claude\settings.json" -Force` ;
- une skill perso : `Move-Item "$env:USERPROFILE\.claude\backups\<date>\skills\<nom>" "$env:USERPROFILE\.claude\skills\"` ;
- un serveur MCP : `python "$env:USERPROFILE\.claude\brain\brain.py" eco --rendre mcp__<serveur>`.

Tout prend effet au prochain démarrage de Claude Code. Ensuite : `/context`, pour comparer avec la mesure de la
phase 0.

Les 15 vieilles branches (ton accord du 21/11 ; la session cloud n'a pas le droit de les supprimer), une seule commande,
dans ton clone du dépôt :

```powershell
git push origin --delete cerveau-plateforme claude/clever-heisenberg-lgjfhn claude/compassionate-gauss-txr1ff claude/eloquent-lovelace-ds7vsi claude/gallant-einstein-itr2km claude/reverse-api-engineer claude/skill-rea claude/sleepy-brahmagupta-nqxaed claude/tender-hawking-0qf1id claude/upbeat-cerf-h65b5u claude/vibrant-bardeen-x40dsb claude/vibrant-pascal-chu3e3 claude/wizardly-goldberg-v4yxlu phase-7-mise-en-route plateforme-phase-6-p6
```

## 12. Confiance et points à vérifier

- **Reproduit dans l'audit** (confiance élevée) : chaque ligne marquée « reproduit » en annexe.
- **Lu seulement** (confiance moyenne) : le comportement sous Windows (veille PC, verrous de fichiers,
  `brain.exe`), Git Credential Manager, les chemins Windows des skills.
- **Relecture de gouvernance du pont MCP** : faite par des essais (13 fichiers de tests, rejoués trois
  fois avec les mêmes résultats), sans les plugins de finance en vrai processus (ils auraient lu ta
  vraie base) ni sous Windows.
- `[VERIFICATION REQUIRED]` : le coût réel des skills et des outils MCP dans ta session (`/context`) ;
  le compte réel des tokens (le cerveau estime 2,2 caractères par token) ; les vitesses sous Windows.
- **Bloc E** : le tableau E.1 vient d'une lecture du code le 24/11, fichier par fichier, pas d'essais.
  État de départ mesuré le 24/11 sous Linux (Python 3.13) : les 35 scripts de test passent sans échec en 3 min 50, le lint de la CI ne signale rien. Les quatre dépôts de guides et
  de skills cités dans ta synthèse n'ont pas été lus. Les piliers au démarrage (étape 12, point 3) sont une
  hypothèse, livrée seulement si le banc d'essai la confirme.
- **Bloc G** : sept faits lus le 03/12 sur service-public.gouv.fr (préavis F1168, dépôt de garantie F31269,
  assurance du locataire F31300, certificat d'immatriculation F12118, « Je change de coordonnées » A18901, prime de
  déménagement F2008, adresse d'une entreprise individuelle F36250), d'après les extraits rendus par la recherche,
  pas les pages entières. Le reste des démarches (société, école, animaux, aides autres que la prime, stationnement,
  délais des fournisseurs) n'est pas vérifié : 45 des 54 lignes de la table sont des usages, à lire à l'étape qui
  s'en sert. L'étape 23 est essayée par ses tests et sur un cerveau d'essai, pas encore sur ton PC ni sur un vrai
  déménagement. Les tailles des étapes 24 à 27 sont des estimations. La liste des skills fait 4 760 caractères
  (`test_skills_regroupees`, relancé le 03/12) : il en reste 240 sous le plafond.

## Annexe — Constats techniques

Référence pour les sessions qui feront le travail. R = rappel, A = cœur et hooks, B = commandes,
T = outils, S = partage, M = mesures, K = skills, G = pont MCP, P = plateforme. « rep. » = reproduit,
« lu » = lu.

**Rappel** — R-1 `search.py:573-583` filtre trop strict (rep., ✅) · R-2 `hooks.py:847-851` plafond de 12
(rep., ✅) · R-3 `cli.py:835`, `store.py:343` fusion entre projets (rep., ✅) · R-4 `index.py:131-138,
180-199` règles cachées (rep., ✅) · R-5 `hooks.py:600-690`, `privacy.py:28-29` capture « retiens » (rep.,
✅) · R-6 `hooks.py:1158-1164` rappel Stop après 15 appels (rep., ✅ étape 2) · R-7 `store.py:333-348`,
`reconcile.py:107-123` doublons reformulés (rep. ; ✅ pour « retiens… », pas encore pour `brain add`) · R-8
`cli.py:295-298` pas de regroupement (rep.) · R-9 `hooks.py:759`, `search.py:451-470` dates (rep., ✅) ·
R-10 `lexicon.py:13-56` synonymes (rep., ✅) · R-11 `common.py:418-421` racines (rep., ✅) · R-12
`bench.py:47-118` banc trop facile (rep., ✅) · R-13 `reconcile.py:119-121`, `dream.py:72-78` chiffres
différents = remplacement (rep., ✅) · R-14 observations jamais rappelées (rep., ✅) · R-15 `hooks.py:377`,
`index.py:302` (rep. en partie, ✅).

**Cœur et hooks** — A-1 `common.py:267-271` verrou repris (rep., ✅) · A-2 `hooks/hooks.json` `python`
(rep.) · A-3 `history.py:44`, `backup.py:123-143` réparation ancienne (rep.) · A-4 `store.py:198-199`
mauvaise forme (rep., ✅) · A-5 `hooks.py:1160-1188` blocage Stop (lu) · A-6 mémoire coupée sans le
dire (rep., ✅) · A-7 `cli.py:2407-2416` traces (rep., ✅) · A-8 `backup.py:25-37` sauvegarde Windows
seulement (rep.) · A-9 consolidation O(n²) (rep., ✅) · A-10 `hooks.py:1302-1304` (rep., ✅) · A-11
`common.py:262-276` lecture seule sous Windows (lu) · A-12/A-13 `mcp_server.py:163-191, 306` erreurs
et taille (rep.) · A-14 `compact.py:287-331`, `fiches.py:208` écritures sans verrou (lu) · A-15
`hooks.py:219-221` repère quotidien posé avant la tâche (lu).

**Commandes** — B-1 `pc.py:148` (rep., ✅) · B-2 `cli.py:1923-1927` config sans contrôle (rep.) ·
B-3 `done` sur un non-à-faire (rep., ✅) · B-4 `--body-file` absent (rep., ✅ par le message général) ·
B-5 `eco.py:738-842, 900-935` plugins coupés (lu) · B-6 `tokens.py:262-263, 329-338` plus de 100 %
(rep.) · B-7 `eco.py:259-321`, `install.py:453-455` settings.json (lu) · B-8 `delegation.py:68, 130`
tâches d'écriture envoyées à Haiku (rep.) · B-9 `selfupdate.py:30-52` (lu) · B-10 `install.py:430-435`
BOM (lu) · B-11 `eco.py:264, 322` (lu) · B-12 settings.json en JSONC (lu) · B-13 codes de sortie
(rep.) · B-14 `tokens.py:37` (rep.).

**Outils** — T-1 `promptlib.py:229-232` (rep., ✅) · T-2 `promptlib.py:117-129` (rep., ✅) · T-3
`importer.py:100` taille (rep.) · T-4 `pc.py:587-627` fermeture « mcp » (lu) · T-5 `pc.py:964-977`
(lu) · T-6 = B-1 · T-7 `mapper.py:1174-1190` paquet local (rep.) · T-8 `mapper.py:40-44` dossiers
ignorés (lu) · T-9 exports CommonJS (rep.) · T-10 `hooks.py:296-304`, `mapper.py:1794-1819` (lu) ·
T-11 `cli.py` ~1259 (rep., ✅ par le message général) · T-12 `mapper.py:941` (rep.) · T-13
`boutique.py:530-567` réseau malgré BRAIN_OFFLINE (rep.).

**Partage** — S-1 `wiki.py:385, 412-419` (rep.) · S-2 `commun.py:84`, `privacy.py:32-33` (rep.) ·
S-3 `commun.py:545-579` (rep.) · S-4 `wiki.py:367-389, 405-430` (rep.) · S-5 `vault.py:276, 301-307`
(rep.) · S-6 messages git (rep.) · S-7 `wiki.py:314-318` invites d'identifiants (lu) · S-8
`commun.py:417-437` (rep.) · S-9 `wikistore.py:114-117` noms réservés Windows (rep.) · S-10
`commun.py:622` (rep.) · S-11 `viz3d.py:8-20` (rep.) · S-12 un utilisateur sur deux PC (lu).

**Mesures** — M-1 `graph.py:297-306, 474-492` (✅) · M-3 exports à l'ajout (✅) · M-5 `store.py:571-577` (✅) ·
M-6 `search.py:227-247` (✅) · M-7 `index.py:295` (✅) · M-8 `hooks.py:1230-1241` (✅) · M-9 = A-5 · M-10
`hooks.py:443` · M-11 = A-13 · M-12 `search.py:239-275` (✅) · M-13 `hooks.py:14-19` (✅) · M-14 `brain context`
et `brain optimize` sous-estiment (rep.). Étape 4 : les ✅ du 21/11.

**Skills** — K-1 descriptions hors budget · K-2 `skills.py:214-215` déclencheurs dans les descriptions
· K-3 `skillListingMaxDescChars` · K-4 `skillOverrides` sans effet sur les skills d'un plugin · K-5
`skills.py:634` · K-6 `skills.py:544-546, 602` mots courts · K-7 à K-9 regroupements · K-10 skill
`brain` · K-11 `scrapegraph/SKILL.md:24, 39-47` · K-12 logo-design · K-13 `image-to-code/SKILL.md:63` ·
K-14 `brain/SKILL.md:22-27` · K-15 ancienne skill claude.ai.

**Pont MCP** — G-1 `core/verification/numbers.py:50-64, 91-109, 221-229`, `trace.py:139-141`,
`server.py:207` chiffres inventés acceptés (rep., ✅ 26/11) · G-2 `core/mcp/adapter.py:354, 438, 455`,
`server.py:198` arguments en clair au journal (rep.) · G-3 `server.py:175-200` refus non journalisés
(rep.) · G-4 `adapter.py:213-216` démarrage sans limite de temps (rep.) · G-5 `adapter.py:378` kill
switch et appel en cours (rep.) · G-6 `adapter.py:394-460` journal écrit après l'appel (rep.) · G-7
`server.py:181-192` aucun plafond, `BudgetGate` jamais appelé (rep.) · G-8 `server.py:204` texte web
rendu tel quel (rep.) · G-9 `verifier` facultatif, non journalisé (rep. ; journalisé le 26/11,
encore facultatif) · G-10 faux refus (rep., ✅ 26/11) · G-11 deux plugins, même nom d'outil
(rep.) · G-12 `core/policy/engine.py:126-132` kill switch ouvert si son dossier est un fichier (rep.) · G-13 `server.py:215-248` `proposer_action` sans suite (rep.) ·
G-14 1,2 à 1,6 s par appel (rep.) · G-15 `adapter.py:436-438, 462` chemins dans les erreurs (rep.).

**Plateforme** — P-1 B228 (A et B ✅ 27/11, reste C) · P-2 aucune mesure réelle (B60) · P-3 B353 · P-4 README et `cerveau ask` ·
P-5 `core/memory/` vide, B270 · P-6 42 fonctions bloquées · P-7 documents en retard · P-8 41 ADR
« proposé » · P-9 code LangGraph · P-10 B282 · P-11 pas de contrôle des types · P-12 5 blocs
dupliqués · P-13 fonctions complexes (`interfaces/api/app.py:96`) · P-14
`test_code_agent_server.py:929` sous l'administrateur · P-15 test de 72 s, avertissements Pandas
(B151).
