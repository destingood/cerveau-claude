---
name: demenagement
description: "Quand l'utilisateur prépare ou suit un déménagement de logement : quoi faire et pour quand, qui prévenir, ce qui est en retard. Pas pour déplacer le cerveau, un site, un serveur ou des fichiers."
metadata:
  triggers: >-
    « je déménage » « on déménage » « nous déménageons » « je vais déménager » « mon déménagement » « notre
    déménagement » « préparer mon déménagement » « planning de déménagement » « rétroplanning de déménagement »
    « checklist de déménagement » « j'emménage » « on emménage » « nous emménageons » « changer d'appartement » « changer de logement »
    « déclarer mon changement d'adresse » « signaler mon changement d'adresse » « prévenir de mon changement
    d'adresse » « état des lieux de sortie » « état des lieux d'entrée » « préavis de mon logement » « préavis de mon
    appartement » « donner congé à mon bailleur » « récupérer mon dépôt de garantie » « devis de déménageurs » Ne pas
    utiliser pour « déménage le cerveau » « déménage mon site » « déménage mes fichiers » « déménage le serveur ».
---

# Déménagement : quoi faire, pour quand, et rien d'oublié

Écrite pour le cerveau. Outil : `scripts/demenagement.py` (bibliothèque standard, aucun réseau). Les tâches, les
organismes et leurs délais viennent de `references/` ; **les dates sont calculées par le script, jamais de tête**.

## À savoir (service-public.gouv.fr, lu le 03/12/2026)
- **Préavis, logement vide** : 3 mois ; 1 mois en zone tendue ou quand on obtient un logement social, à condition de
  l'écrire dans la lettre (F1168). **Meublé** : 1 mois. **Foyer** (FJT, résidence sociale) : 8 jours (F2018). Le
  préavis court du jour où la lettre est **reçue** (recommandé avec avis de réception, ou remise contre récépissé).
- **États des lieux** : 10 jours après l'entrée pour faire compléter celui d'entrée (F31270) ; la vétusté ne se retient
  pas sur le dépôt (F33671). **Dépôt** rendu sous 1 mois si la sortie est conforme, 2 sinon (F31269) ; 15 jours
  dans un foyer conventionné (art. R353-159 CCH).
- **Assurance habitation** : obligatoire pour un locataire (F31300) ; prévenir l'ancienne du départ, résiliation sans
  frais 1 mois après (F10827).
- **Une démarche en ligne** (R11193) prévient impôts, Caf, assurance maladie, retraites, France Travail, cartes
  grises ; la carte grise a 1 mois (F12118) ; l'entreprise se déclare sur le guichet des formalités (F36250).
- **Stationnement du camion** : jusqu'à 2 mois d'instruction en mairie (F23509).
- **Aides** : Visale se demande avant de signer le bail (F33453) ; l'avance Loca-Pass au plus tard 2 mois après
  l'entrée (F18490) ; le FSL passe par une assistante sociale (F1334). L'organisme décide : ne jamais dire « tu l'auras ».

Une ligne marquée « usage » n'a pas de règle officielle lue : le dire quand l'utilisateur s'appuie dessus.

## Méthode
1. **La situation**, en une fois : date ; clés du nouveau logement et remise des anciennes ; au départ locataire,
   foyer, propriétaire ou premier logement ; meublé, zone tendue, logement social ; véhicule ; activité chez soi ;
   enfants ; animaux ; adultes ; déménageurs ou utilitaire. Une réponse qui manque se demande.
2. **Le plan** : `python scripts/demenagement.py plan <dossier> --date 15/03/2027 --cles-entree 12/03 --depart foyer
   …` (dossier hors de `~/.claude`) → `plan.csv` : retards, tout de suite, puis par date. Déjà fait : `fait <dossier> <id>`.
3. **Qui prévenir** : `organismes <dossier>` → `organismes.csv`, que l'utilisateur complète (noms, lignes à lui) ;
   `demarches <dossier>` montre ce qui reste.
4. **Les lettres** : `lettre <dossier>` les liste, `lettre <dossier> conge-foyer` l'écrit avec ses dates ; les
   `[À COMPLÉTER]` se remplissent avec l'utilisateur. Rien n'est envoyé.
5. **L'état des lieux** : `etat-des-lieux <dossier> --logement nouveau --pieces "séjour, cuisine"`, puis `--ecarts`.
6. **La logistique** : `inventaire <dossier> --pieces "chambre, cuisine, box"` (l'utilisateur compte ; sort : garder,
   box, vendre, donner, jeter, rester, acheter) → volume, utilitaire, trajets ; `carton <dossier> --piece cuisine
   --contenu "…"` dit quoi écrire au marqueur, `ou <dossier> grille-pain` le retrouve ; `devis <dossier>` compare
   à volume égal ; `jour-j <dossier> --aides 2` donne le déroulé. Volumes et durées sont des ordres de grandeur.
7. **L'argent** : `budget <dossier> --parts "Prénom 50, Prénom 50"` (montants des devis et factures, qui a payé,
   « offert », pro = oui) → écarts et qui doit quoi au centime. `aides <dossier>` : les aides possibles, posées en
   questions (`plan … --moins-30`, `--non-salarie`…) ; une aide confirmée entre dans le plan. Jamais de promesse.
8. **Les à-faire** : `brain proj add "<dossier>"`, puis `a-faire <dossier> --projet <id>` montre les commandes ;
   **rien n'est posé avant le « oui »**, puis `a-faire <dossier> --poses`. Un changement : relancer `plan`, puis `a-faire`.

## Règles
- Données privées : les dossiers restent sur le PC ; à-faire en domaine « perso », `--commun non` ; aucun souvenir
  ne porte une adresse, un montant ou un nom de bailleur.
- Le cerveau prépare, l'utilisateur envoie. Une date limite passée se dit telle quelle, avec ce qu'elle coûte.
- Pas un conseil juridique : l'ADIL du département renseigne gratuitement.
