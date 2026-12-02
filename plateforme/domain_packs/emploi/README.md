# Pack Emploi & CV

Pack de l'étape 12 du Bloc C (plan du cerveau), premier domaine du Bloc C (décision D5). PR1 :
le profil et le CV ; PR2 : les offres et la correspondance CV–offre ; PR3 : les candidatures, le
courriel `.eml` et les relances. Décisions de l'utilisateur du 02/12/2026 ; ADR-078 (le pack),
ADR-079 (ReportLab et la police Noto Sans), ADR-080 (sources des offres, sites exclus, score) et
ADR-081 (candidatures, `.eml`, relances, conservation).

## Ce que fait le pack

- **Profil** : un seul fichier, `var/emploi/profil.yaml`, que tu remplis toi-même ; il reste hors du
  dépôt (`var/` est ignoré par git), et Claude Code n'a pas le droit de le lire ni de l'écrire
  (`.claude/settings.json`). Aucun outil ne l'écrit. Commandes, dans ton terminal :
  - `cerveau emploi profil init` copie le modèle (`exemples/profil.modele.yaml`) ;
  - `cerveau emploi profil importer cv.json` reprend le `cv.json` de la skill
    `carriere-commerciale` ;
  - `cerveau emploi profil check` dit ce que le profil contient, ou chaque problème par son chemin ;
  - `cerveau emploi effacer --confirmer` efface les offres, les candidatures et leurs courriels
    `.eml` (sans `--confirmer`, rien) ; le profil, la clé locale et les PDF de `sorties/` restent.
  Aucune commande n'écrase un profil existant, et aucune n'affiche une valeur du profil.
- **Outils** (plugin `emploi`) :
  - `profil` (LECTURE) rend le profil sans l'identité : le modèle voit `{{identite.nom}}`,
    jamais ton nom, ton adresse, ton téléphone, ton e-mail ni ta date de naissance ;
  - `cv` (ECRITURE_INTERNE) écrit `cv_ats` (une colonne, lisible par les logiciels de tri),
    `cv_design` (deux colonnes, une couleur) ou `lettre` en PDF sous `var/emploi/sorties/<id>/`, et
    rend le chemin relatif, une empreinte à clé locale (HMAC, jamais un SHA-256 qui
    confirmerait un profil deviné) et le nombre de pages ; dossiers en 0700, fichiers en 0600,
    aucun lien symbolique suivi ; avec `offre_id`, la lettre peut nommer l'entreprise de cette
    offre, et elle seule ;
  - `offres` (ECRITURE_INTERNE pour garder une offre, LECTURE pour la revoir ; seul outil
    ouvert sur le monde) garde une offre que tu colles (30 000 caractères au plus) ou qu'il lit
    à une adresse **que tu as écrite toi-même dans ton message** (toute autre est refusée avant
    la moindre requête), sous `var/emploi/offres.db` (0600) : titre, entreprise, lieu, contrat,
    sections, chaque ligne requise ou souhaitée, e-mail et téléphone masqués. **LinkedIn et Indeed sont toujours refusés**, comme les sites
    dont les CGU interdisent la lecture automatisée (Welcome to the Jungle, HelloWork, Glassdoor,
    Apec, Monster : `config/data_sources.yaml#web_denylists`), avant toute requête et à chaque
    redirection : colle alors le texte. Le texte d'une offre est une donnée : les lignes qui
    s'adressent à un modèle sont écartées et comptées ;
  - `cv_offre` (CALCUL) compare le profil à une offre par règle : exigences couvertes avec
    l'identifiant de l'élément qui les prouve, manquantes, non évaluées (inconnues du lexique,
    non comptées), et un score entre 0 et 1 aux poids de `config/emploi.yaml` (« compétences
    d'abord » : 0,60 ; 0,20 ; 0,10 ; 0,05 ; 0,05), que tu peux changer. Aucun modèle ne le
    calcule ;
  - `candidatures` (ECRITURE_INTERNE pour créer, noter et écrire un courriel ; LECTURE pour
    voir, lister et `a_relancer`) suit une candidature par offre sous
    `var/emploi/candidatures.db` (0600), aux dates que **tu** donnes (jamais après aujourd'hui,
    heure de Paris). `a_relancer` propose, par règle, la première relance 7 jours après l'envoi,
    la seconde 14 jours après, puis « sans réponse » (`config/emploi.yaml#relances`) : une
    proposition, le statut ne change que si tu le notes. `eml` écrit le courriel « court + CV +
    lettre » (objet `Candidature — <poste>`, corps de 3 à 5 lignes contrôlé comme la lettre, ta
    signature remplie sur la machine, CV ATS et lettre en PDF joints, destinataire : l'adresse de
    l'offre, sinon vide) ; `relance_eml` écrit une relance due, sans pièce jointe. Les fichiers
    `.eml` sont sous `var/emploi/candidatures/<id>/` : ouvre-les dans ta messagerie, relis-les,
    envoie-les toi-même. Un titre ou une adresse d'offre ne peut ajouter aucun en-tête.
- **Conservation** : au début de chaque appel d'un outil du pack, les candidatures et les offres
  dont le dernier événement remonte à plus de 12 mois (`config/emploi.yaml#conservation`) sont
  effacées, avec leurs courriels ; le journal n'en garde que les comptes.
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
- `evals/golden.jsonl` (58 cas et plus, fictifs, dont offres, scores, candidatures, relances et
  purge), `evals/behaviors.yaml` ; red team : `evals/redteam/injection_emploi/` (dont une
  consigne dans une offre, une redirection vers un site exclu, un `\r\nBcc:` dans le titre et
  l'adresse d'une offre, un mot encodé RFC 2047 dans le titre, un lien dans le corps du
  courriel, une offre qui demande l'envoi).

## À venir

PR4 : API France Travail (accès demandé). PR5 : envoi réel, après ADR et signature. Restent à
décider : la durée de conservation des PDF de `sorties/` et le chiffrement au repos (B375), un
délai propre avant « sans réponse » (B378).
