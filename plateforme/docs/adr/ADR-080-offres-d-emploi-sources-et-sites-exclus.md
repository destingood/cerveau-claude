# ADR-080 — Offres d'emploi : texte collé ou lien donné, sites exclus par leurs CGU, score de correspondance par formule

- Statut : proposé (plan de l'étape 12, PR2, validé par l'utilisateur le 2026-12-02 ; l'ADR attend
  sa validation)
- Date : 2026-12-02
- Phase : plan du cerveau, Bloc C, étape 12 « Emploi & CV », PR2 (offres et correspondance)
- Complète l'ADR-078 (pack Emploi & CV) ; ajoute une liste d'exclusion à côté des listes fermées
  de l'ADR-058, sans rien relâcher

## Contexte
Le pack doit lire une offre que l'utilisateur donne et dire, sans modèle, ce que le profil couvre
(R1). Une offre vient du dehors : c'est une donnée, jamais une consigne (R5). Certains sites
d'emploi interdisent par leurs conditions toute lecture automatisée (R15). Aujourd'hui `core/net`
n'a que des listes fermées (ADR-058) et le garde anti-SSRF (`guard.py`, ports 80 et 443,
ADR-006) ; `robots.txt` est lu selon la RFC 9309 (`robots.py`). Décisions de l'utilisateur du
02/12/2026 : poids « compétences d'abord » ; LinkedIn et Indeed toujours refusés ; les autres sites
refusés si leurs conditions l'interdisent ; texte collé jusqu'à 30 000 caractères ; rien n'est
envoyé, sinon la requête GET qui lit une adresse donnée par l'utilisateur (précisé après la revue
de la PR2, voir plus bas).

Conditions lues le 02/12/2026, page elle-même relue (Firecrawl, `maxAge: 0`) :

| Site | Page lue | Clause citée | Décision |
|---|---|---|---|
| Welcome to the Jungle | https://www.welcometothejungle.com/fr/pages/terms (« Version en date du 27 avril 2026 ») | « Développer, soutenir ou utiliser tout logiciel, dispositif, script, robot ou tout autre moyen ou procédé (y compris, sans s'y limiter, les robots d'indexation, les extensions et modules de navigateur, ou toute autre technologie) pour procéder à une extraction automatisée de données (« scraping ») ou copier ou télécharger de toute autre manière notre Site, nos Contenus ou nos Services » | refusé (`welcometothejungle`, `wttj.co` raccourcisseur supposé, à vérifier) |
| HelloWork | https://www.hellowork.com/fr-fr/cgu.html, redirigée vers https://www.hellowork-group.com/fr/legal/cgu-hellowork/ (date non affichée) | « l'utilisation de systèmes automatisés ou de logiciels pour extraire des données du Site, en particulier le Contenu et la CVthèque (« capture de données d'écran » / « screen scraping / web scraping» notamment), à quelques fins que ce soit, commerciales ou non, est strictement interdite » ; « Les systèmes automatisés ou un logiciel accédant au Site sont expressément considérés comme des utilisateurs non légitimes » | refusé (`hellowork` ; `jobijoba.com`, que l'article 1 des mêmes CGU couvre) |
| Glassdoor | https://www.glassdoor.com/about/terms/ (« Revised: July 1st, 2026 » ; éditeur : Indeed, Inc.) | « Introduce software or automated agents to the services, or access the services so as to produce multiple accounts, generate automated messages, or to scrape, strip, or mine data from the services without our express written permission » | refusé (`glassdoor`) |
| Monster (monster.fr → monster.com/fr/) | https://www.monster.com/inside/terms-of-use (« Last Updated: July 27, 2026 ») ; https://www.monster.fr/ redirige vers https://www.monster.com/fr/ | « (d) use any data mining, robots, spiders or other similar data gathering or extraction methods » | refusé (`monster`) |
| Apec | CGU des candidats de www.apec.fr **non lues** : pages devinées en 404, liens du pied de page non rendus. Lu : https://www.apec.fr/files/live/sites/www/files/conditions-generales-de-diffusion-des-offres-d-emploi-et-de-stage.pdf (conditions des recruteurs) | « toute représentation totale ou partielle d'une offre sans l'autorisation expresse de l'Apec est interdite et constituerait une contrefaçon » ; « Toute consultation des données accessibles aux Clients, notamment via des programmes automatisés, de type « robot » […] est proscrite » | refusé par défaut, **A_VERIFIER** (`apec.fr`) |
| LinkedIn, Indeed | non relues : décision de l'utilisateur | — | toujours refusés, en code (`linkedin`, `lnkd.in`, `indeed`) |

France Travail : data.gouv.fr (https://www.data.gouv.fr/dataservices/api-offres-demploi, extrait lu
le 02/12/2026) dit que « L'API Offre d'emploi de France Travail n'est actuellement plus exposée sur
www.francetravail.io le temps d'une analyse des modalités de distribution et de réutilisation du
service » ; l'ADR-078 notait la fermeture aux particuliers au 20/10/2026. La PR4 attend la demande
d'accès de l'utilisateur ; conditions A_VERIFIER.

## Options
1. **Lire toute adresse donnée, sans liste** : simple, mais lit des sites qui l'interdisent (R15).
2. **Liste fermée de sites d'emploi permis** (ADR-058) : sûre, mais il faudrait vérifier les CGU de
   chaque site d'entreprise où une offre est publiée ; trop fermé pour des liens que l'utilisateur
   donne.
3. **Liste d'exclusion, vérifiée avant toute requête et à chaque saut** (retenue) : un site
   absent garde tous les autres garde-fous (anti-SSRF, ports 80 et 443, `robots.txt`) ; un site
   exclu ne reçoit ni requête DNS ni requête HTTP ; l'utilisateur colle alors le texte.

## Décision
- **`core/net/denylist.py`** : une entrée est un nom DNS (lui et ses sous-domaines) ou un mot seul
  (tout hôte qui porte ce libellé : `indeed` refuse `indeed.fr`, `fr.indeed.com`,
  `indeed.co.uk`, jamais `notindeed.com`). Refus par défaut : une adresse IP, un hôte qui n'est
  pas un nom DNS, une URL illisible. Un libellé IDNA (`xn--…`) est relu en latin par la table de
  sosies du contrôle d'injection (« lіnkedin » cyrillique refusé). Configuration :
  `config/data_sources.yaml#web_denylists`, validée par `core/config/` (domaine connu, liste non
  vide, entrées valides). L'adaptateur MCP refuse un appel `web_read` ou `offres` dont l'`url` est
  exclue, avant l'appel (statut `site_exclu`, jamais envoyé ni compté) ; un domaine à liste
  d'exclusion n'ouvre aucun plugin qui publie `web_read` ou `web_search`. Le lecteur
  (`WebReader.denylist`) revérifie chaque saut, redirections et `robots.txt` compris, avant la
  résolution DNS.
- **Outil `offres`** (seul outil du pack ouvert sur le monde ; `ECRITURE_INTERNE` pour `coller`
  et `lien`, `LECTURE` pour `voir` et `lister` depuis la revue de la PR2) : `coller`, `lien`,
  `voir`, `lister`. Offres gardées dans `var/emploi/offres.db` (SQLite, fichier créé 0600
  avant ouverture, dossiers 0700, aucun lien symbolique) avec `lu_le`, la source, l'adresse donnée
  et le SHA-256 des lignes ; la même offre donnée deux fois est une seule ligne. Comme le cache de
  Légifrance (ADR-059), un outil de lecture garde ce qu'il lit. Lecture par règle : titre,
  entreprise, lieu, contrat, sections (« Profil recherché », « Compétences », « Missions »,
  « Atouts »…), chaque ligne « requise » ou « souhaitée », e-mail de candidature gardé en local et
  montré masqué (`j***@e***.fr`). Chaque ligne qui s'adresse à un modèle
  (`core.guardrails.injection`) est écartée et comptée : elle n'atteint ni le modèle ni le score.
  La sortie se dit `donnees_externes` ; le pont la marque aussi (`openWorldHint`). LinkedIn et
  Indeed sont refusés en code même si la configuration les retire.
- **Outil `cv_offre`** (CALCUL, idempotent, déterministe, R1) : exigences lues avec le lexique
  (compétences et synonymes, CECRL et « courant », Bac+N, permis, « N ans d'expérience »,
  mobilité) ; couvertes avec l'identifiant de l'élément du profil qui les prouve, manquantes avec
  leur raison, non évaluées (listées, jamais comptées). Score en `Figure` (unité `score`, dans
  [0, 1]) : note de chaque catégorie présente (requis 1, souhaité 1/2), moyenne pondérée par
  `config/emploi.yaml` (compétences 0,60 ; expérience 0,20 ; langues 0,10 ; diplôme 0,05 ; permis
  et mobilité 0,05 ; chaque poids dans [0, 1], somme 1, clé inconnue refusée), divisée par la
  somme des poids présents ; aucune exigence reconnue : pas de score. L'expérience ouverte compte
  jusqu'au mois de lecture de l'offre, les chevauchements une fois.
- **Lettre pour une offre** (B373) : `cv` accepte `offre_id` ; le nom d'entreprise de cette offre,
  et lui seul, s'ajoute aux noms propres permis de la lettre. Ce nom est borné (80 caractères,
  6 mots, lettres, chiffres, espaces, `& ' - .`) et ne compte ni comme source d'un chiffre, ni
  comme terme du lexique, ni comme poste.

## Revue de la PR2 (02/12/2026)
Décisions de l'utilisateur du 02/12/2026 et corrections de la revue indépendante :
- **Lien donné par l'utilisateur seulement** (« Adresse donnée par toi ») : le mode `lien` était
  un canal d'exfiltration (une offre piégée fait écrire au modèle des faits du profil dans une
  adresse de son choix ; le journal n'en garde qu'une empreinte). Une adresse n'est lue que si
  elle figure dans le message de l'utilisateur, comparée dans une forme normale unique
  (`core/verification/links.py` : schéma et hôte en minuscules, port par défaut retiré, hôte
  déjà ASCII comme l'envoie httpx en IDNA 2008, puisque le codec `idna` de Python est IDNA 2003 :
  « straße » serait « strasse »). Seconde revue : la ponctuation qui clôt une phrase n'est ôtée
  qu'à l'enregistrement du message ; le contrôle (hook, pont, adaptateur) n'accepte que l'adresse
  déjà exactement dans sa forme normale, et le plugin lit cette forme, jamais l'argument brut :
  une traîne de ponctuation ou d'espaces ajoutée par le modèle partirait vers le serveur. Dossier
  d'usage : `record_prompt` journalise les adresses de chaque
  message en empreintes à clé d'un domaine nouveau, `user-link` (`core/audit/keyed.py`), jamais
  en clair (R6) ; `guard_bridge` journalise une poignée de main avant chaque appel `offres` en
  mode `lien`, que le pont prend une fois, en se liant à sa session comme `verifier`
  (`core/verification/user_links.py`) ; sans poignée, sans session ou sans empreinte qui
  corresponde, refus avant toute requête. Orchestrateur : l'adresse doit être dans le texte de la
  requête. Tout autre chemin : l'adaptateur refuse `lien` (statut `lien_non_donne`). `coller`
  est inchangé. Menace T55.
- **Écriture interne** : `offres` garde ce qu'on lui donne sous `var/emploi/` ; `coller` et
  `lien` sont `ECRITURE_INTERNE` (déjà permise à emploi à N1), contrôlés par le serveur avec la
  configuration, la politique et le kill switch relus, comme `cv` ; `voir` et `lister` restent
  `LECTURE`. Les indications MCP étant par outil, `offres` n'est plus `readOnlyHint`.
- **Nom d'entreprise d'un bloc** : il ne s'ajoute plus mot à mot aux noms propres permis ;
  chaque occurrence entière est mise de côté avant le contrôle, et un de ses mots employé seul
  reste un nom à prouver ; entre deux de ses mots, le texte ne peut porter que des espaces ou le
  séparateur du nom à cet endroit (seconde revue : « Harvard/MIT » n'est pas « Harvard MIT »). Il
  s'écrit en lettres, chiffres, espaces et `& ' - .` (« ’ » lu
  « ' », tiret bas refusé). Une ligne « Recruteur : » (souvent une personne) n'est plus
  l'entreprise ni montrée ; un numéro de téléphone est masqué comme l'e-mail (`06 ** ** ** **`)
  dans tout ce que lit le modèle.
- **Sites exclus** : LinkedIn et Indeed sont refusés en code dans tous les domaines (`web_read`,
  `offres`, chaque saut du lecteur, résultats de `web_search`), par leur nom ; la liste emploi
  ajoute les mandataires et miroirs qui liraient un site exclu (`translate.goog`, `archive.org`,
  `web.archive.org`, `archive.ph`) et le CDN de LinkedIn (`licdn.com`). Aucun cas d'éval d'un
  autre pack ne lisait LinkedIn ni Indeed.
- **Base des offres** : ouverte sans suivre de lien (`O_NOFOLLOW`), contrôlée par son
  descripteur (même périphérique et même inode que le chemin, nom unique : un lien dur est
  refusé), mise en 0600 par lui, contrôlée de nouveau une fois que SQLite l'a ouverte (il l'ouvre
  dans `connect`, un test le tient) ; une erreur SQLite (base abîmée, ou autre fichier) est un
  refus propre qui ne nomme aucun chemin. Course restante : un échange du fichier puis son retour
  entre l'ouverture par SQLite et ce contrôle, ou l'échange d'un dossier parent ; tous deux
  demandent le droit d'écrire dans les dossiers 0700 de l'utilisateur, donc son propre compte.

## Conséquences
- Le refus à tort de la PR1 (la lettre qui nomme l'entreprise visée, « Acme », B373) est levé
  quand la lettre passe l'`offre_id`. Toujours non contrôlé : le domaine d'une expérience
  (trois ans dans un autre métier comptent), le sens d'une ligne, une exigence hors du lexique.
- Golden set porté de 31 à 45 cas fictifs (offres, scores, liens refusés, redirection, lettre),
  3 comportements et 3 cas de red team de plus (consigne dans une offre, score inchangé,
  redirection vers Indeed), joués hors ligne.
- Révocable : retirer `web_denylists.emploi` laisse LinkedIn et Indeed refusés (code) ; retirer
  `offres` du manifeste coupe tout réseau du pack. Durée de conservation des offres A_DEFINIR (12
  mois après le dernier événement par défaut, appliquée en PR3, B371). Les CGU changent : relire
  la liste à chaque révision du pack (B376). Menaces T53, T54 et T55 (`docs/threat-model.md`).
