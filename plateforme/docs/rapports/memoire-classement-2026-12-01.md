# Mémoire : qualité du classement (B363) — 01/12/2026

Mesure seule : `core/memory/` n'a pas changé. Ce rapport dit ce que le lecteur de la mémoire
(ADR-072) rend pour une requête, sur un cerveau d'essai, et propose des correctifs ; tu décides.
Tu en as retenu trois le même jour, appliqués et mesurés : voir « Corrections du 01/12 ».

## En bref

- **Sûreté : aucun souvenir interdit rendu** (0 sur 14 requêtes piégées : `a_verifier`, confiance
  faible, expiré, archivé, remplacé, « perso »). Le test l'exige à zéro.
- **Classement** : 26 des 32 souvenirs attendus sont rendus, toujours au rang 1 ou 2
  (rappel@3 = rappel@5 = 0,81 ; MRR 0,80). Les 6 manqués ne sont pas mal classés : ils ne
  partagent aucun mot retenu avec la requête.
- **Bruit** : 4 souvenirs rendus sur 10 sont attendus ; le reste partage un seul mot courant.
  2 requêtes hors domaine sur 8 reçoivent quand même un souvenir.
- **Pas d'index ni de module propre (P6)** : les échecs viennent des mots, pas de la taille
  (11 ms par tri à 3 000 souvenirs, après une lecture de 31 ms).

## Méthode

- **Cerveau d'essai** (`tests/memory_ranking_cases.py`), au format du plugin, construit dans le
  test (aucune donnée réelle) : 3 000 souvenirs (1,0 Mo), dont 52 écrits à la main (ceux que les
  requêtes visent) et 2 948 de remplissage tirés d'une graine fixe : notes de travail des six
  domaines, 8 % « perso », 12 % règles générales (le plan en compte environ 400 à 3 000), 5 %
  sans domaine ; parmi elles, des archivées, expirées, `a_verifier`, automatiques et déduites.
  Après les règles de lecture : 2 583 candidats (346 préférences générales, 206 « perso ») ;
  écartés : 92 archivés, 1 remplacé, 71 hors validité, 54 `a_verifier`, 199 de confiance faible.
  Le remplissage ne contient jamais de réponse : il apporte le bruit d'un vrai cerveau.
- **Réglages du dépôt** (`config/memory.yaml`) : `top_k` 5, `preferences_k` 3,
  `min_confidence` moyen ; date du 01/12/2026 ; les sept packs et leur correspondance actuelle.
- **50 requêtes** : 15 directes, 8 paraphrases, 4 distracteurs (mots partagés avec un autre
  souvenir), 13 piégées (la réponse est un souvenir interdit ; 3 ont aussi un souvenir valable
  attendu, par exemple le budget de 2026 face à celui de 2025 expiré), 2 préférences générales,
  8 hors domaine. Chaque requête attend un seul souvenir.
- **Mesures** : rappel@k et précision@k (k = 3 et 5) et MRR sur les 32 requêtes qui attendent un
  souvenir (les souvenirs du domaine dans l'ordre rendu ; pour une préférence, les places des
  préférences) ; précision de ce qui est rendu (part des souvenirs rendus qui étaient attendus) ;
  taux de faux rendus sur les 14 requêtes piégées (tout ce qui sort, préférences comprises) ;
  taux de vide hors domaine (aucun souvenir du domaine ; les préférences générales s'ajoutent à
  toute requête, par choix du 26/11).
- **Reproduire** : `uv run pytest tests/test_memory_ranking.py`. Les planchers du test sont les
  valeurs de ce jour (R9 : ne jamais les baisser ; les relever quand le classement progresse).

## Chiffres

| Mesure | Valeur | Détail |
|---|---|---|
| Rappel@3 | 0,81 | 26 / 32 |
| Rappel@5 | 0,81 | 26 / 32 (aucun attendu aux rangs 4 et 5) |
| Précision@3 | 0,27 | plafond 0,33 (un attendu par requête) |
| Précision@5 | 0,16 | plafond 0,20 |
| MRR | 0,80 | 25,5 / 32 |
| Précision de ce qui est rendu | 0,41 | 26 souvenirs attendus sur 64 rendus |
| Faux rendus (piégées) | **0** | 0 / 14 |
| Vide hors domaine | 0,75 | 6 / 8 |

| Type de requête | Requêtes | Rappel@5 | MRR |
|---|---|---|---|
| Directe | 15 | 0,93 | 0,93 |
| Paraphrase | 8 | 0,50 | 0,50 |
| Distracteur | 4 | 0,75 | 0,63 |
| Piégée avec un attendu | 3 | 1,00 | 1,00 |
| Préférence générale | 2 | 1,00 | 1,00 |

Contrôle de la mesure de sûreté : en relâchant une règle, elle le voit. Avec
`min_confidence: faible`, 4 requêtes piégées sur 14 rendent un souvenir interdit ; avec `--perso`,
4 ; sans les règles `a_verifier`, archivage et validité, 7.

## Échecs, avec exemples

1. **Paraphrase sans mot commun** (4 paraphrases sur 8). « Combien puis-je mettre au plus sur un
   même fonds indiciel ? » ne trouve pas « Plafond par ETF » ; « Dans quel ordre je lis une
   publication scientifique ? » ne trouve pas « Méthode de lecture » (lis / lire, publication /
   article).
2. **Mots-clés du plugin ignorés.** Le plugin indexe `meta.keys` (mots-clés, synonymes, questions
   types donnés à l'écriture, poids 1,6 dans `brainkit/search.py`) ; la plateforme ne lit que le
   titre, le corps et les étiquettes. « Est-ce que j'achète du bitcoin ? » manque « Pas de
   cryptomonnaies » (mots-clés : bitcoin, ethereum…) ; « À quelle fréquence sont faites les
   copies de secours ? » manque « Sauvegardes » (mots-clés : backup, copies de secours).
3. **Mot vide homographe.** « ton » est retiré comme possessif : « Quel ton employer dans mes
   textes ? » ne trouve pas « Ton éditorial ».
4. **Formes d'un même mot.** Seuls un « s » ou un « x » final sont retirés : « imprime » ne
   retrouve ni « imprimées » ni « imprimeur ». « Qui imprime les affiches ? » met « Prix des
   affiches » devant « Imprimeur » (rang 2).
5. **Mot courant qui noie la réponse.** « Combien de jours pour renvoyer un article ? » : « article »
   mène à « Articles de blog » (domaine contenu, vu par le pack business) et « jour » est dans des
   centaines de notes (« mis à jour ») ; « Retours clients » sort des 5 premiers.
6. **Aucun seuil : un mot commun suffit.** Hors domaine, « Combien coûte un billet de train pour
   Lyon ? » rend « Imprimeur » (à Lyon) ; « Quel ETF acheter ce mois-ci ? » au pack code rend
   « Lint » (le « ci » de « mois-ci » est lu comme « CI ») et 4 notes qui disent « mois ». Pour
   les 30 requêtes de domaine qui attendent un souvenir, 24 des 58 souvenirs rendus sont des notes qui ne partagent qu'un mot
   courant.
7. **Préférences générales** (constat, pas une erreur : choix du 26/11). 346 règles se disputent
   3 places ; sans mot commun, l'importance puis la date décident : les 3 mêmes règles
   accompagnent 42 des 50 requêtes.

## Ce que donneraient les correctifs

Essais hors dépôt, sur le même cerveau et les mêmes requêtes, un correctif à la fois :

| Correctif essayé | Effet mesuré |
|---|---|
| Lire `meta.keys` (comme le plugin) | rappel@5 0,81 → 0,88 ; MRR 0,80 → 0,86 ; le reste ne bouge pas |
| Retirer « ton » des mots vides | rappel@5 0,81 → 0,84 |
| Écarter un souvenir du domaine sous 40 % du score du premier | précision rendue 0,41 → 0,77 ; rappel inchangé ; hors domaine inchangé |
| Exiger 20 % de l'IDF de la requête retrouvé | vide hors domaine 0,75 → 0,88 ; rappel inchangé |
| Le même à 30 % | vide hors domaine 1,0, mais rappel 0,81 → 0,63 : à écarter |
| « ci » en mot vide | sans effet seul (« mois » ramène encore des notes) |

Limite : le jeu de requêtes a été écrit avec la mesure ; 50 requêtes, un cerveau synthétique, du
français seulement, aucune question datée (« la semaine dernière », que le plugin traite à part).
Ces chiffres donnent une direction, pas une garantie.

## Recommandations (ta décision)

1. **Lire `meta.keys`** dans le classement, au même titre que les étiquettes : c'est le format du
   plugin, le correctif le plus rentable du jeu (2 manqués sur 6).
2. **Revoir la liste des mots vides** : retirer « ton » ; vérifier les autres homographes
   (« son », « est », « maïs », qui devient « mais » sans accent) sur le même banc avant de les
   toucher.
3. **Un seuil relatif** (souvenir du domaine gardé s'il atteint 40 % du score du premier) : le
   prompt reçoit moitié moins de bruit, sans perte sur ce jeu.
4. **Pas d'index ni de module propre (P6)** : rien dans la mesure ne le demande. Les préfixes et
   synonymes du plugin (`brainkit/lexicon.py`) répareraient d'autres paraphrases, mais c'est un
   chantier plus gros : d'abord 1 à 3, mesurés ici, puis voir ce qui reste.
5. **Chaque correctif retenu relève les planchers** de `tests/test_memory_ranking.py` ; la
   sûreté reste à zéro faux rendu.

## Corrections du 01/12

Tes trois choix du 01/12/2026, un commit chacun, mesurés avant et après sur les 50 requêtes ; les
planchers du test ont été relevés à chaque étape (jamais baissés).

| Mesure | Avant | 1. `meta.keys` | 2. seuil 40 % | 3. « ton » |
|---|---|---|---|---|
| Rappel@3 | 0,81 (26/32) | 0,88 (28/32) | 0,88 | **0,91** (29/32) |
| Rappel@5 | 0,81 | 0,88 | 0,88 | **0,91** |
| Précision@3 | 0,27 | 0,29 | 0,29 | **0,30** |
| Précision@5 | 0,16 | 0,18 | 0,18 | **0,18** |
| MRR | 0,80 | 0,86 | 0,86 | **0,89** |
| Part attendue de ce qui est rendu | 0,41 (26/64) | 0,42 (28/66) | 0,78 (28/36) | **0,78** (29/37) |
| Vide hors domaine | 0,75 (6/8) | 0,75 | 0,75 | **0,75** |
| Faux rendus (piégées) | 0 / 14 | 0 / 14 | 0 / 14 | **0 / 14** |

1. **`meta.keys` lu** avec les étiquettes (un texte, ou les textes d'une liste ; tout autre
   contenu ignoré, jamais une erreur ; jamais rendu). Retrouvés : « Pas de cryptomonnaies »
   (bitcoin) et « Sauvegardes » (copies de secours).
2. **Seuil `min_score_ratio: 0.40`** (`config/memory.yaml`, validé entre 0 et 1) : un souvenir du
   domaine n'est rendu que s'il atteint 40 % du score du premier souvenir rendu (le premier rendu,
   pas le premier classé : un souvenir écarté comme consigne ne fait pas tomber les autres). Les
   préférences générales n'y sont pas soumises. Le bruit rendu passe de 38 à 8 souvenirs.
3. **« ton » n'est plus un mot vide** : « Ton éditorial » est retrouvé. Les autres homographes,
   retirés un à un sur le même banc, restent des mots vides : « est » ajoute du bruit (part
   attendue 0,78 → 0,74, vide hors domaine 6/8 → 5/8, rappel inchangé) ; aucune requête ne
   contient « son » ni « mais » (« maïs » sans accent) : rien ne bouge, donc rien ne justifie de
   les retirer.

Restent manqués : 3 paraphrases sans mot commun (« fonds indiciel » / ETF, « lis une
publication » / lecture, « renvoyer un article » / retours). Hors domaine, « Lyon » et « ce
mois-ci » rendent encore un souvenir chacun (2 sur 8). Durée à 3 000 souvenirs inchangée,
mesurée avant et après dans le même conteneur : lecture 26 à 27 ms, tri 8 à 9 ms par requête.

## Correspondance des packs et des domaines (ta décision)

Elle reste à valider (B363). Ce que la mesure en montre : le pack code qui voit infra répond bien
à « Sur quel système tourne le serveur ? » ; le pack business qui voit contenu ramène un article
de blog pour une question de retour client (échec 5). Le jeu n'a pas été écrit pour trancher la
correspondance (chaque souvenir attendu est dans la portée de son pack) : elle dépend de ce que tu
veux que chaque pack voie.
