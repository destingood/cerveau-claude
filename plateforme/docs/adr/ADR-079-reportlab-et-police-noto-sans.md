# ADR-079 — Rendu PDF des CV et lettres : ReportLab et la police Noto Sans (OFL)

- Statut : proposé (choix du plan de l'étape 12, PR1, validé par l'utilisateur le 2026-12-02)
- Date : 2026-12-02
- Phase : plan du cerveau, Bloc C, étape 12 « Emploi & CV », PR1

## Contexte
Le pack Emploi & CV (ADR-078) écrit deux CV depuis les mêmes données — une version lisible par les
logiciels de tri (ATS), une version designée — et une lettre, en local, sans réseau. R14 : licence
vérifiée et listée. Le texte doit s'extraire tel quel (accents, espaces fines insécables de la
typographie française), sinon un logiciel de tri lit mal le CV. Faits relevés le 2026-12-02 :
- ReportLab 5.1.2 (PyPI, publiée le 2026-11-25), licence BSD (classifieur et `LICENSE` du paquet :
  BSD à trois clauses) ; dépendances pillow et charset-normalizer, déjà au verrou. La 5.1.3 date du
  2026-12-01 : moins de 7 jours, écartée par la règle des versions (phase 2).
- pypdf 7.1.1 (2026-11-18), BSD-3-Clause, pour les tests seulement ; la 7.2.0 a moins de 7 jours.
- Noto Sans 2.004 (Google LLC), SIL Open Font License 1.1, prise dans le paquet Ubuntu 24.04
  `fonts-noto-core` 20201225-2 (le téléchargement depuis GitHub est refusé par le proxy de la
  session) ; elle couvre U+202F, les guillemets, les tirets et les accents (test).
- ReportLab coupe les lignes à U+202F (`_wsc` de `reportlab/platypus/paragraph.py`) : sans
  correction, l'espace fine disparaît ou casse la ligne.

## Options
1. **ReportLab + Noto Sans embarquée** (retenue) : bibliothèque pure Python, PDF déterministes
   (`invariant`), polices TrueType en sous-ensemble avec table ToUnicode.
2. **WeasyPrint (HTML → PDF)** : mise en page CSS agréable, mais dépendances natives (Pango, cairo)
   lourdes sous Windows, licence BSD ; rendu moins déterministe.
3. **Page HTML à imprimer** (la skill `carriere-commerciale`) : pas de PDF contrôlable par les
   tests, dépend du navigateur.
4. **Polices standard PDF (Helvetica)** : pas d'U+202F ni d'embarquement : texte mal extrait.

## Décision
- `reportlab==5.1.2` en dépendance d'exécution, `pypdf==7.1.1` en dépendance de développement
  (`uv.lock` à jour, aucune nouvelle transitive) ; licences dans `docs/licences.md`.
- Noto Sans Regular et Bold dans `core/emploi/fonts/` avec `OFL.txt` (copyright et texte de la
  licence) ; empreintes SHA-256 vérifiées par un test ; police non modifiée (nom réservé « Noto »).
- Rendu `core/emploi/render.py` : version ATS en une colonne de paragraphes, sans tableau ni image,
  coordonnées dans le corps, titres français usuels, titre, auteur et langue (`fr-FR`) dans les
  métadonnées ; version designée en deux cadres sur la première page et une couleur d'accent ;
  lettre. PDF déterministes (`invariant=1`). Le découpeur de mots de ReportLab est remplacé au
  chargement de la police par un découpeur qui garde U+00A0 et U+202F dans le mot ; un test extrait
  U+202F du PDF. Une police sans U+202F, ou un caractère qu'elle n'a pas, refuse le rendu avant
  toute écriture.

## Conséquences
- Les tests vérifient chaque champ, dans l'ordre et avec ses accents, par extraction pypdf ; ils
  échouent si ReportLab change son découpage (B374 : à revoir à chaque montée de version).
- Une URL longue se coupe dans la colonne étroite du CV designé (version ATS intacte).
- Remplaçable : le rendu est isolé dans un module ; WeasyPrint resterait possible derrière la même
  interface.
