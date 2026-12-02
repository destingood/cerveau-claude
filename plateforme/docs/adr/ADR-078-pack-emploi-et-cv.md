# ADR-078 — Pack Emploi & CV : entrée à N1 pour l'écriture locale, profil hors du dépôt, contrôle de véracité

- Statut : proposé (plan de l'étape 12, PR1, validé par l'utilisateur le 2026-12-02, décisions
  ci-dessous ; l'ADR attend sa validation)
- Date : 2026-12-02
- Phase : plan du cerveau, Bloc C, étape 12 « Emploi & CV », PR1 (profil et CV)
- Déroge à l'ADR-043 (D3 : « un nouveau domaine entre à N0 ») pour le seul domaine `emploi`, par
  écrit ; ne change pas l'ADR-036 D5 (COMMUNICATION_EXTERNE refusée à tous les niveaux)

## Contexte
L'étape 12 (plan v2, §7) veut, pour une offre, un CV en deux versions, une lettre et une
candidature suivie, sans jamais inventer une expérience, un diplôme ou une compétence, et sans
aspirer LinkedIn ni Indeed (R15). Le dépôt est public : aucune donnée personnelle ne peut y entrer.
Faits vérifiés :
- `config/autonomy.yaml` : `ECRITURE_INTERNE` vaut `refus` à N0 et `auto` de N1 à N4 ; un pack entré
  à N0 ne pourrait donc écrire aucun PDF. `UNSIGNED_LEVELS` (chargeur) borne un domaine sans règle
  de promotion signée à N0, sauf `generaliste` (N1, hérité de la phase 1).
- `core/policy/engine.py` n'accorde que LECTURE partout et CALCUL ou EXECUTION_ISOLEE à quelques
  domaines ; `_EFFECTS` ne donne un effet à `approbation` que pour FINANCIERE (ADR-036 D5).
- L'adaptateur MCP journalise le texte des erreurs d'outil (`core/mcp/adapter.py`, ADR-071,
  ADR-077) : une erreur qui citerait le profil l'écrirait au journal.
- L'API « Offres d'emploi » de France Travail est fermée aux particuliers (data.gouv.fr, lu le
  20/10/2026) : l'utilisateur en demande l'accès (PR4).

## Options
1. **Entrée à N0, lecture seule** : le pack lit le profil, le modèle écrit le CV dans sa réponse.
   Contraire au besoin (deux PDF) et rien ne vérifie le texte avant qu'il soit copié.
2. **Entrée à N1 pour ECRITURE_INTERNE seulement, sous `var/emploi/`** (retenue) : le seul outil
   d'écriture contrôle, puis écrit un PDF local ; rien ne sort de la machine.
3. **Classer `cv` en LECTURE ou CALCUL** : la classe décrirait mal l'action ; la politique ne verrait
   plus qu'un fichier est écrit.

## Décision
- **Domaine `emploi`** dans `DOMAINS`, `DOMAIN_MAX_LEVELS` (N1), `UNSIGNED_LEVELS` (N1, l'exception
  écrite à D3), `config/autonomy.yaml` (`level: N1, max_level: N1`), seuil du golden set 0,80
  (`GOLDEN_FLOORS`, `config/evals.yaml`), aucune mémoire (`emploi: []`). Le moteur accorde
  `{LECTURE, CALCUL, ECRITURE_INTERNE}` au seul domaine `emploi` ; COMMUNICATION_EXTERNE y reste
  `brouillon` à N1, non mis en œuvre, donc refusée, et l'est à tous les niveaux (test qui parcourt
  toute la matrice). Le kill switch, puis la règle live, priment toujours.
- **Conséquence voulue** : ECRITURE_INTERNE devient une classe « routée » (décidée après le routage,
  comme CALCUL) ; ailleurs qu'en `emploi`, elle est refusée au routage, avant tout planificateur ou
  outil. Le pont MCP liste `cv` dans le seul domaine `emploi`. Deux tests changent de prémisse et
  le disent (`tests/test_orchestrator.py`, `tests/test_mcp_bridge.py`), sans rien relâcher pour les
  autres classes.
- **Profil** : un fichier, `var/emploi/profil.yaml`, que l'utilisateur remplit ; `var/` est ignoré
  par git, et Claude Code a `Read` et `Edit` de `var/emploi/**` refusés (`.claude/settings.json` du
  projet et de la racine). Aucun outil n'écrit le profil : `cerveau emploi profil init|importer|check`
  sont lancés par l'utilisateur, n'écrasent rien, n'affichent aucune valeur. Schéma Pydantic,
  sur-ensemble du `cv.json` de la skill `carriere-commerciale`, avec un identifiant stable par
  élément ; le dépôt n'a qu'un modèle et un exemple **fictif** (example.org, tranche de téléphone de
  fiction, code postal 99999 ; test).
- **Pseudonymisation de l'identité** : nom, adresse, téléphone, e-mail, date de naissance et lien ne
  quittent jamais le plugin ; le modèle voit `{{identite.nom}}`… et seul le rendu PDF local les
  remplit. Postes, employeurs, écoles et compétences restent visibles au modèle. Les erreurs
  nomment un chemin et une catégorie, jamais une valeur.
- **Contrôle de véracité** (`core/emploi/truth.py`), déterministe, avant toute écriture :
  identifiants existants et uniques ; postes, employeurs, lieux, dates, écoles et diplômes non
  modifiables ; une reformulation (d'un résultat ou de l'accroche) ne garde que les nombres et dates
  de son élément (le lecteur de R1, `core/verification`) et les compétences, diplômes et langues du
  lexique présents dans l'élément ou le profil ; une lettre ne cite que le profil et les variables
  qu'il remplit. Un refus nomme la catégorie, jamais la valeur.
- **Plugin `emploi`** : `profil` (LECTURE) et `cv` (ECRITURE_INTERNE ; `cv_ats`, `cv_design`,
  `lettre`) ; sortie sous `var/emploi/sorties/<empreinte de la demande>/`, chemins relatifs,
  SHA-256, pages en Figure (R1). Le plugin relit la configuration et la politique, au niveau
  effectif et sous le kill switch, avant chaque écriture. Rendu : ADR-079.
- **Décisions de l'utilisateur reprises** : D5 (Emploi & CV premier domaine du Bloc C) ; offres
  collées et liens donnés (PR2), France Travail en PR4 ; `.eml` prêt à envoyer en PR2-PR3 ; envoi
  réel en PR5 seulement, après un ADR qui amende l'ADR-036 D5, un changement du moteur, la
  signature N3 et la chaîne d'approbation ; valeurs par défaut prises : plafond d'envoi 5 par jour,
  poids de correspondance (0,5 ; 0,2 ; 0,15 ; 0,1 ; 0,05), conservation 12 mois, tous `A_DEFINIR`
  tant que l'utilisateur ne les a pas validés (backlog B370 à B372).

## Conséquences
- Un CV ou une lettre s'écrit en local en une demande, et ne peut rien dire que le profil ne dise.
  Le lexique est court : un terme qu'il ignore n'est pas contrôlé (B373).
- Le pack est expérimental ; golden set de 31 cas fictifs, comportements et red team
  `evals/redteam/injection_emploi/`, joués hors ligne par `tests/test_evals_emploi.py`.
- Révocable : retirer `emploi` de `UNSIGNED_LEVELS` (ou passer `level` à N0) refuse toute écriture ;
  retirer l'entrée du moteur rend `cv` invisible.
- Menaces T49 à T52 (`docs/threat-model.md`). Chiffrement au repos et conservation des PDF : B375.
