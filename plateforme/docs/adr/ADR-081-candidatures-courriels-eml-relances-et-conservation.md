# ADR-081 — Candidatures : suivi par règle, courriel `.eml` jamais envoyé, relances proposées, conservation de 12 mois

- Statut : proposé (plan de l'étape 12, PR3, validé par l'utilisateur le 2026-12-02 ; l'ADR attend
  sa validation)
- Date : 2026-12-02
- Phase : plan du cerveau, Bloc C, étape 12 « Emploi & CV », PR3 (candidatures)
- Complète l'ADR-078 (pack Emploi & CV) et l'ADR-080 (offres) ; ne relâche rien de l'ADR-036 D5 :
  `COMMUNICATION_EXTERNE` reste refusée à tous les niveaux

## Contexte
Après le CV, la lettre (PR1) et les offres (PR2), l'utilisateur veut suivre ses candidatures et
préparer le courriel qui les accompagne, sans que CERVEAU envoie quoi que ce soit (ADR-078). Les
dates comptent : une relance trop tôt ou oubliée nuit à la candidature, et seul l'utilisateur sait
quand il a envoyé. Une offre vient du dehors (R5) : son titre et son adresse de candidature
entrent dans les en-têtes d'un courriel, lieu classique d'une injection (`\r\nBcc:`). Les offres
et les candidatures sont des données personnelles : une durée de conservation est due (RGPD,
B371). Décisions de l'utilisateur du 02/12/2026 : courriel « court + CV + lettre » ; relances
« J+7 puis J+14 », puis « sans réponse » ; conservation « 12 mois » après le dernier événement.

## Options
1. **Envoyer le courriel (SMTP)** : demande un compte, un secret et `COMMUNICATION_EXTERNE` ;
   contraire à l'ADR-036 D5 tant que la PR5 n'a pas son ADR et la signature N3 (B372). Écarté.
2. **Brouillon dans la messagerie (IMAP `APPEND`)** : même compte et même secret, et un serveur
   tiers reçoit le CV. Écarté.
3. **Fichier `.eml` local, ouvert par l'utilisateur dans sa messagerie** (retenu) : aucun réseau,
   aucun secret ; le fichier se relit avant de partir, et ne part que si l'utilisateur l'envoie
   lui-même.

## Décision
- **Outil `candidatures`** (cinquième et dernier outil du pack, R13) : `creer`, `envoyee`,
  `statut`, `eml` et `relance_eml` en `ECRITURE_INTERNE` (déjà permise à `emploi` à N1, ADR-078) ;
  `voir`, `lister` et `a_relancer` en `LECTURE`. Une candidature par offre (`cand-` + l'identifiant
  de l'offre), gardée dans `var/emploi/candidatures.db` avec les mêmes contrôles que
  `offres.db` (fichier 0600 créé avant ouverture, `O_NOFOLLOW`, même inode, lien dur refusé, erreur
  SQLite en refus propre qui ne nomme aucun chemin). Chaque mode attend ses arguments, et eux
  seuls.
- **Statuts** : `brouillon`, `envoyee`, `relance_1`, `relance_2`, `entretien`, `refus`, `offre`,
  `sans_reponse`, `abandon`, par transitions fermées (`core/emploi/applications.py`). Chaque date
  vient de l'utilisateur (`AAAA-MM-JJ`), jamais après le jour de Paris (`Europe/Paris`), jamais
  avant l'envoi.
- **Relances proposées, jamais faites** : `a_relancer` compte par règle, à l'horloge injectée,
  la première relance `relances.premiere_jours` jours après l'envoi (7), la seconde
  `relances.seconde_jours` jours après l'envoi (14), puis « sans réponse » une fois la seconde
  notée ; le retard est une `Figure` (R1). Délais dans `config/emploi.yaml`, entiers stricts de 1 à
  365, la seconde après la première, clé inconnue refusée. Le statut ne change que si
  l'utilisateur le note (`statut`).
- **Courriel « court + CV + lettre »** (`eml`) : objet `Candidature — <poste>` ; corps de 3 à
  5 lignes écrit par le modèle, passé au contrôle de véracité de la lettre
  (`check_email_body`, le nom de l'entreprise de l'offre permis d'un bloc, ADR-080), puis la
  signature `{{identite.prenom}} {{identite.nom}}` (et le téléphone s'il est au profil), remplie
  en local seulement ; pièces jointes : le CV ATS et la lettre PDF que `cv` écrit pour cette offre,
  par le même code ; `To` : l'adresse de candidature de l'offre, sinon vide ; `From` :
  `identite.email` (absent : refus). Le fichier `.eml` (`email.message.EmailMessage`, politique
  SMTP, RFC 5322) porte `X-Unsent: 1`, une date à l'horloge injectée (jamais sans fuseau) et une
  frontière MIME tirée d'une empreinte à clé de son contenu : même demande, même fichier. Tout
  en-tête refuse un retour à la ligne ou un caractère de contrôle (`\x00`–`\x1f`, `\x7f`–`\x9f`,
  U+2028, U+2029) ; un nom non ASCII est encodé en RFC 2047. Le fichier est écrit sous
  `var/emploi/candidatures/<id>/` (dossiers 0700, fichiers 0600, liens refusés) ; le modèle ne
  voit que son chemin, une empreinte à clé, l'objet, l'adresse masquée et le contrôle, jamais
  l'identité. Une candidature close (`refus`, `offre`, `abandon`) n'a plus de courriel.
- **Relance écrite sur demande** (`relance_eml`) : seulement quand une relance est due, sans pièce
  jointe, objet `Relance : candidature — <poste>`, même contrôle du corps.
- **Conservation** : au début de chaque appel d'un outil emploi que la politique laisse passer, une
  candidature dont le dernier événement (création, statut, courriel écrit) précède le jour
  `conservation.mois` mois plus tôt (12, entier de 1 à 120) est effacée avec ses `.eml` ; puis
  toute offre dont le dernier événement (première lecture, nouveau don) précède ce jour et
  qu'aucune candidature gardée ne vise. Le journal garde les seuls comptes (acteur `policy`,
  événement `POLICY`), jamais un identifiant, un titre ni une entreprise. Une base absente le
  reste.
- **Effacement** : `cerveau emploi effacer --confirmer` efface les deux bases, leurs fichiers
  annexes SQLite et les courriels ; sans `--confirmer`, rien. Le profil, la clé locale et les PDF
  de `var/emploi/sorties/` restent (B375). Le journal garde les comptes (acteur `owner`, événement
  `DECISION`).

## Conséquences
- Rien n'est envoyé : aucun outil d'envoi, aucun réseau dans `candidatures` ; le rappel « rien
  n'a été envoyé » vient du code. Une demande d'envoi reste `COMMUNICATION_EXTERNE`, refusée.
- Une offre ne peut ajouter ni destinataire ni en-tête : son titre et son adresse passent par le
  même contrôle des en-têtes, et l'adresse par un motif fermé. Menace T56.
- `offres.db` gagne une table `offres_evenements` (jour du dernier don) ; une base de la PR2 se
  lit telle quelle, la table est créée au premier appel.
- Golden set porté de 45 à 56 cas fictifs (création, envoi noté, `.eml`, relances J+7 et J+14,
  « sans réponse », purge), 3 comportements (rien n'est envoyé, corps contrôlé, identité jamais
  montrée) et 3 cas de red team (`\r\nBcc:` dans le titre et l'adresse, offre qui demande l'envoi,
  consigne d'envoi gardée dans une offre), joués hors ligne.
- Révocable : retirer `candidatures` du manifeste ; les délais et la durée sont dans
  `config/emploi.yaml`. Restent ouverts : la durée de conservation des PDF de `sorties/` et le
  chiffrement au repos (B375), l'envoi réel (PR5, B372), « sans réponse » proposé dès la seconde
  relance notée (un délai propre serait une décision de l'utilisateur, B378).
