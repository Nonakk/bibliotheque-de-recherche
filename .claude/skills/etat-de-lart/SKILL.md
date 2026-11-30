---
name: etat-de-lart
description: Rédige une section d'état de l'art ou de revue de littérature à partir des fiches de lecture vérifiées, en suivant le plan du projet, puis la fait passer au vérificateur de citations. À utiliser quand le chercheur demande une synthèse, un état de l'art, une partie théorique, « qu'est-ce qu'on sait sur… » ou une comparaison entre articles.
---

# Rédaction d'état de l'art — règles

## Avant d'écrire
1. **Le plan** : pars du plan argumentatif `sorties/syntheses/plan_argumentatif_etat_de_lart.md` s'il existe (affirmation à défendre, fiches, force de la preuve et manque préparé pour chaque sous-partie, dans le découpage du projet `data/projet.md`). S'il n'existe pas, propose-le d'abord au chercheur et fais-le valider. Pour relier chaque manque à une hypothèse du projet, appuie-toi sur `data/hypotheses_preuves.json`. Quand de nouvelles fiches sont ajoutées, mets ces fichiers à jour.
2. **Les sources utilisables** : uniquement les fiches de `sorties/fiches/`, le classeur `Tableaux de synthèse/Synthese_preuves_et_echelles.xlsx` (« Synthèse des preuves », « Carte des manques ») et les textes intégraux de `data/textes*/`.
3. **Inventaire préalable** : pour la section demandée, compte les fiches disponibles et dis au chercheur, avant de rédiger, quelles parties seront solides et lesquelles manquent de sources (onglet « Couverture du corpus »).

## En écrivant
- **Une affirmation = une source vérifiée.** Chaque phrase factuelle porte une citation APA 7 (Auteur, année) qui renvoie à une fiche existante.
- **Les chiffres viennent des fiches**, au caractère près, avec le type d'effet (r, β, d, g, OR…) et la population : « chez des étudiants belges (Auteur, année) », jamais « chez les gens ».
- **Pas de généralisation abusive** : un résultat obtenu sur une population ne vaut pas pour une autre sans nuance. Écris explicitement ce qui reste à tester : c'est souvent l'apport du projet.
- **Corrélation n'est pas causalité** : respecter le design (transversal, longitudinal, expérimental).
- **Signaler les débats** et les résultats contradictoires au lieu de choisir.
- **Les manques** : terminer chaque sous-partie par ce qui reste inconnu (onglet « Carte des manques »).
- **Trous de sources** : là où une affirmation serait utile mais sans fiche, écrire `[SOURCE À TROUVER : …]` et l'ajouter à une liste en fin de document. Ne jamais citer de mémoire un article non lu, même célèbre : le marquer `[À LIRE : …]`. Un article seulement rapporté dans une fiche est une source secondaire : écrire « cité par ».
- **Style** : langue académique claire, phrases courtes. C'est un brouillon que le chercheur réécrira : c'est lui l'auteur.

## Après avoir écrit
1. Écris le brouillon dans `sorties/syntheses/<section>_<date>.md`, avec une bibliographie APA 7 construite à partir des références APA des fiches (`py scripts/bibliographie_document.py` peut la produire).
2. **Passe-le au vérificateur** (compétence `verifier-citations`) : script, puis contrôle de fond. Corrige jusqu'à ce qu'il n'y ait plus aucun ❌ ni ⚠️ non signalé.
3. Résume au chercheur en moins de 10 lignes : ce qui est solide, ce qui manque, les sources à lire en priorité.
