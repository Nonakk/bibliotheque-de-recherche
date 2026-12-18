# 📚 Bibliothèque de recherche — votre assistant de littérature scientifique avec Claude

Une bibliothèque de recherche **personnelle, locale et vérifiée**, pour une thèse, un mémoire, une revue de
littérature ou un projet de laboratoire. Elle s'installe **en discutant avec Claude** : vous répondez à ses questions
sur votre projet, il configure tout pour vous. Aucune compétence en programmation n'est nécessaire.

> **Usage exclusivement scientifique.** Lisez la [charte éthique](ETHIQUE.md) : zéro invention, chaque chiffre vérifié
> dans le texte, articles obtenus légalement, vos PDF et vos notes restent sur votre ordinateur.

## Ce que fait l'outil

| | |
|---|---|
| 📝 **Fiches de lecture vérifiées** | Claude lit chaque PDF en entier et rédige une fiche structurée : question, méthode, résultats chiffrés, apport pour **votre** projet. Chaque nombre est contrôlé automatiquement dans le texte intégral. |
| 🔎 **Recherche dans toute la bibliothèque** | Dans les fiches et dans le texte intégral des PDF, page par page, dans votre langue et en anglais. Une page web locale, qui marche hors ligne. |
| 📕 **Liseuse PDF + traduction** | Les PDF s'ouvrent dans la bibliothèque. Surlignez un passage : traduction tenant compte du contexte et du vocabulaire de votre discipline (Gemini ou Claude, avec votre clé). |
| 📚 **Références, Graphiques, Explorer** | Toutes les bibliographies de vos articles. Les auteurs les plus cités, une chronologie, les classiques que vous n'avez pas, sur des graphiques à axes réglables, dans l'esprit de Research Rabbit. |
| 📡 **Veille mensuelle + bibliothèque annexe** | OpenAlex, thèses, archives ouvertes (HAL), essais enregistrés, rapports, et une découverte dans le réseau de citations de votre bibliothèque. Les articles retenus attendent votre décision dans une bibliothèque annexe : un clic droit pour les ajouter ou les écarter. |
| 📖 **Suivi de lecture** | « Lu », « Wishlist », « Mes 3 lignes » sur chaque article, avec un bilan mensuel. Surlignage des fiches de lecture (8 couleurs, une note par surlignage) et cadre « Mes notes de lecture » (ce qui me marque, à vérifier en lisant), recopiés dans Zotero s'il est relié. |
| 📋 **Tableaux de synthèse** | Synthèse des preuves avec niveau de preuve, carte des manques, hypothèses ↔ preuves, couverture de vos publics, catalogue des échelles et calcul de puissance interactif, dans la bibliothèque et en Excel. |
| ✅ **Vérification** | Contrôle de chaque citation d'un texte contre la source, contrôle APA (Crossref), rétractations et corrections, bibliographie d'un document en un clic (.ris, .bib). |
| 🗂️ **Zotero (facultatif)** | Notes de fiche, PDF liés, marqueurs colorés « Lu » et « Wishlist » (touches 1 et 2), « Mes 3 lignes » synchronisées, collection « Veille », rapport de doublons. **Sans Zotero**, tout fonctionne et les références s'exportent en .ris et .bib. |
| 💾 **Sauvegarde automatique** | Chaque jour, vers le dossier de votre choix (Google Drive, OneDrive, Dropbox, disque externe…). |

## Installation (30 à 45 minutes)

1. **Prérequis** :
   - [Claude Code](https://claude.com/claude-code) (application de bureau Claude, onglet Code, ou terminal) ;
   - [Python 3.10+](https://www.python.org/downloads/) (sous Windows, cochez « Add python.exe to PATH ») ;
   - facultatif : [Zotero 7](https://www.zotero.org/).
2. Téléchargez ce dépôt : bouton vert **Code › Download ZIP**, puis décompressez-le où vous voulez (par exemple
   dans Documents).
3. Ouvrez ce dossier dans Claude Code et écrivez : **« installe ma bibliothèque »**.
4. Répondez aux questions. Claude vous demandera :
   - votre projet (discipline, sujet, questions, publics, méthodes) ;
   - vos thèmes de classement et vos mots-clés de veille ;
   - si vous voulez relier Zotero ;
   - où sauvegarder.

   Vous collerez vous-même vos clés (OpenAlex, Zotero), jamais Claude.
5. Déposez vos PDF dans `articles/_nouveaux/` et dites : **« j'ai ajouté des articles »**.

Le détail de la procédure suivie par Claude est dans [INSTALLATION.md](INSTALLATION.md).

## Au quotidien

| Vous dites à Claude… | Il… |
|---|---|
| « j'ai ajouté des articles » | rédige et vérifie les fiches, classe, range, met à jour la bibliothèque, les tableaux et Zotero |
| « fais la veille » | cherche les nouveautés, trie, remplit la bibliothèque annexe |
| « intègre la veille » | traite les articles que vous avez ajoutés depuis la vue Veille, avec toutes les vérifications |
| « fais-moi un état de l'art sur … » | rédige un brouillon sourcé, puis le fait passer au vérificateur de citations |
| « vérifie mes citations dans … » | compare chaque phrase citée au passage exact de la source |
| « quelles études parlent de … ? » | répond avec les passages exacts, les pages et les références |

Pour ouvrir la page, double-cliquez sur **Ouvrir ma bibliothèque** (Windows) ou sur **Ouvrir ma bibliothèque (Mac)**
(Mac ; au premier lancement, clic droit › Ouvrir si macOS le demande). Sous Linux : `sh ./ouvrir_bibliotheque.sh`.

## Confidentialité
- Tout tourne sur votre ordinateur. Le serveur local n'écoute que 127.0.0.1.
- Les clés sont dans le coffre du système, jamais dans les fichiers.
- Ce dépôt ne contient aucun article ni aucune donnée : vos PDF, fiches et notes sont exclus par `.gitignore`.
- Les services en ligne interrogés (OpenAlex, Crossref, HAL, theses.fr, ClinicalTrials.gov) ne reçoivent que des
  mots-clés, des DOI et des dates.

## Structure

```
CLAUDE.md            règles de l'agent (lues par Claude à chaque séance)
INSTALLATION.md      installation guidée (le « méga-prompt »)
ETHIQUE.md           charte d'usage scientifique
config.exemple.json  modèle des réglages (config.json est créé à l'installation)
modeles/             modèle de fiche de lecture
scripts/             tous les outils (Python) + la page de la bibliothèque + bibliothèques JS (vendor/)
.claude/skills/      compétences : nouveaux-articles, veille, chercher, etat-de-lart, verifier-citations
articles/_nouveaux/  dépôt des PDF
```

## Crédits
Conçu par **Lucas Caron**, doctorant en psychologie sociale, avec Claude (Anthropic), à partir de son outil de thèse.
Bibliothèques tierces : voir [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
