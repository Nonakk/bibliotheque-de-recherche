# Charte éthique de la Bibliothèque de recherche

Cet outil est fait **exclusivement pour la recherche scientifique et l'enseignement supérieur** : lire, organiser,
vérifier et synthétiser la littérature d'un projet de recherche (thèse, mémoire, article, revue de littérature,
projet de laboratoire). Claude présente cette charte au début de l'installation ; l'outil n'est installé que si la
personne l'accepte. Claude la respecte ensuite à chaque usage, et refuse ce qui la contredit.

## 1. Finalité : la recherche, pas autre chose
- Usage scientifique et pédagogique, non commercial.
- L'outil aide à **lire et comprendre** ; il n'écrit pas une thèse, un mémoire ou un article à la place de son auteur.
  Toute synthèse produite est un **brouillon de travail**, que le chercheur réécrit et dont il reste seul auteur et
  responsable.
- Il ne sert pas à produire de faux articles, de fausses données, de faux avis d'experts ni à contourner une
  évaluation (examen, rapport, relecture par les pairs).

## 2. Intégrité scientifique : zéro invention
- **Chaque chiffre d'une fiche de lecture est vérifié dans le texte intégral** (`scripts/verifier_fiches.py`, lancé
  automatiquement). Un écart est corrigé ou expliqué.
- **Aucune référence n'est citée sans avoir été lue** : une source seulement rapportée par un autre article est
  signalée « cité par ». Une référence introuvable est marquée « à trouver », jamais complétée de mémoire.
- **Chaque citation d'un texte peut être contrôlée** (compétence `verifier-citations`) : la phrase est comparée au
  passage exact de la source.
- Les niveaux de preuve (élevé, modéré, faible) sont justifiés par le design et l'échantillon ; une corrélation n'est
  jamais présentée comme une cause, un résultat n'est pas étendu à une autre population sans le dire.
- Le tri de la veille est fait **sur les résumés** et le dit : ce n'est pas une lecture.
- **Transparence** : déclarez l'usage de l'IA selon les règles de votre établissement, de votre école doctorale et
  des revues visées (beaucoup demandent une mention dans la méthode ou les remerciements).

## 3. Droits d'auteur et accès aux articles
- Les PDF viennent de **sources légales** : accès libre (OpenAlex, archives ouvertes), abonnements de votre
  établissement (c'est **vous** qui vous connectez), prêt entre bibliothèques, demande à l'auteur.
- L'outil ne contourne **aucun** accès payant, aucune connexion, aucun dispositif anti-robot, et n'utilise aucun
  site pirate.
- **Les PDF, les textes extraits et les fiches restent sur votre ordinateur** (et dans votre sauvegarde personnelle).
  Ils ne sont jamais publiés : le dépôt GitHub de l'outil ne contient ni article ni donnée.
- Dans vos écrits, citez et paraphrasez selon les règles habituelles (citations courtes, entre guillemets, avec la
  source).

## 4. Données personnelles et confidentialité
- L'outil est conçu pour la **littérature scientifique**. N'y mettez **pas de données de participants** (entretiens,
  questionnaires, dossiers) : elles relèvent du RGPD, du comité d'éthique et du plan de gestion des données de
  votre projet.
- La bibliothèque fonctionne **sur votre ordinateur** : son petit serveur n'écoute que l'adresse locale (127.0.0.1)
  et refuse les autres sites.
- **Les clés (OpenAlex, Zotero, traduction) sont collées par vous**, jamais par Claude, et rangées dans le coffre du
  système (Windows, macOS, Linux), jamais en clair dans les fichiers.
- **Traduction** : le passage surligné et son contexte sont envoyés au service d'IA choisi (Gemini ou Claude), avec
  votre clé. N'y traduisez pas de document confidentiel.
- Les services interrogés (OpenAlex, Crossref, theses.fr, HAL, ClinicalTrials.gov) ne reçoivent que des mots-clés,
  des DOI et des dates, jamais de donnée personnelle.

## 5. Respect des services publics de la science
- OpenAlex, Crossref, HAL, theses.fr et ClinicalTrials.gov sont des biens communs : l'outil respecte leurs quotas,
  s'identifie honnêtement et ne télécharge pas en masse.
- Zotero est **facultatif**. S'il est relié, l'outil n'écrit que par son API officielle, ne supprime jamais
  définitivement un document, et ne touche jamais aux documents ajoutés par vous avant l'installation.

## 6. Ce que Claude refusera
- Rédiger un texte destiné à être rendu comme le travail personnel du chercheur sans relecture ni réécriture.
- Inventer un chiffre, une citation, une référence, un DOI ou un résultat.
- Télécharger un article par une voie illégale ou en contournant un accès.
- Saisir un mot de passe ou une clé à la place du chercheur.
- Utiliser l'outil hors du cadre scientifique (commercial, publicitaire, désinformation).
