---
name: recherche-produit-arbitrage
description: "Revente et arbitrage : écarts de prix entre marchés, rentabilité nette après frais de plateforme, port et taxes, micro-lots. Pas pour lancer ou auditer sa boutique (cerveau-ecommerce)."
---

# Recherche produit et arbitrage

**Pour** : repérer un produit acheté moins cher sur un marché qu'il ne se revend sur un autre (Vinted, Leboncoin,
eBay, Amazon, déstockage, brocantes), calculer ce qui reste vraiment, choisir les lots.
**Pas pour** :
- trouver ou valider un produit pour sa propre boutique, l'auditer, la faire vendre → `cerveau-ecommerce` ;
- le statut, l'URSSAF et la TVA de l'activité de revente → `finance-micro-entreprise`.

## Directives (d'origine, inchangées)

Identifie les anomalies de prix sur les marchés secondaires. Calcule la rentabilité nette en intégrant les frais de
plateforme, d'expédition et les taxes. Structure les données extraites en JSON. Priorise les micro-lots à forte marge.

## Garde-fous

- Frais des plateformes et prix observés changent vite : les vérifier le jour même, sinon [À VÉRIFIER].
- Acheter pour revendre de façon régulière est une activité commerciale : compte professionnel sur les plateformes
  qui l'exigent (Vinted Pro) et revenus déclarés (`finance-micro-entreprise`).
- Jamais de rentabilité annoncée sans le détail du calcul : prix d'achat, frais, port, taxes, temps passé.
