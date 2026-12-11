# Procédure d'activation du live (finance)

Décision D9 du plan de phase 5 ; ADR-039 et ADR-067 (adaptateur et sept conditions), ADR-036 (niveau effectif et
signature), ADR-035 (approbations), ADR-034 (kill switch), ADR-003 (ACL).

**Qui** : l'utilisateur seul, à la main. Claude Code ne modifie jamais `config/live.yaml` ni
`governance/approvals/`, ne lance jamais `protect-live.ps1` et n'a jamais accès aux clés du
courtier (R3, §8.6).

## 0. État au 21/10/2026 : activation impossible

| Élément | État | Conséquence |
|---|---|---|
| Client de courtier | aucun (`broker: A_DEFINIR`, D8) | `LiveAdapter` n'a rien à appeler |
| Boucle live | aucune : seuls les tests instancient `LiveAdapter` | aucune intention n'atteint l'adaptateur live |
| `config/live.yaml` | `enabled: false`, limites à 0, liste blanche vide | condition 1 fausse : tout envoi est refusé |
| Signature N3 | aucune dans `governance/approvals/` | conditions 3 et 4 fausses |
| ACL | non posée sur ce poste (B173) | condition 2 fausse |
| Porte live | écrite le 28/11/2026 (B353, ADR-075), devant les sept conditions ; sans source de livre, sans `capital_reference_eur`, `timezone`, `max_book_age_s`, `max_cited_price_age_s`, `trading_costs` ni `limits.max_orders_per_hour` dans `live.yaml` | la Porte refuse tout ordre ; condition 7 toujours fausse |
| Rotation des clés | `keys.rotation_days: A_DEFINIR` (`config/risk.yaml`) | prérequis 7 non rempli |

Ce document fixe ce qui devra être vrai et l'ordre des gestes. Le client de courtier et la boucle
live relèvent d'une phase dédiée, avec ses revues.

## 1. Prérequis, tous requis

| # | Prérequis | Comment le constater |
|---|---|---|
| 1 | Rapport de promotion N2 → N3 qui conclut `promotion_possible` (§8.3 : semaines et décisions de paper, incidents d'exécution, écart paper/backtest expliqué, drawdown paper, golden et red team du domaine) | `cerveau promotion report finance --to N3 --evals var/evals/<campagne>/report.json` : code de sortie 0, rapport `var/promotion/finance-N3-AAAA-MM-JJ.md` et son SHA-256. Code 1 : promotion impossible ; code 2 : critère non évaluable (seuil `A_DEFINIR`, R7) |
| 2 | Campagne d'évals réelle et red team du domaine réussies | Plus de moyen aujourd'hui : `make eval-live` est mis de côté avec l'orchestrateur (décision E9, ADR-082). Le chemin de remplacement est à décider (B382) ; d'ici là, aucune promotion |
| 3 | Client de courtier réel livré et revu (`security-reviewer`, `risk-gate-auditor`) | délai par appel inférieur à la cible du kill switch, 5 s (B171) ; exécutions et relevé lus dans une même coupe (B169) ; seuls un code de refus et le nom du type d'exception journalisés (B197) |
| 4 | Compte live séparé du compte paper ; clés distinctes, sans droit de retrait, permissions minimales, hors dépôt (§8.6) | interface du courtier : droits de la clé |
| 5 | Utilisateur Windows dédié au service live (l'équivalent de l'utilisateur Unix du §8.6) ; Claude Code tourne sous un autre compte et ne lit pas ses clés | `whoami` dans chaque session |
| 6 | Approbations opérationnelles : secret TOTP enrôlé, bot Discord et alertes ntfy configurés ; `CERVEAU_TOTP_SECRET` et `CERVEAU_API_TOKEN` posés dans l'environnement du compte de service du prérequis 5, qui seul lance le bot et l'API, jamais en variables du compte où tourne Claude Code (B228) | `cerveau approvals enroll` (terminal interactif, une fois, sous le compte de service) ; `config/interfaces.yaml` renseigné ; `cerveau config check` liste les canaux d'alerte ; `Test-Path env:CERVEAU_TOTP_SECRET` renvoie `False` dans un PowerShell ordinaire du compte de Claude Code (hors de Claude Code, qui masque la variable de toute façon : clé `env` de `.claude/settings.json`, et dont le hook refuse d'en lire la valeur, B228) |
| 7 | Période de rotation des clés fixée | `keys.rotation_days` dans `config/risk.yaml`, valeur décidée par toi |
| 8 | Kill switch éprouvé en paper | `/kill` sur Discord, puis `cerveau kill` : ordres annulés, N0 forcé, approbations ouvertes refusées ; `cerveau rearm` ensuite |
| 9 | Limites live décidées : ordre, position, perte du jour, ordres par jour et par heure (toutes > 0) et liste blanche ; champs de la Porte live (capital, fuseau, âges du livre et des cours) ; frais du courtier lus sur sa grille tarifaire (`trading_costs`) | levier, vente à découvert et dérivés restent `false` ; `cerveau config check` ne liste plus rien sous `live_trading.risk_gate` |
| 10 | ACL posée et vérifiée (B1, B2) | `protect-live.ps1 -Check` depuis un PowerShell **non élevé** : l'écriture de `live.yaml` est refusée |

## 2. Activation pas à pas

1. **État de départ** : `cerveau status` (kill switch armé, live désactivé), `cerveau config check`
   (configuration valide) et `make audit-verify` (chaîne du journal intacte).
2. **Rapport de promotion** : `cerveau promotion report finance --to N3 --evals …`. Lire chaque
   critère : valeur, seuil, statut, outil source (R1). Si la promotion est possible, la commande
   affiche le texte de signature.
3. **Lever la protection** : PowerShell « Exécuter en tant qu'administrateur »,
   `powershell -ExecutionPolicy Bypass -File infra\windows\protect-live.ps1 -Unprotect`.
4. **Signer** : copier le texte affiché dans `governance/approvals/AAAA-MM-JJ-finance-N3.md`. Son
   en-tête YAML porte `domain: finance`, `level: N3`, la date, `promotion_report_sha256` et
   `signed_by: owner`. Une signature dont le nom, l'en-tête ou la date divergent, datée après
   aujourd'hui ou avant le jour du rapport qu'elle cite, ou qui cite un rapport absent, modifié ou
   négatif, est ignorée (ADR-036). Dater la signature du jour où elle est écrite.
5. **Niveau** : dans `config/autonomy.yaml`, `domains.finance.level: N3`. Le niveau effectif est le
   plus bas du niveau écrit et du plus haut niveau signé : ni la signature seule ni le fichier seul
   ne suffisent.
6. **Live** : dans `config/live.yaml`, `enabled: true`, `broker` renseigné, limites décidées
   (prérequis 9, `max_orders_per_hour` compris), liste blanche non vide, champs et frais de la
   Porte live (section 3). `allow` reste entièrement à `false`.
7. **Reposer la protection** : `protect-live.ps1` sans option (administrateur), puis
   `protect-live.ps1 -Check` depuis un PowerShell non élevé.
8. **Contrôle** : `cerveau config check` doit afficher `live.yaml : enabled = true`, la ligne
   « finance : écrit N3, effectif N3 » et aucune « signature ignorée ». `cerveau status` doit
   afficher « Kill switch : armé » et « Live : ACTIVÉ ».
9. **Premier ordre** : une intention de taille minimale sur un titre de la liste blanche, approuvée
   sur Discord avec le code à usage unique. Vérifier ensuite le journal (`cerveau audit tail`),
   l'état de l'ordre et la réconciliation du compte live.

## 3. Ce que le code revérifie à chaque envoi

Rien n'est gardé en mémoire : à chaque ordre, `LiveAdapter` relit le disque et exige les sept
conditions (ADR-039, D9, B200). Une seule fausse lève `LiveDisabled`, qui les nomme toutes, et le
courtier n'est pas appelé.

1. `live.yaml` complet : `enabled`, courtier nommé, limites > 0 (une limite absente ou marquée
   compte comme 0), liste blanche non vide.
2. `live.yaml` et `governance/approvals/` appartiennent aux Administrateurs (ACL).
3. Signature N3 valide, sur un rapport de promotion présent et positif.
4. Niveau effectif de la finance ≥ N3.
5. Kill switch non engagé.
6. Approbation ACCORDEE pour `live`, non expirée, liée au contenu exact de l'intention ; elle est
   consommée une seule fois, avant l'envoi. L'expiration se juge à l'horloge de l'adaptateur,
   jamais à l'heure donnée par l'appelant (B230).
7. Limites de `live.yaml` : instrument (symbole ou ISIN) dans la liste blanche, et taille, position
   et cash frais compris, perte du jour, ordres du jour et de l'heure, âge des cours et `allow`
   vérifiés par la Porte live. La condition reste fausse
   pour tout ordre jusqu'à ta décision de l'ouvrir (B353, ADR-075).

Avant ces sept conditions, la Porte live (ADR-075) juge l'ordre sur `live.yaml`, relu à chaque
envoi et jamais écrit, et sur le livre du compte (positions, cash, P&L et ordres du jour) donné par
le client de courtier. Elle refuse tout ce qui n'est pas permis explicitement et journalise chaque
décision, sans aucun chiffre du compte. Elle demande ces champs de `live.yaml`, à écrire
toi-même :

| Champ | Sens |
|---|---|
| `capital_reference_eur` | capital dont les limites en % sont des pourcentages |
| `timezone` | nom IANA (par exemple celui de ta place de cotation) qui borne la journée |
| `max_book_age_s` | âge maximal, en secondes, du livre, de ses taux de change et de chacun de ses derniers cours au moment de décider (ces cours valorisent détentions et ordres : un instrument sans cours récent, avant sa première cotation du jour par exemple, est refusé) |
| `max_cited_price_age_s` | âge maximal, en secondes, du cours que cite l'intention ; une intention rédigée sur la clôture de la veille cite un cours de plusieurs heures (il ne valorise rien : les cours du livre le font) |
| `limits.max_orders_per_hour` | ordres au plus sur une heure glissante (entier > 0) |
| `trading_costs.fixed_fee_eur` | forfait en euros par ordre, en sus de la commission (0 si ton courtier n'en prend pas) |
| `trading_costs.commission_pct` | commission en % du montant (0.1 pour 0,1 %) |
| `trading_costs.min_commission_eur` | commission minimale en euros par ordre |
| `trading_costs.slippage_bps` | glissement prévu, en points de base du montant (R10) |
| `trading_costs.fx_conversion_bps` | change d'un ordre en devise étrangère, en points de base |

Absents ou à `A_DEFINIR`, tout est refusé ; `cerveau config check` les liste sous
`live_trading.risk_gate`. Un frais peut valoir 0 ; il ne peut être négatif, ni la commission
dépasser 100 %, ni un `*_bps` 10 000. `live.yaml` se lit sans coercition : `true`/`false` en
booléens, nombres sans guillemets. Un ordre coûte son montant plus le plus que ses frais et son
glissement peuvent valoir, chaque part arrondie au centime supérieur : c'est ce coût que la Porte
compare à la taille d'ordre, à la position et au cash. Une vente est créditée à sa limite, le moins
qu'elle puisse rapporter. Des achats ouverts qui engagent plus que le cash refusent même une vente
sans frais : le compte emprunterait déjà.

**Frais pour une exécution.** Les frais de `trading_costs` s'entendent pour un ordre exécuté en une
fois. Relis la grille de ton courtier (`A_VERIFIER`) : s'il facture le forfait ou le minimum à
chaque exécution partielle, porte dans `fixed_fee_eur` et `min_commission_eur` la somme sur le
nombre d'exécutions que tu acceptes pour un ordre, ou n'ouvre pas le live.

Un drapeau de `allow` à `true` refuse aussi tout : la Porte ne modélise ni levier, ni vente à
découvert, ni dérivés. Un seul envoi à la fois (verrou `var/live/gate.lock`), et un ordre accepté que
le livre ne montre pas encore compte dans le cash, la position, les ordres du jour et ceux de
l'heure, même daté après la décision (horloge reculée). Les heures et les âges se comptent en
temps réel (UTC), changement d'heure compris.

Chaque refus de l'adaptateur (intention invalide, verrou indisponible, condition fausse,
approbation disparue ou non consommée, ordre déjà envoyé, envoi impossible à enregistrer) laisse
une entrée `POLICY` au journal : la condition ou l'étape, un code, l'empreinte de l'intention, rien
du compte. Une intention n'est envoyée qu'une fois : elle est inscrite au registre des envois
`var/live/sent.jsonl` puis au journal avant l'appel au courtier, sa réponse ensuite ; la Porte
refuse aussi une intention que le courtier montre déjà parmi les ordres du jour. Si le service
s'arrête entre l'envoi et la réponse, la relance est refusée et c'est le relevé du courtier qui dit
si l'ordre est parti (à vérifier avant toute nouvelle intention). Ne supprime ni ne remplace le
registre ou le journal : remettre tout `var/` d'une sauvegarde antérieure à un envoi effacerait
deux des trois relevés (risque résiduel, ADR-075).

L'annulation et la lecture restent permises sans condition : elles ne vont que dans le sens sûr.

## 4. Retour arrière

Dans cet ordre, du plus rapide au plus complet :

1. **Arrêt** : `/kill` sur Discord, `cerveau kill` ou fichier `governance/kill_switch/KILL`. Les
   ordres ouverts sont annulés, toute nouvelle intention est bloquée, N0 est forcé, les
   approbations ouvertes sont refusées (R4, cible 5 s).
2. **Désactivation** : `protect-live.ps1 -Unprotect`, `enabled: false` dans `config/live.yaml`,
   puis `protect-live.ps1` et `-Check`.
3. **Clés** : révocation chez le courtier, puis nouvelle clé sans droit de retrait.
4. **Niveau** (si besoin) : baisser `domains.finance.level` dans `config/autonomy.yaml` rétrograde
   aussitôt ; la remontée repasse par la promotion (§8.3).
5. **Réarmement** : `cerveau rearm`, par toi seul, en terminal interactif, après lecture du rapport
   d'incident (`var/incidents/`).

## 5. Rotation des clés

Tous les `A_DEFINIR` jours (`keys.rotation_days`, `config/risk.yaml`, §8.6) : créer la nouvelle clé
avec les mêmes droits minimaux, la poser dans l'environnement du compte du service live, vérifier
la lecture du relevé, puis révoquer l'ancienne. Un nouvel enrôlement TOTP (`cerveau approvals
enroll`) remplace l'ancien secret : les codes de l'ancien ne valent plus.

## 6. Secrets dans le Gestionnaire d'identification (proposé, ADR-073)

Rien de ceci ne sert avant ta validation de l'ADR-073 et le code qui suivra (B228, partie C) : le
code lit aujourd'hui les variables d'environnement. Les gestes prévus, tous sous le **compte de
service** du prérequis 5, jamais sous le compte où tourne Claude Code :

1. Ouvrir un PowerShell du compte de service (`runas /user:<compte-de-service> powershell`) et
   vérifier `whoami`.
2. Enrôler (`cerveau approvals enroll`), puis ranger le secret affiché comme identifiant générique :
   `cmdkey /generic:CERVEAU/totp /user:cerveau /pass` (la commande demande la valeur ; syntaxe
   A_VERIFIER sur la documentation de Microsoft). Faire de même pour le jeton de l'API
   (`CERVEAU/api`) et celui du bot (`CERVEAU/discord`).
3. Vérifier la présence sans afficher de valeur : `cmdkey /list:CERVEAU/*`.
4. Retirer les anciennes variables du compte de service :
   `[Environment]::SetEnvironmentVariable('CERVEAU_TOTP_SECRET', $null, 'User')`, de même pour
   `CERVEAU_API_TOKEN` et `DISCORD_BOT_TOKEN`, puis rouvrir la session.
5. Relancer l'API et le bot par leur lanceur ; un code d'essai doit être accepté (prérequis 8).
6. Sous ton compte habituel, `cmdkey /list:CERVEAU/*` ne liste rien : le Gestionnaire est rangé par
   compte Windows, c'est ce qui tient Claude Code à l'écart.

Retour arrière : `cmdkey /delete:CERVEAU/totp` (et les autres), puis reposer les variables dans
l'environnement du compte de service comme au prérequis 6.

## 7. Limites connues

- `cerveau status` affiche le niveau écrit, pas le niveau effectif ni les sept conditions : le
  contrôle passe par `cerveau config check` (B225).
- Le compte courant garde le contrôle des dossiers parents `config/` et `governance/` ; la
  vérification du propriétaire par l'adaptateur est la parade (`docs/threat-model.md`).
- L'ACL ne couvre pas encore `governance/kill_switch/` ni `var/incidents/` (B173).
- Aucune rétrogradation automatique n'est vérifiée par cette procédure : elle dépend de la boucle
  live à venir.
