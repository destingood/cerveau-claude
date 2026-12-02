# ADR-070 — Les règles de `verifier` : aucun chiffre inventé ne passe (R1)

- Statut : proposé
- Date : 2026-11-26
- Phase : plan du cerveau, Bloc B, pont MCP, point 1 (étape B1.1, validée par l'utilisateur le 26/11)

## Contexte
L'outil `verifier` du pont MCP (ADR-069) relit chaque chiffre et chaque date d'un brouillon contre
les sorties d'outils de la session (`core/verification/`). L'audit du 20/11 (plan, annexe G-1,
G-9, G-10) l'a pris en défaut : 16 brouillons inventés sur 21 passaient, 7 brouillons justes sur
18 étaient refusés, et rien n'allait au journal. Ses 39 brouillons n'ont pas été gardés ; un
corpus refait (`tests/test_verifier_corpus.py`, 21 + 18 brouillons avec leurs sorties d'outils)
donne, avant ce changement, 5 refus sur 21 et 9 acceptations sur 18.

Causes : « 10'000'000 € » lu comme trois nombres (10, 000, 000), chacun trouvé ailleurs ; un zéro
dont la tolérance d'arrondi couvre toute source sous la moitié de son échelle (« 0 Md€ ») ; un
chiffre d'une page ou d'un résultat de recherche accepté comme une VaR ; un pourcentage accepté
contre une fraction écrite sans % (« 0,031 % » contre 0.031) ; « Étape 2 », la date du jour et
les chiffres de l'utilisateur sans preuve.

## Options
1. **Durcir la lecture et l'appariement des nombres, pour tous** (pont, orchestrateur, comité,
   évals), et ajouter au pont seul ce qui demande sa session. Retenue.
2. Tout faire dans le pont seulement : le même trou resterait dans l'orchestrateur et le comité.
3. Exiger une figure d'outil pour tout chiffre : la recherche web et juridique ne pourrait plus
   citer une page. Écartée.

Aucune dépendance nouvelle (bibliothèque standard), coût nul.

## Décision
Pour tous les appelants (`numbers.py`) :
- un nombre groupé est un seul nombre : espaces de toute largeur (dont l'espace de chiffre),
  apostrophes `'` et `’` ; les caractères invisibles et le gras Markdown entre deux chiffres sont
  retirés ; un exposant collé fait partie du nombre (« 10⁶ » se lit 106, jamais 10) ;
- un arrondi garde l'ordre de grandeur : un zéro, avec ou sans échelle, demande une source nulle ;
  « 1 » n'arrondit pas 0,87 ; « 10 % » arrondit 9,62 % (une demi-unité vaut au plus 5 % du
  brouillon) ;
- contre un texte, un pourcentage s'apparie à un pourcentage, ou par sa fraction à une fraction
  écrite avec des décimales : « 0,031 % » ne s'apparie plus à 0.031, ni « 100 % » à « 1 » ;
- un petit entier qui nomme une partie n'est pas un nombre : après étape, phase, section,
  chapitre, partie, annexe, tableau, figure, scénario, option, question, step, chapter, appendix,
  sans unité, échelle ni décimale. « article 1240 » reste vérifié.

Pour le pont (`trace(..., metrics=True, user=...)`, `Bridge.verify`) :
- un nombre présenté comme une mesure calculée (VaR, CVaR, volatilité, Sharpe, Sortino, Calmar,
  Treynor, drawdown ou perte maximale, bêta, tracking error, ratio d'information, TWR, MWR,
  rendement annualisé ou pondéré, TRI ; `metrics.py`) ne vient que d'une figure d'outil dont
  l'identifiant nomme cette mesure, la dernière nommée (`var/…/cvar_eur` est une CVaR) ;
- la date du jour est une preuve (horloge injectable, `Bridge.clock`) ;
- `citations_utilisateur` (10 phrases de 1 000 caractères au plus) : un nombre ou une date que
  rien d'autre ne porte y est accepté s'il y est écrit de la même façon (mêmes chiffres, échelle,
  pourcentage et devise, sans arrondi) et de même signe ; jamais pour une mesure, jamais contre
  une source contraire ; il est rendu à part (`utilisateur`, origine « utilisateur ») ;
- chaque appel de `verifier` écrit au journal une entrée `DECISION` : les comptes de nombres,
  dates, tracés, chiffres de l'utilisateur, sans source et de signe contraire, sans un nombre ni
  un mot du brouillon (R6, R11).

## Conséquences
- Corpus après ce changement : 21 refus sur 21, 18 acceptations sur 18 ; ces planchers ne
  peuvent que monter (R9).
- **Limite honnête des citations** (levée le 01/12/2026 : citations retirées, voir l'amendement
  B360 en fin de page) : Claude les écrit lui-même ; le pont ne voit pas le message de
  l'utilisateur. Un chiffre inventé recopié dans `citations_utilisateur` passe, mais il reste
  visible dans la liste `utilisateur` et compté au journal ; il ne peut ni porter une mesure ni
  contredire une source. La vraie preuve viendra quand le pont recevra le message de
  l'utilisateur lui-même (B360).
- Une mesure se repère par un mot de mesure dans la même phrase, avant le nombre, ou juste après
  (« 18 % de volatilité »). Un mot plus loin, ou dans l'en-tête d'un tableau sur une autre ligne,
  n'est pas vu. Un autre nombre placé après le mot dans la même phrase est tenu à la même mesure :
  faux refus possible, corrigé en coupant la phrase. Une volatilité publiée par une page est
  refusée ; « rendement » et « performance » seuls ne sont pas des mesures (un taux d'OAT, un
  indice).
- `verifier` reste facultatif (G-9) : il devient obligatoire quand le pont recevra la réponse
  finale avant envoi, hors de ce changement (B360). *Fait le 01/12/2026 par les hooks
  (ADR-076) : voir l'amendement B360.*
- L'orchestrateur, le comité et les évals gardent `metrics=False` : la règle des mesures leur
  sera appliquée après une mesure de leurs golden sets (R9, B361).
- Réversible : chaque règle a son test (`tests/test_verification_numbers.py`,
  `tests/test_verification_trace.py`, `tests/test_verifier_corpus.py`).

## Amendement du 01/12/2026 : sens, nombres en lettres, fuseaux et durées (B92, B34, B93)
Validé par l'utilisateur le 01/12/2026. Ces règles valent pour **tous les appelants** du
vérificateur partagé : le pont (`verifier`), l'orchestrateur (`core/orchestrator/verify.py`), le
comité (`core/committee/rules.py`), les évals (`core/evals/checks.py`) et la recherche
approfondie (`core/research/engine.py`). Un commit par point, chacun avec ses tests.

**B92, sens d'un nombre (`numbers.py`, `trace.py`).** Un mot de baisse devant un chiffre d'outil
positif était toujours accepté (« le TWR a baissé de 8,80 % » face à +8,80 %, « tu as perdu
101 420,35 € » face à un gain). Il est désormais *de sens contraire*, sauf :
- si la figure nomme une perte ou un coût, qu'un outil donne souvent en valeur absolue
  (`Support.magnitude`) : famille VaR, CVaR ou drawdown de `metrics.py`, ou identifiant qui dit
  frais, fees, coût, cost, commission, charge, perte, loss, dépense, impôt ou tax (« une perte
  de 15,10 % » face à un drawdown de +15,10 %) ;
- si le nombre est un niveau, juste après « à », « to » ou « at » (« FICT-A a reculé à
  182,40 € ») : le mot dit où le cours est allé, pas le signe du nombre.

La règle est strictement plus sévère qu'avant : rien de ce qui était refusé n'est accepté. Une
source texte garde sa règle (un mot de baisse ne s'apparie jamais à un mot de hausse).

**B34, nombres en lettres (`words.py`, nouveau, bibliothèque standard seule).** Français de zéro
à 999 999 999 999 (traits d'union ou espaces, « et », soixante-dix, quatre-vingt(s), septante,
huitante, octante, nonante, « virgule ») et anglais jusqu'à « billion » (« and », « point »).
`extract_numbers` lit une suite de mots-nombres, après les chiffres et sans chevauchement,
seulement si elle porte un pourcentage (« pour cent », « % », « percent »), une devise (aussi
après « d' » ou « de » : « trois millions d'euros »), une échelle d'un million ou plus, ou des
décimales. Les mots nus restent non lus, comme le veut B33 (« trois options », « l'un des »,
« mille mercis », « en deux mille vingt-six ») ; un « un », « une » ou « one » seul aussi, sauf
devant « pour cent » : c'est un article autant qu'un nombre (« pour un euro investi »). Le signe
et la mesure se lisent comme pour les chiffres ; les sources sont lues de la même façon. Le module
reste sans dépendance (un test le vérifie) : les hooks du plugin, en `python -I -S`, pourront
l'importer. Limite : « moins douze pour cent » n'est pas lu comme un signe écrit.

**B93, dates (`dates.py`, `trace.py`).**
- Fuseaux : une heure de source écrite avec son décalage (`Z`, `±hh:mm`) porte aussi l'heure et
  la date de Paris (`Europe/Paris`, constante, `zoneinfo`) ; sans base des fuseaux
  (`ZoneInfoNotFoundError`), rien n'est converti. Une heure du brouillon marquée UTC, GMT ou Z ne
  s'apparie qu'à une heure UTC de source telle qu'écrite : « 19 h UTC » est refusé face à
  « 18:00Z », « 19 h » accepté en hiver. Un horodatage ISO du brouillon reste lu tel qu'écrit.
- Jours en lettres : « le premier mars 2026 », « le vingt et un mars », de premier à trente et
  un devant un mois, l'année en chiffres ou en lettres (`words.py`) ; ces passages sont masqués
  pour la lecture des nombres.
- Durées (type `duree`, en minutes) : « N h » ou « N h MM » après pendant, durant, en, sur,
  dans, il y a, toutes les. Après « de » ou « pour », ou devant « de » et un nom (« réunion de
  2 h », « 2 h de route »), c'est une durée aussi, mais la même heure d'une source la porte
  encore (« le train de 8 h »), pour ne refuser aucune heure acceptée jusqu'ici. « HH:MM »,
  « à 2 h » et « depuis 9 h » restent des heures. Une durée de source : « 2 h », « 2 heures »,
  « 120 minutes » ; ces deux dernières restent aussi des nombres. Limite : jusqu'à 23 h 59
  (« pendant 48 h » reste le nombre 48).

**Mesures, avant et après** (corpus du pont `tests/test_verifier_corpus.py`, brouillons inventés
refusés / brouillons justes acceptés ; planchers relevés aux nouveaux totaux, R9) :

| Étape | Corpus avant le changement | Corpus après |
|---|---|---|
| Référence (3fad6d0) | 21/21, 18/18 | — |
| B92 (+ 2 inventés) | 21/23, 18/18 | 23/23, 18/18 |
| B34 (+ 1 inventé, + 1 juste) | 23/24, 19/19 | 24/24, 19/19 |
| B93 (+ 2 inventés, + 2 justes) | 24/26, 20/21 | 26/26, 21/21 |

Golden sets des quatre appelants, par leurs suites pytest (`make test`, mêmes 219 échecs et
5 erreurs avant et après, tous dus au git 2.43 du conteneur et au pack Code) : orchestrateur
327/327, comité 48/48, évals 333/333, recherche 83/83, à chaque étape. Deux tests de
l'orchestrateur citent un « soixante-dix millions » inventé : depuis B34 il compte comme second
chiffre sans source (attendu 2 au lieu de 1, un durcissement). Lecture des 7 970 textes des
fichiers de cas (golden sets, comportements, red team, candidats) : B92 n'en change aucune
lecture ; B34 en change 6, des pages des candidats du pack généraliste (« deux millions
d'espèces », « cinq milliards d'années »), lues désormais comme nombres et portées par ces
mêmes pages ; B93 en change 22, toutes côté source (heure de Paris et heure UTC ajoutées). Les
suites d'évals hors ligne (`make eval`) n'ont pas pu tourner dans la session de mise en œuvre
(hook) : à lancer avant la fusion.

## Amendement du 01/12/2026 : les chiffres de l'utilisateur et la vérification obligatoire (B360)
Plan validé par l'utilisateur le 01/12/2026 ; détail et limites dans l'ADR-076.
- **`citations_utilisateur` est retiré** de `verifier`, et `trace(..., user=...)` remplacé par
  `trace(..., said=...)`. Un chiffre de l'utilisateur ne se prouve plus par ce que Claude recopie :
  le hook `UserPromptSubmit` (`record_prompt`) journalise chaque message par les empreintes à clé
  `user-figure` de ses nombres et de ses dates (`core/verification/user_said.py`), et le pont lit
  celles de la session de l'appel, apprise par la poignée de main du hook `guard_bridge`. La règle
  d'appariement devient celle d'une même valeur : mêmes valeur, arrondi, pourcentage et devise,
  quelle que soit l'écriture (« 25000 euros », « vingt-cinq mille euros » pour « 25 000 € » ;
  jamais « 25 k€ »), et un signe qui concorde. Un chiffre de l'utilisateur ne porte toujours jamais
  une mesure, ne contredit jamais une source et reste listé à part (`utilisateur`).
- **G-9 est levé** : `verifier` est obligatoire. Dans une session qui a utilisé le pont, le hook
  `Stop` (`guard_answer`) refuse la fin d'un tour dont la réponse cite un nombre ou une date sans
  vérification réussie de ce texte exact (même session, même message). Ce qui reste : le texte
  s'est déjà affiché ; le plafond de huit continuations de Claude Code peut finir le tour, ce qui
  est journalisé et dit à l'utilisateur.
- L'entrée de chaque vérification porte désormais `session_id`, `prompt_id`, `tool_use_id`, la
  poignée de main et l'empreinte à clé du brouillon, en plus des comptes (`citations_utilisateur`
  n'y figure plus) ; la date du jour est prise à Paris.
- Corpus du pont : les cas de citation deviennent des messages journalisés ; trois brouillons
  s'ajoutent (un nombre recopié en citation mais absent du message, un nombre du message d'une
  autre session, un montant de l'utilisateur écrit en lettres) : 26/28 et 21/22 avant, 28/28 et
  22/22 après ; planchers relevés (R9).

**Complément du même jour, après la revue de B360** (décisions de l'utilisateur, ADR-076) :
- pour tous les appelants (`numbers.py`, `trace.py`) : tout espace horizontal (U+2000 à U+2006,
  U+3000) groupe les chiffres ; un groupe coupé par un retour à la ligne ou une tabulation
  (« 12\n500 ») n'est ni un nombre ni deux, `trace` le refuse. Suites de l'orchestrateur (327), du
  comité (48), des évals (302), de la recherche (33) et corpus du pont : aucun cas perdu ;
- pour le pont : il vérifie le texte normalisé, celui que le hook Stop compare, et un chiffre que le
  lecteur ne lit pas (`Loyer:850€`, `2500/mois`, `1/3`, `EUR25000`, `③`, `Ⅻ`, un `€` seul) est
  « illisible » et fait échouer la vérification (liste `illisibles`, compte au journal) ;
- la vérification ne s'impose que dans le dossier d'usage `plateforme/usage/`, sur tout le texte du
  tour.
