# ADR-075 — Porte live alimentée par `live.yaml`, devant les sept conditions de la garde

- Statut : proposé (plan validé par l'utilisateur le 28/11/2026 pour B353 ; les trois nouveaux champs de
  `live.yaml` et leurs valeurs restent ta décision ; amendé le 28/11/2026 après la revue
  `risk-gate-auditor`, constats M1 à M4 et m1 à m5 ; amendé de nouveau le 28/11/2026 pour le
  reste de B353, voir « Amendement » : frais, plafond horaire, refus des sept conditions
  journalisés, idempotence côté courtier, âge des derniers cours ; corrigé le même jour après
  une seconde revue `risk-gate-auditor`, constats M1 et m1 à m8, voir « Corrections »)
- Date : 2026-11-28
- Phase : 8+ (plan v2, étape 15 « finance en réel » ; B353, suite de B200)

## Contexte
La garde live (`core/execution/live.py`, ADR-039, ADR-067) vérifie sept conditions à chaque envoi.
La 7e lit la liste blanche, puis refuse tout ordre faute de Porte live : ni la taille de l'ordre, ni
la position, ni la perte du jour, ni le nombre d'ordres du jour, ni `allow` de `config/live.yaml` ne
s'appliquent à un ordre réel (B200, B353). R2 interdit toute action réelle sans Porte de risque ; R3
réserve `live.yaml` à l'utilisateur ; R7 veut que l'inconnu bloque ; R10 interdit toute donnée
postérieure à la décision ; R11 veut une trace de chaque décision.

Faits relevés le 28/11/2026 : `live.yaml` vaut `enabled: false`, `broker: A_DEFINIR`, limites à 0,
liste blanche vide. Ses limites sont des pourcentages sans capital de référence, et rien n'y dit
dans quel fuseau commence la journée de la perte et des ordres du jour. Aucun courtier n'est
branché : aucune source ne donne positions, cash ni P&L du jour. La Porte paper (ADR-031) est une
fonction pure qui accepte, réduit ou refuse.

## Options
1. **Ouvrir la 7e condition avec la Porte** (la condition appelle la Porte). Écartée : une seule
   serrure ; retirer ou remplacer la condition, injectable, retirerait aussi la Porte.
2. **Mode live de la Porte paper** (`PaperRiskLimits` élargie). Écartée : mêlerait des limites
   d'une autre nature et changerait le comportement paper, qu'aucune ligne ne doit toucher.
3. **Porte live distincte, devant les sept conditions, la 7e gardée fermée.** Retenue : deux
   serrures, chacune suffisante.
4. Pourcentages rapportés à l'avoir du compte donné par le courtier. Écartée : une source fausse ou
   manipulée gonflerait les plafonds ; le capital de référence reste ta décision écrite.

## Décision
Option 3.

- **`core/risk_gate/live.py`**, fonction pure `evaluate_live(intent, live, book, now, journaled)` :
  `ACCEPTE` ou `REFUSE`, jamais `REDUIT` (l'approbation est liée au contenu exact, D4). Mêmes
  briques que la Porte paper (`RiskGateResult`, contrôles tous évalués, `Decimal` exact), sans en
  changer une ligne.
- **Contrôles**, chacun en échec fermé : `enabled` vrai ; aucune donnée postérieure à la décision
  (intention, cours cité, livre, cours et taux du livre) ; même journée pour la décision, le livre
  et l'intention dans le fuseau de `live.yaml` ; livre et taux lus au plus `max_book_age_s` avant
  la décision ; liste blanche (symbole, ou ISIN confirmé par le livre) ; instrument connu du livre,
  même devise ; aucun dérivé ; `allow` : un drapeau à `true` refuse tout, la Porte ne modélisant ni
  levier, ni vente à découvert, ni dérivés ; taille de l'ordre et position (détention + achats
  ouverts + ordre) ≤ limite en % du capital ; perte du jour strictement sous la limite (l'atteindre
  arrête la journée) ; ordres du jour + 1 ≤ limite ; vente couverte par la position (sinon
  découvert) ; achat payé par le cash après les achats ouverts (sinon levier). Un ordre est
  valorisé au plus haut du prix limite et du dernier cours.
- **Valeurs revérifiées par la Porte**, quel que soit le schéma : absente, `A_DEFINIR` ou
  `A_VERIFIER`, mauvais type (booléen compris), non finie, ≤ 0, pourcentage > 100, liste blanche
  vide ou marquée, fuseau inconnu de la base IANA : refus, avec la raison. Le chargeur lit `live.yaml`
  sans coercition (m1) : `enabled: 1`, `"on"` ou `"true"`, `"2"` pour un nombre, `true` pour un
  compte ne se chargent pas, et une configuration non chargée refuse tout. La Porte paper garde son
  propre `Allow`.
- **Rien n'est pris tel quel (M2, M3)** : l'intention doit être un `OrderIntent` exact, revalidé
  depuis son contenu (une instance construite sans validation, ou une sous-classe, est refusée) ;
  son empreinte est calculée par la fonction `fingerprint` du module, jamais par une méthode de
  l'objet, et c'est la copie revalidée qui va aux conditions, à l'approbation et au courtier. Le
  livre et chacune de ses parties (ordres ouverts : un modèle `LiveOpenOrder` propre, taux,
  instruments) sont revalidés, même passés en instance.
- **Trois champs facultatifs de `live.yaml`**, écrits par toi seul : `capital_reference_eur`,
  `timezone` (nom IANA) et `max_book_age_s` (âge maximal du livre et de ses taux, en secondes).
  Absents ou marqués, la Porte refuse tout. `cerveau config check` les liste sous
  `live_trading.risk_gate`. Le fichier n'est pas modifié (R3).
- **Livre** (`LiveBook`) : positions, ordres ouverts, cash, P&L et ordres du jour, à un instant et
  pour une journée, taux datés, et `known_intents`, les empreintes des ordres du jour que le
  courtier montre déjà ; donnés par une source passée en argument, sans réseau, attendue au plus
  le délai d'appel au courtier (m3). Aucune source n'existe : `no_live_book` ne rend rien, et la
  Porte refuse.
- **Deux ordres sur un même livre (M4)** : `LiveAdapter` tient un verrou entre processus
  (`var/live/gate.lock`, l'aide de verrou du journal d'audit) de la Porte à la réponse du courtier ;
  la Porte relit au journal ses acceptations du jour (`AuditJournal.payloads`, lecture seule) et
  compte celles que le livre ne montre pas encore comme ordres ouverts et ordres du jour, chacune
  une fois, dans l'ordre de leurs empreintes. Un journal illisible refuse.
- **Branchement (m3, m4, m5)** : `LiveAdapter` construit lui-même sa `LiveRiskGate` depuis sa racine,
  son journal et sa source de livre ; aucun appelant ne lui passe de Porte. La Porte regarde d'abord
  le kill switch (refus sans rien lire, R4), puis lit `live.yaml` par le chargeur (jamais
  d'écriture), le livre et le journal, et ne prend l'heure de décision qu'une fois le livre reçu ;
  l'âge maximal borne l'écart. Seul un `ACCEPTE` de cette intention, à sa quantité, laisse lire les
  sept conditions ; sinon `LiveGateRefused`, un `LiveDisabled`, sans appel au courtier ni
  approbation consommée.
- **Journal (M1, m2)** : une entrée `POLICY` de l'acteur `risk_gate` par décision, acceptée ou
  refusée (`request_id` `live-<intent_id>`, version de la config) : contrôles, raisons, quantités,
  l'ordre lui-même (instrument, sens, quantité, prix limite, devise : de quoi le compter ensuite),
  empreinte de l'intention, SHA-256 du livre seul et, pour une erreur, le nom de son type seul
  (ADR-071, B197). Un contrôle qui lit le livre n'écrit aucun de ses chiffres : sa valeur est
  « masqué (livre) », sa limite celle de `live.yaml` ; ni cash, ni détention, ni P&L, ni exposition,
  ni courtier, ni compte. Si l'entrée ne peut être construite ou écrite, un refus nu (types
  d'erreur seuls) est tenté et l'ordre est refusé (R11).

## Conséquences
- Le live reste fermé trois fois : `enabled: false`, Porte sans livre ni capital ni fuseau ni âge
  maximal, 7e condition fermée. L'ouvrir demandera ta décision sur la 7e condition, un client de
  courtier et sa source de livre (phase dédiée, revues).
- Le journal ne permet plus de relire les chiffres du compte qui ont fondé une décision : seule
  l'empreinte du livre en témoigne, à comparer au relevé du courtier.
- Une acceptation suivie d'un refus des sept conditions compte quand même comme ordre du jour :
  plus prudent, au prix d'un ordre de moins possible ce jour-là.
- Tests : chaque refus, chaque limite atteinte puis franchie d'une unité, `A_DEFINIR`, fichier
  inchangé (octets et date de modification), 7e condition toujours fermée, Porte seule suffisante
  sans 7e condition, propriété Hypothesis contre un oracle en fractions (3 000 cas dérandomisés,
  acceptations du jour et livre trop ancien compris), journal des deux issues sans chiffre du livre,
  verrou tenu, deux achats sur un même cash, une mutation par constat qui fait échouer un test.
  `core/risk_gate` et `core.execution.live` restent couverts à 100 % (lignes et branches).
- Reste (B353) : traité par l'amendement ci-dessous ; restent tes décisions (les valeurs de
  `live.yaml`, puis l'ouverture de la 7e condition avec un client de courtier).

## Amendement du 28/11/2026 : le reste de B353

Cinq ajouts, chacun en échec fermé ; aucun ne relâche un contrôle existant. Sept nouveaux champs de
`live.yaml`, facultatifs et écrits par toi seul (R3) : absents ou marqués, tout ordre est refusé et
`cerveau config check` les liste sous `live_trading.risk_gate`.

1. **Frais et glissement (R10).** Bloc `trading_costs` de `live.yaml`, aux noms du bloc paper de
   `risk.yaml` (`commission_pct` en %, `min_commission_eur`, `slippage_bps`, `fx_conversion_bps`),
   plus `fixed_fee_eur`, un forfait par ordre en sus de la commission (certains courtiers cumulent
   les deux ; à 0 sinon). Les frais d'un ordre de montant M (en euros) sont bornés par
   `fixed_fee_eur + max(M × commission_pct / 100, min_commission_eur) + M × slippage_bps / 10 000`,
   plus `M × fx_conversion_bps / 10 000` hors euro. Le coût d'un ordre, montant plus frais, sert
   à la taille de l'ordre, à la position et au cash ; chaque achat ouvert ou accepté et pas encore
   au livre engage son coût, chaque vente ouverte ses frais (ce qu'elle rapporte ne compte pas
   avant d'arriver) ; une vente dont les frais dépassent ce qu'elle rapporte doit payer l'écart
   sur le cash (sinon, levier). Un frais peut valoir 0 (comme côté paper) ; absent, marqué, non
   fini, négatif, `commission_pct` > 100 ou un `*_bps` > 10 000 : refus. Chaque frais est lu,
   même pour un ordre en euros. Le bloc entier à `A_DEFINIR` se charge et refuse.
2. **Plafond d'ordres par heure.** `limits.max_orders_per_hour` (entier > 0). Ordres de l'heure
   glissante = `orders_last_hour` du livre (nouveau champ requis de `LiveBook`, l'heure avant son
   relevé) + acceptations de la Porte relues au journal depuis `now − 1 h` incluse, absentes du
   livre, une fois par empreinte, + cet ordre ; même relecture que pour les ordres du jour.
   L'heure ne dépend pas du fuseau. Une acceptation datée après la décision (horloge reculée)
   compte désormais, à l'heure comme au jour, au cash et à la position : le côté prudent.
3. **Refus des sept conditions journalisés (R11).** Après la Porte, tout refus de `LiveAdapter`
   laisse une entrée `POLICY` de l'acteur `policy` (`live-garde-<intent_id>`) : nom de chaque
   condition fausse et un code (`fausse`, `non_evaluee`, `illisible`, `demande_disparue`,
   `approbation_non_consommee`), empreinte de l'intention ; jamais le texte de la raison, ni
   compte, ni courtier, ni position (ADR-071). Des conditions qui lèvent une erreur sont toutes
   fausses (`illisible`). Un journal qui refuse l'entrée ne change rien : l'ordre est refusé.
   L'`ACCEPTE` de la Porte qui précède reste compté parmi les ordres du jour et de l'heure et
   engage le cash : le côté prudent, au prix d'un ordre de moins possible.
4. **Idempotence côté courtier.** Sous le verrou de la Porte, juste avant l'appel au courtier
   (après la consommation de l'approbation), `LiveAdapter` relit au journal les entrées
   `ORDER_STATE` de l'acteur `orchestrator` (`live-envoi-<intent_id>`) ; une entrée de la même
   empreinte ou du même `intent_id` refuse (`LiveNotSent`, journalisé, code `deja_envoyee`), un
   journal illisible aussi (`journal_illisible`). Sinon une entrée `envoi` est écrite avant
   l'appel (son échec refuse, sans appel), puis la réponse (`reponse` : acceptée, code de notre
   vocabulaire seul, doublon) ou le type de l'erreur (`erreur`). Une panne entre `envoi` et la
   réponse laisse `envoi` : la relance est refusée et le relevé du courtier dit ce qui est parti.
   L'interface du courtier n'a pas d'autre identifiant d'ordre client que l'`intent_id` (ADR-032),
   que l'empreinte couvre et sur lequel le courtier déduplique (`BrokerAck.duplicate`) : rien
   d'autre à lui passer. Le magasin d'approbations refuse déjà une seconde demande pour une même
   intention ; ce contrôle tient si ce magasin seul était restauré ou contourné, pas si le
   journal venait de la même sauvegarde : voir la correction m4, qui ajoute deux autres
   relevés.
5. **Âge des derniers cours.** Remplacé par la correction M1 : `max_cited_price_age_s` borne le
   cours que cite l'intention, `max_book_age_s` les derniers cours du livre.

Tests : chaque frais au centime près, chaque limite atteinte puis franchie d'une unité (centime,
ordre, microseconde), chaque valeur absente, marquée, de mauvais type, non finie ou hors bornes,
propriété Hypothesis étendue (frais, heure glissante, cours rassis et frais invalides parmi les
fautes, 3 000 cas), une panne entre `envoi` et la réponse puis la relance refusée sur le même
journal, une mutation par point qui fait échouer un test ; `core/risk_gate` et
`core.execution.live` couverts à 100 % (lignes et branches).

## Corrections du 28/11/2026 (seconde revue `risk-gate-auditor`)

Rien de bloquant ; chaque constat corrigé en échec fermé, avec un test qui échoue sans lui.

- **M1, deux bornes d'âge distinctes.** Un seul `max_price_age_s` bornait le cours cité et les
  derniers cours du livre ; une intention rédigée sur la clôture de la veille l'aurait porté à un
  jour ou plus, et un cours du livre vieux de 60 h aurait valorisé une position à la moitié de son
  prix : plafond de position contourné. Désormais les derniers cours du livre, qui valorisent
  détentions et ordres, sont lus avec le livre et bornés comme lui par `max_book_age_s` (un
  instrument sans cours récent, avant sa première cotation du jour par exemple, refuse) ; le
  cours cité, qui ne valorise rien, est borné par un champ propre, `max_cited_price_age_s`, qui
  remplace `max_price_age_s` (jamais publié dans `live.yaml`). Le même raisonnement que plus haut :
  le relevé du compte a quelques secondes, le cours d'une intention sur clôture plusieurs heures.
- **m1, une vente créditée au pire.** Une vente à cours limité peut s'exécuter à sa limite : elle
  rapporte au moins `quantité × limite`, ses frais restent bornés au plus haut de la limite et du
  dernier cours. Le cash requis est `max(frais(plus haut) − quantité × limite, 0)`.
- **m2, temps réel.** Toute comparaison d'instants et toute durée se font en UTC : Python compare
  et soustrait deux heures d'un même fuseau en heure murale, ce qu'un changement d'heure fausse
  (l'heure glissante perdait l'heure sautée au printemps, un livre lu avant le recul d'automne
  paraissait plus jeune d'une heure).
- **m3.** Une acceptation datée après la décision compte quel que soit son jour (horloge reculée
  au-delà de minuit), au jour, à l'heure, au cash et à la position.
- **m4, trois relevés des envois.** Un journal déplacé, tronqué ou remplacé (une sauvegarde
  ancienne remise en place) lisait « jamais envoyé ». L'ancrage externe du journal (`verify(anchor)`)
  dépend d'une ancre que l'utilisateur recopie à la main : il ne peut servir à chaque envoi.
  Retenu : (a) un registre des envois `var/live/sent.jsonl`, hors de `var/audit`, en ajout seul
  et synchronisé sur disque, écrit avant l'entrée `envoi` et avant l'appel ; une intention trouvée
  au registre ou au journal est refusée ; registre illisible ou impossible à écrire : refus ; (b)
  le relevé du courtier : la Porte refuse une intention dont l'empreinte figure dans
  `known_intents`, les ordres du jour que le courtier montre (contrôle `idempotence`) ; comme une
  intention ne part que le jour où elle est rédigée (contrôle `day`), les ordres du jour couvrent
  tout envoi antérieur. **Risque résiduel** : `var/` entier remis d'une sauvegarde antérieure à
  l'envoi (journal et registre) et une source de livre qui ne montre pas l'ordre ; reste alors le
  dédoublonnage du courtier sur l'`intent_id` (ADR-032), à vérifier sur le client réel. Une
  intention dont le registre est écrit mais pas l'entrée `envoi` ne repart jamais : le côté
  prudent.
- **m5.** Chaque refus de l'adaptateur laisse une entrée `POLICY` de `policy` : objet qui n'est
  pas une intention valide (`schema`, `intention_invalide`, sans empreinte), verrou impossible à
  prendre (`verrou`, `indisponible`, avant toute lecture), registre illisible ou impossible à
  écrire, entrée `envoi` impossible à écrire (`envoi_non_journalise`).
- **m6, frais arrondis au centime supérieur, pour une exécution.** Chaque part des frais
  (forfait, commission, glissement, change) est arrondie au centime supérieur. Les frais
  s'entendent pour une exécution : si le courtier facture forfait ou minimum à chaque exécution
  partielle, un ordre exécuté en plusieurs fois coûte davantage. Plutôt qu'un champ de plus, ce
  cadre est écrit dans la procédure live : l'utilisateur relit la grille du courtier
  (`A_VERIFIER`) et, si elle facture par exécution, porte dans `fixed_fee_eur` et
  `min_commission_eur` la somme sur le nombre d'exécutions qu'il tolère, ou n'ouvre pas le live.
- **m7.** La propriété tire des ordres en devise étrangère, des comptes d'ordres de l'heure au
  plafond, des ventes limitées sous le dernier cours, et place le cash ou le capital au centime
  ou à l'euro du seuil que l'oracle calcule ; l'oracle juge une vente sur le pire cash qu'elle
  laisse, formulé à part. Seuls ont changé les tirages : 3 000 cas, `MIN_SHARE` et le minimum de
  chaque faute inchangés. La propriété seule fait échouer chaque mutation des frais, du change,
  de l'arrondi, du crédit d'une vente, de l'heure, de l'âge des cours et du taux.
- **m8, gardé tel quel.** Des achats ouverts qui engagent plus que le cash refusent même une
  vente sans frais : le compte emprunterait déjà. Documenté et testé.
