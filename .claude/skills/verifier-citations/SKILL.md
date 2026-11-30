---
name: verifier-citations
description: Vérifie toutes les citations d'un texte du chercheur (projet, chapitre, article, diaporama) - existence de la référence, exactitude APA, DOI, et surtout que chaque affirmation est réellement soutenue par la source citée. À utiliser quand le chercheur dit « vérifie mes citations », « relis les références », « est-ce que c'est bien sourcé ».
---

# Vérificateur de citations — règles strictes

Objectif : **zéro erreur**. Mieux vaut dire « je ne peux pas vérifier » que valider à tort.

## Étape 1 — Contrôle mécanique (script)
`py scripts/verifier_citations.py "<chemin du document>"` produit `sorties/verifications/verif_<nom>.md`. Il signale :
- les citations absentes de la bibliographie, et les références jamais citées ;
- les DOI introuvables et les écarts avec Crossref (année, premier auteur, titre) ;
- la source disponible pour vérifier le fond : fiche, Zotero, ou rien.

Relis toi-même le repérage : le script peut manquer des citations (format inhabituel, citation entre parenthèses multiples) ou en inventer (dates qui ne sont pas des citations). Corrige la liste à la main avant l'étape 2.

## Étape 2 — Contrôle de fond : une citation à la fois
Pour CHAQUE phrase qui contient une citation :
1. **Isole l'affirmation exacte** attribuée à la source (chiffre, sens d'un effet, population, conclusion).
2. **Ouvre la source** dans cet ordre : texte intégral (`data/textes/`, `data/textes_refs/`), sinon la fiche (`sorties/fiches/`). Un résumé OpenAlex ou Crossref ne suffit JAMAIS à valider une affirmation précise.
3. **Trouve le passage** qui soutient l'affirmation (avec grep) et recopie-le mot pour mot, avec la page ou la section si possible.
4. **Classe** la citation :
   - ✅ **Soutenue** : le passage dit bien la même chose (même sens, même chiffre, même population).
   - ⚠️ **Partiellement soutenue** : la source dit quelque chose de proche, mais l'affirmation généralise, extrapole (par exemple à une autre population que celle de l'étude), arrondit, inverse la causalité, ou présente une corrélation comme un effet causal.
   - ❌ **Non soutenue ou contredite** : la source ne dit pas cela, ou dit l'inverse.
   - ❓ **Invérifiable** : texte intégral et fiche indisponibles. Indique quoi récupérer.
   - 🔁 **Source secondaire** : l'affirmation vient d'un article qui cite un autre auteur. Signale qu'il faut citer la source primaire ou écrire « cité par ».
5. Pour ⚠️ et ❌, **propose une reformulation exacte**, fidèle au passage, ou une meilleure source parmi les fiches existantes.

## Étape 3 — Contrôle APA 7
Pour chaque référence : auteurs (jusqu'à 20, puis « … » et le dernier), année, titre (en minuscules sauf la première lettre et les noms propres), revue en italique, volume en italique, numéro, pages ou numéro d'article, DOI sous la forme https://doi.org/…
Ne corrige un élément que s'il est confirmé par Crossref ou par le PDF. Sinon, écris « à vérifier ».

## Règles absolues
- **Ne jamais valider de mémoire.** Chaque ✅ doit avoir un passage recopié de la source.
- **Ne jamais inventer** un passage, un numéro de page, un DOI, un volume ou un chiffre.
- **Un chiffre se vérifie au caractère près** (attention aux signes moins perdus dans les PDF).
- **Population et design comptent** : un résultat obtenu sur une population ne soutient pas, sans nuance, une affirmation sur une autre.
- Si deux sources se contredisent, signale-le au lieu de choisir.
- Ne modifie jamais le document du chercheur : produis un rapport et des propositions.

## Rapport final
Écris `sorties/verifications/rapport_<nom>.md` avec :
1. Un bilan chiffré (nombre de ✅, ⚠️, ❌, ❓, 🔁).
2. Les problèmes à corriger en priorité (❌ puis ⚠️), chacun avec la phrase d'origine, le passage de la source et la reformulation proposée.
3. La liste des sources à récupérer pour les ❓.
4. Les corrections APA.
