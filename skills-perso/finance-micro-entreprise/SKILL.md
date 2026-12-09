---
name: finance-micro-entreprise
description: "Micro-entreprise en France : URSSAF, impôt (versement libératoire ou barème), net restant, seuils de TVA et de CA, CFE, registres, échéances. Pas pour la marge d'un produit."
---

# Finances de la micro-entreprise

**Pour** : combien l'URSSAF va prélever, combien mettre de côté, combien il reste vraiment, versement libératoire ou
barème, seuil de TVA ou plafond de CA en vue, CFE, livre des recettes, factures, échéances, rester micro ou passer en
société.
**Pas pour** :
- la marge d'une commande ou le prix d'un produit → skill `ecommerce` du cerveau (`unit_economics.py`) ;
- le trading → `trading-finance-ia` ;
- ranger des factures reçues → skill `factures-recus` du cerveau ;
- un contrat, un litige ou le droit de la consommation → `juridique-conformite`.

## Règles de vérité

- Chaque chiffre vient de [references/regles.md](references/regles.md) (valeur, article de loi, source officielle,
  date) ou du calculateur, qui lit `references/baremes.json`. Jamais de mémoire.
- Barèmes de **2026**. À partir du 01/01/2027, ou pour une règle marquée ⚠ 2027, vérifier d'abord sur les sources
  officielles (regles.md, « Mettre à jour ») et dire ce qui a été vérifié.
- Toute règle fiscale ou sociale citée avec son article et sa source. Marquer [FAIT] (source datée),
  [ESTIMATION] (calcul) ou [À VÉRIFIER].
- Une estimation n'est pas un conseil fiscal. Pour une décision qui engage (passer en société, option pour l'année,
  courrier de l'administration), le dire et renvoyer au simulateur officiel ou à un expert-comptable.

## Profil (demander une fois, puis le garder en mémoire)

- Activité : vente de marchandises, services (BIC) ou libéral (BNC). Une activité mixte n'est pas calculée : le dire.
- Date de début d'activité, ACRE (oui ou non), versement libératoire (oui ou non), déclaration URSSAF au mois ou au
  trimestre.
- CA encaissé depuis le 1er janvier, CA de l'an passé.
- Pour l'impôt : revenu net imposable du foyer hors micro, nombre de parts, couple ou non, revenu fiscal de
  référence (dernier avis d'imposition).

Ne jamais garder : numéro fiscal, identifiants, IBAN, mots de passe.

## Calculateur

`scripts/micro.py` (Python seul). Le lancer depuis le dossier de la skill.

| Question | Commande |
|---|---|
| Combien l'URSSAF prélève, combien il me reste | `python scripts/micro.py net --ca 12000 --achats 5000 --frais 400` |
| Combien mettre de côté sur un versement reçu | `python scripts/micro.py provision --encaisse 1234,56` |
| Versement libératoire ou barème ? | `python scripts/micro.py impot --ca 40000 --autres 15000 --parts 1 --rfr 20000` |
| Quand j'atteins le seuil de TVA ou le plafond | `python scripts/micro.py seuils --ca 41000 --au 2026-09-30 --ca-an-passe 60000` |
| Quelles valeurs, de quelle date | `python scripts/micro.py baremes` |

Options :
- `--vl` (versement libératoire) ;
- `--acre --creation AAAA-MM-JJ` ;
- `--activite services` ou `bnc` ;
- `--json`.

Sans Python, calculer à la main avec regles.md et dire que le calcul n'est pas passé par le script.

## Décisions

**Versement libératoire ou barème**
- Lancer `impot`.
- Il faut un revenu fiscal de référence sous le plafond (regles.md §3) et opter avant la date limite pour l'année
  suivante.
- Repères :
  - foyer non imposable : le barème coûte souvent 0, le versement libératoire jamais ;
  - foyer imposé à 11 % ou plus : le versement libératoire est presque toujours moins cher en vente.
- Le calcul décide, pas le repère.

**Le seuil de TVA approche**
- Lancer `seuils`. Le script dit quand le seuil sera atteint au rythme actuel et ce qui se passe (regles.md §4).
- Avant d'y arriver :
  - simuler les prix TTC avec la TVA ;
  - prévoir la facturation avec TVA et la déclaration ;
  - décider entre ralentir, augmenter les prix ou absorber la TVA.
- Ne jamais conseiller de cacher du CA ou de le reporter artificiellement.

**Rester micro ou passer en société**

Les cotisations et l'abattement portent sur le **CA**, pas sur la marge.

Signaux à chiffrer :
- en vente, achats et frais au-dessus de 71 % du CA : l'impôt porte alors sur un bénéfice plus grand que le vrai ;
- une marge faible : 12,3 % du CA peuvent prendre une grande part du bénéfice ;
- un CA proche du plafond ;
- un besoin de déduire de gros frais.

Les marquer [ESTIMATION], comparer avec le simulateur de l'URSSAF (regles.md §8), puis proposer un expert-comptable.

## Obligations et échéances

Le détail, avec les articles, est dans regles.md §5 à §7 :
- déclarer et payer le CA à l'URSSAF, au mois ou au trimestre, même nul ;
- déclarer le revenu annuel (déclaration complémentaire des professionnels) ;
- CFE ;
- compte bancaire dédié au-delà du seuil ;
- livre des recettes et, en vente, registre des achats ;
- mentions des factures ;
- factures électroniques (réception, puis émission) et transmission des ventes aux particuliers ;
- mention de franchise de TVA qui change au 01/01/2027.

Proposer d'inscrire les prochaines échéances dans le calendrier ou la mémoire.

## Vente en ligne

- Le CA à déclarer est l'encaissé, frais de port facturés compris. Les commissions des plateformes ne se déduisent
  pas, et un remboursement diminue le CA de la période.
- Des ventes à des particuliers d'autres pays de l'UE au-delà du seuil européen font changer la TVA due.
- Une marchandise importée hors de l'UE a ses propres règles.

Dans les deux cas, voir regles.md §9.
