---
name: veille
description: Veille bibliographique du projet - nouveaux articles (OpenAlex), thèses, archives ouvertes et essais enregistrés, découverte dans le réseau de citations de la bibliothèque, tri en 3 groupes, bibliothèque annexe de la veille. À utiliser quand le chercheur dit « fais la veille », « quoi de neuf sur mon sujet » ou « nouveaux articles ».
---

1. `py scripts/veille.py 31` (ou le nombre de jours demandé), puis `py scripts/construire_references.py` et `py scripts/decouverte_mensuelle.py 31`.
2. Lis les titres et résumés de `sorties/veille/veille_<date>.xlsx` (les deux feuilles) et de `sorties/veille/decouverte_<date>.md`.
3. Trie-les toi-même en 3 groupes : **À lire absolument**, **À garder**, **Hors sujet**. Juge selon le projet (`data/projet.md`) : son sujet, ses questions, ses publics, ses méthodes. Justifie chaque choix en une ligne. Écris `sorties/veille/tri_<date>.md` avec des tableaux | Auteurs | Année | Titre | Revue | DOI | Provenance | Pourquoi |.
4. Fais entrer les articles retenus dans la **bibliothèque annexe de la veille** : `py scripts/veille_registre.py importer sorties/veille/tri_<date>.md`, puis `py scripts/veille_registre.py zotero` (crée et remplit la collection Zotero « Veille » si Zotero est relié). Ils y restent jusqu'à la décision du chercheur (vue « 📡 Veille » de la bibliothèque : ajouter ou écarter).
5. Résume en 10 lignes maximum : les études les plus proches du projet (design, population), les publications des auteurs suivis, et rappelle que les décisions se prennent dans la vue « 📡 Veille ».

Règles : un tri sur résumés n'est pas une lecture ; ne jamais inventer d'information absente du résumé ; ne jamais envoyer d'article dans la collection principale du projet sans fiche.
