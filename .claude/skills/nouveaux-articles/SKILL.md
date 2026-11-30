---
name: nouveaux-articles
description: Analyse les nouveaux PDF déposés dans articles/_nouveaux/ - fiche de lecture vérifiée, classement thématique, pertinence pour le projet, rangement, mise à jour des tableaux, de la bibliothèque et (si relié) de Zotero. À utiliser quand le chercheur dit « j'ai ajouté des articles », « analyse les nouveaux articles », « fais les fiches » ou « intègre la veille ».
---

Suis le workflow « analyser de nouveaux articles » de CLAUDE.md, étape par étape. Aucune étape ne se saute.

1. `py scripts/extraire_textes.py`. Les fichiers marqués [OK] sont les nouveaux. Vérifie que chaque PDF est le bon article et qu'il est **complet** (pas seulement la première page). Sinon, signale-le et n'écris pas de fiche.
2. Pour chaque nouveau texte, lis `data/textes/<nom>.txt` en entier (par morceaux s'il est long), jusqu'à la bibliographie.
3. Rédige la fiche en suivant **exactement** `modeles/fiche_modele.md` (sections, ordre, niveau de détail). Tout ce qui figure du Résumé aux Résultats vient du texte de l'article ; les chiffres clés sont obligatoires ; la section « Apport pour le projet » relie l'article au projet décrit dans `data/projet.md`.
4. Ajoute l'entrée dans `data/classement.json` : thème (parmi ceux de `config.json`), sous-thème, population, design court, variables, pertinence de 1 à 5 pour le projet.
5. Contrôle de fiabilité : `py scripts/verifier_fiches.py sorties/fiches/<fiche>.md` (le hook le fait aussi automatiquement). Corrige tout nombre signalé : valeur exacte du texte, arrondi annoncé, ou coquille des auteurs expliquée dans la fiche.
6. Ajoute les résultats clés dans `data/synthese_preuves.json` (avec `niveau_preuve`) et, si la fiche soutient ou nuance une hypothèse, dans `data/hypotheses_preuves.json`.
7. Lance `py scripts/ranger_pdf.py --appliquer`, `py scripts/synthese_excel.py`, `py scripts/construire_references.py`, `py scripts/construire_recherche.py`. Si Zotero est relié (`zotero_actif`) : `py scripts/zotero_api.py --appliquer` puis `py scripts/veille_registre.py zotero`.
8. Compte rendu au chercheur en moins de 15 lignes : les nouveaux articles avec leur thème et leur pertinence, ce qu'ils apportent au projet, et ce qu'il serait utile de lire ensuite.
