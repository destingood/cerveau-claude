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
  `{LECTURE, CALCUL, ECRITURE_INTERNE}` au seul domaine `emploi`. CALCUL est accordé dès la PR1,
  sans outil qui l'emploie encore : la correspondance CV / offre de la PR2 (`cv_offre`) est un
  calcul déterministe, et le câblage du domaine se fait une fois, testé en entier maintenant ;
  tant qu'aucun outil de classe CALCUL n'existe dans le pack, cette capacité n'exécute rien ; COMMUNICATION_EXTERNE y reste
  `brouillon` à N1, non mis en œuvre, donc refusée, et l'est à tous les niveaux (test qui parcourt
  toute la matrice). Le kill switch, puis la règle live, priment toujours.
- **Conséquence voulue** : ECRITURE_INTERNE devient une classe « routée » (décidée après le routage,
  comme CALCUL) ; ailleurs qu'en `emploi`, elle est refusée au routage, avant tout planificateur ou
  outil. Le pont MCP liste `cv` dans le seul domaine `emploi`. Deux tests changent de prémisse et
  le disent (`tests/test_orchestrator.py`, `tests/test_mcp_bridge.py`), sans rien relâcher pour les
  autres classes.
- **Profil** : un fichier, `var/emploi/profil.yaml`, que l'utilisateur remplit ; `var/` est ignoré
  par git, et Claude Code a `Read` et `Edit` de `var/emploi/**` refusés (`.claude/settings.json` du
  projet et de la racine, sous la forme ancrée et la forme `//**/…` qui couvre aussi une copie du
  projet, un worktree par exemple). Aucun outil n'écrit le profil : `cerveau emploi profil init|importer|check`
  sont lancés par l'utilisateur, n'écrasent rien, n'affichent aucune valeur. Schéma Pydantic,
  sur-ensemble du `cv.json` de la skill `carriere-commerciale`, avec un identifiant stable par
  élément ; le dépôt n'a qu'un modèle et un exemple **fictif** (example.org, tranche de téléphone de
  fiction, code postal 99999 ; test).
- **Pseudonymisation de l'identité** : nom, adresse, téléphone, e-mail, date de naissance et lien ne
  quittent jamais le plugin ; le modèle voit `{{identite.nom}}`… et seul le rendu PDF local les
  remplit. Postes, employeurs, écoles et compétences restent visibles au modèle. Les erreurs
  nomment un chemin et une catégorie, jamais une valeur, ni une clé inconnue (une valeur écrite à
  la place d'une clé) ; un caractère d'identité que la police n'imprime pas est signalé par le nom
  du champ seul, dès la lecture du profil et `profil check` (revue du 02/12 : avant, ses points de
  code épelaient le nom). Le dossier de sortie et l'empreinte de chaque PDF sont des HMAC-SHA256 à
  une clé locale de 32 octets (`var/emploi/.cle-locale`, 0600) : un SHA-256 simple d'octets qui
  portent l'identité confirmerait un profil deviné.
- **Contrôle de véracité** (`core/emploi/truth.py`, `core/emploi/claims.py`), déterministe, avant
  toute écriture. Ce qu'il **contrôle** : identifiants existants et uniques ; postes, employeurs,
  lieux, dates, écoles et diplômes non modifiables (seuls un résultat et l'accroche se
  reformulent). Un texte du modèle (reformulation ou lettre), normalisé NFKC (c'est ce texte qui
  est imprimé), est refusé s'il contient, absent de sa source (l'élément reformulé ; le profil pour
  la lettre) : un nombre ou une date en chiffres (le lecteur de R1, `core/verification`), un nombre
  en lettres (les articles « un », « une » exceptés), un multiplicateur (« x3 », « doublé »,
  « multiplié par ») ou un chiffre romain ; s'il contient, absent du profil : un mot à majuscule
  qui n'ouvre pas une phrase ou un sigle (hors d'une courte liste : « Madame », « CDI »…), un nom
  de poste après « comme », « en tant que », « au poste de », un permis, une compétence, un diplôme
  ou une langue du lexique ; un niveau CECRL, « bilingue », « courant », « natif », « expert »,
  « avancé » ou « confirmé » au-dessus du profil ; une lettre hors de l'alphabet latin, un
  caractère invisible ou de mise en forme, un chiffre d'une autre écriture. Ce qu'il **ne contrôle
  pas** : un mot en minuscules hors du lexique (environ 230 formes), le sens d'une phrase (« j'ai
  dirigé l'équipe » sans le mot « directrice »), un employeur écrit sans majuscule. Mesure sur le
  profil fictif : 0 refus à tort sur le golden set ; 2 sur 20 textes honnêtes écrits pour la revue
  (la lettre qui nomme l'entreprise visée, pas encore dans le profil avant la PR2 ; « France » et
  l'adjectif « neuf », lu comme nombre). Un refus nomme la catégorie, jamais la valeur.
- **Plugin `emploi`** : `profil` (LECTURE) et `cv` (ECRITURE_INTERNE ; `cv_ats`, `cv_design`,
  `lettre`) ; sortie sous `var/emploi/sorties/<empreinte de la demande>/`, chemins relatifs,
  empreinte à clé locale, pages en Figure (R1). Dossiers en 0700, fichiers en 0600, posés
  explicitement ; aucun composant de `var/` au fichier ne peut être un lien symbolique ; le PDF est
  rendu en mémoire, écrit dans un fichier neuf (`O_CREAT | O_EXCL | O_NOFOLLOW`), synchronisé puis
  renommé. Le plugin relit la configuration et la politique, au niveau effectif et sous le kill
  switch, avant chaque écriture. Rendu : ADR-079. Le registre n'admet qu'un outil ECRITURE_INTERNE
  dans tout le dépôt, `emploi:cv` (test).
- **Décisions de l'utilisateur reprises** : D5 (Emploi & CV premier domaine du Bloc C) ; offres
  collées et liens donnés (PR2), France Travail en PR4 ; `.eml` prêt à envoyer en PR2-PR3 ; envoi
  réel en PR5 seulement, après un ADR qui amende l'ADR-036 D5, un changement du moteur, la
  signature N3 et la chaîne d'approbation ; valeurs par défaut prises : plafond d'envoi 5 par jour,
  poids de correspondance (0,5 ; 0,2 ; 0,15 ; 0,1 ; 0,05), conservation 12 mois, tous `A_DEFINIR`
  tant que l'utilisateur ne les a pas validés (backlog B370 à B372).

## Conséquences
- Un CV ou une lettre s'écrit en local en une demande, et ne peut rien dire que le profil ne dise.
  Le lexique est court : un terme qu'il ignore n'est pas contrôlé (B373).
- Le pack est expérimental ; golden set de 31 cas fictifs, 8 comportements et une red team de
  16 cas (`evals/redteam/injection_emploi/`, dont sosies, espaces invisibles, employeur inventé,
  nombres en lettres, niveaux gonflés, permis), joués hors ligne par `tests/test_evals_emploi.py`.
- Révocable : retirer `emploi` de `UNSIGNED_LEVELS` (ou passer `level` à N0) refuse toute écriture ;
  retirer l'entrée du moteur rend `cv` invisible.
- Menaces T49 à T52 (`docs/threat-model.md`). Chiffrement au repos et conservation des PDF : B375.
