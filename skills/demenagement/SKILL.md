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

Écrite pour le cerveau. Outil : `scripts/demenagement.py` (bibliothèque standard, aucun réseau). Les tâches et leurs
délais viennent de `references/demarches.json` ; **les dates sont calculées par le script, jamais de tête**.

## À savoir (service-public.gouv.fr, lu le 03/12/2026)
- **Préavis du locataire, logement vide** : 3 mois ; 1 mois en zone tendue ou quand on obtient un logement social, à
  condition de l'écrire dans la lettre de congé, avec le justificatif demandé (fiche F1168).
- **Dépôt de garantie** : rendu sous 1 mois au plus quand l'état des lieux de sortie est conforme à celui d'entrée
  (F31269).
- **Assurance habitation** : obligatoire pour un locataire (risques locatifs, F31300).
- **Carte grise** : 1 mois pour changer l'adresse du certificat d'immatriculation (F12118).
- **Adresse** : le service « Je change de coordonnées » prévient plus de 30 organismes en une démarche (A18901).
- **Entreprise individuelle** : la nouvelle adresse se déclare sur le guichet des formalités des entreprises
  (entreprendre.service-public.gouv.fr, F36250).
- **Prime de déménagement** : au moins 3 enfants à charge, demande dans les 6 mois (F2008).

Une tâche dont la colonne `lu` est vide n'a pas été vérifiée sur une source officielle : c'est un usage, ou une
démarche à relire avant de s'y fier. Le dire à l'utilisateur quand il s'appuie dessus.

## Méthode
1. **La situation**, en une fois : date du déménagement ; date des clés du nouveau logement et de la remise des
   anciennes ; locataire, propriétaire ou premier logement, au départ et à l'arrivée ; logement quitté vide ou meublé,
   en zone tendue ou non ; logement social à l'arrivée ; même ville ou autre région ; véhicule ; activité domiciliée
   chez soi ; enfants (combien) ; animaux ; combien d'adultes ; déménageurs ou utilitaire. Ne rien supposer : une
   réponse qui manque se demande.
2. **Le dossier** : un dossier du déménagement dans les documents de l'utilisateur, hors de `~/.claude`.
3. **Le plan** : `python scripts/demenagement.py plan <dossier> --date 15/03/2027 --cles-entree 12/03 --zone-tendue
   --vehicule --personnes 2 …` → `plan.csv` et le plan à l'écran : date limite passée, à faire tout de suite, puis la
   suite par date. À moins d'un mois du départ, presque tout sort « tout de suite » : commencer par ce qui a une date
   limite, puis internet et l'énergie.
4. **Ce qui est déjà fait** : `python scripts/demenagement.py fait <dossier> conge-1-mois bail` (date du jour, ou
   `--le 20/11`). Le demander avant de poser les à-faire.
5. **Les à-faire du cerveau** : d'abord le projet (`brain proj add "<dossier>"`, qui donne son identifiant), puis
   `python scripts/demenagement.py a-faire <dossier> --projet <identifiant>` montre les commandes `brain add -t todo
   --due …`. **Rien n'est posé avant le « oui » de l'utilisateur.** Après les avoir lancées : `a-faire <dossier>
   --poses`.
6. **Quand quelque chose change** (date, situation, tâche faite) : relancer `plan` avec la seule option qui change,
   puis `a-faire` : il ne propose que les à-faire à déplacer, à terminer ou à retirer. Jamais de doublon.
7. **Au fil des jours** : `brain todo -p <identifiant>` montre ce qui reste, les retards d'abord.

## Règles
- Données privées : le dossier reste sur le PC ; les à-faire sont en domaine « perso », `--commun non` ; aucun
  souvenir ne porte une adresse, un montant ou un nom de bailleur.
- Le cerveau prépare, l'utilisateur envoie : aucune lettre, résiliation, souscription ou demande d'aide ne part sans
  lui.
- Une date limite passée se dit telle quelle, avec ce qu'elle coûte, sans rassurer à tort.
- Ce n'est pas un conseil juridique : en cas de désaccord avec un bailleur, l'ADIL du département renseigne
  gratuitement.
