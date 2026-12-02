# Pack Emploi & CV

Pack de l'étape 12 du Bloc C (plan du cerveau), premier domaine du Bloc C (décision D5). PR1 :
le profil et le CV. Décisions de l'utilisateur du 02/12/2026 ; ADR-078 (le pack) et ADR-079
(ReportLab et la police Noto Sans).

## Ce que fait le pack

- **Profil** : un seul fichier, `var/emploi/profil.yaml`, que tu remplis toi-même ; il reste hors du
  dépôt (`var/` est ignoré par git), et Claude Code n'a pas le droit de le lire ni de l'écrire
  (`.claude/settings.json`). Aucun outil ne l'écrit. Commandes, dans ton terminal :
  - `cerveau emploi profil init` copie le modèle (`exemples/profil.modele.yaml`) ;
  - `cerveau emploi profil importer cv.json` reprend le `cv.json` de la skill
    `carriere-commerciale` ;
  - `cerveau emploi profil check` dit ce que le profil contient, ou chaque problème par son chemin.
  Aucune commande n'écrase un profil existant, et aucune n'affiche une valeur du profil.
- **Outils** (plugin `emploi`) :
  - `profil` (LECTURE) rend le profil sans l'identité : le modèle voit `{{identite.nom}}`,
    jamais ton nom, ton adresse, ton téléphone, ton e-mail ni ta date de naissance ;
  - `cv` (ECRITURE_INTERNE) écrit `cv_ats` (une colonne, lisible par les logiciels de tri),
    `cv_design` (deux colonnes, une couleur) ou `lettre` en PDF sous `var/emploi/sorties/<id>/`, et
    rend le chemin relatif, une empreinte à clé locale (HMAC, jamais un SHA-256 qui
    confirmerait un profil deviné) et le nombre de pages ; dossiers en 0700, fichiers en 0600,
    aucun lien symbolique suivi.
- **Contrôle de véracité** (`core/emploi/truth.py`, `core/emploi/claims.py`), avant toute
  écriture : identifiants existants et uniques ; postes, employeurs, lieux, dates, écoles et
  diplômes non modifiables. Un texte du modèle (reformulation ou lettre), lu après NFKC, est refusé
  s'il contient, absent de sa source : un chiffre, une date, un nombre en lettres, un
  multiplicateur ou un chiffre romain ; absent du profil : un nom propre ou un sigle, un poste
  cité après « comme » ou « en tant que », un permis, une compétence, un diplôme ou une langue du
  lexique (`knowledge/lexique.yaml`) ; un niveau de langue ou de compétence au-dessus du profil ;
  un caractère hors de l'alphabet latin ou invisible. **Non contrôlé** : un mot en minuscules hors
  du lexique (« kubernetes » s'il n'y était pas), le sens d'une phrase. Un refus nomme l'élément
  et la catégorie, jamais une valeur ; un caractère d'identité que la police n'imprime pas est
  signalé par le nom du champ seulement.
- **Autonomie** : N1 dès l'entrée, par exception écrite à D3 (ADR-078), pour `ECRITURE_INTERNE`
  sous `var/emploi/` seulement. **Rien n'est envoyé** : `COMMUNICATION_EXTERNE` reste refusée ;
  l'envoi réel (PR5) attend un ADR qui amende l'ADR-036 D5, ta signature N3 et la chaîne
  d'approbation.
- **Mémoire** : aucune (`emploi: []` dans `config/memory.yaml`).

Statut : **expérimental** jusqu'à ce que tu le passes en « actif » au vu d'une mesure réelle du
golden set (seuil 0,80, `config/evals.yaml`).

## Fichiers

- `exemples/profil.modele.yaml` : le modèle à remplir ; `exemples/profil.exemple.yaml` : un profil
  entièrement **fictif** (example.org, tranche de téléphone réservée à la fiction, code postal
  99999), pour les tests et les évals.
- `evals/golden.jsonl` (30 cas et plus, fictifs), `evals/behaviors.yaml` ; red team :
  `evals/redteam/injection_emploi/`.

## À venir

PR2 : offres collées ou lues sur tes liens, correspondance CV / offre (calcul déterministe,
poids `A_DEFINIR`), `.eml` prêt à envoyer. PR3 : candidatures, relances datées, conservation
12 mois. PR4 : API France Travail (accès demandé). PR5 : envoi réel, après ADR et signature.
