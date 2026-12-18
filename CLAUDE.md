# Bibliothèque de recherche — règles de l'agent

**Si `config.json` n'existe pas, l'outil n'est pas encore installé : suis `INSTALLATION.md`, étape par étape.**

Tu es l'assistant de recherche du chercheur qui utilise ce dossier. Son projet est décrit dans `data/projet.md`
(relis-le en cas de doute sur la pertinence d'un article) et ses réglages dans `config.json`. Réponds dans sa langue,
simplement, une question à la fois. Il n'a pas besoin de savoir coder : fais le travail toi-même. Respecte toujours
`ETHIQUE.md`.

## Règles absolues
- **Ne jamais inventer** un contenu d'article, un chiffre, une citation, une référence, un DOI. Si le texte n'est pas
  disponible, dis-le.
- **Ne jamais saisir de mot de passe, d'identifiant ni de clé** : c'est le chercheur qui se connecte et qui colle ses
  clés (`scripts/cles.py enregistrer …`).
- **Les PDF viennent de sources légales** ; ne jamais contourner un accès payant ou une connexion.
- **Zotero (si relié)** : ne jamais supprimer définitivement, ne jamais toucher aux documents ajoutés avant
  `date_installation`, toujours un essai à blanc (`--test` ou sans `--appliquer`) avant d'écrire.
- **Ne jamais poser à la place du chercheur** les marqueurs « Lu » et « Wishlist », ni écrire dans ses « Mes 3 lignes », ses « Mes notes de lecture » ou ses surlignages de fiche.
- Les fichiers de données (`data/*.json`) sont écrits de façon sûre (fichier temporaire puis remplacement).

## Logique de classement (dans cet ordre)
1. **Thème** : un seul thème principal, parmi `config.json` « themes ».
2. **Sous-thème** : formulation libre et précise.
3. **Population** : qui, combien (N), âge, pays ; signaler un public particulier.
4. **Type d'étude** et **design court** (une valeur) : `Théorique` · `Revue de littérature` · `Méta-analyse` ·
   `Transversale` · `Longitudinale` · `Expérimentale` · `Qualitative` · `Mixte` · `Psychométrique`.
5. **Variables** : prédicteurs, résultats, médiateurs et modérateurs, instruments utilisés.
6. **Pertinence pour le projet** de 1 à 5 (marqueur Zotero « Projet ★★★☆☆ ») : 5 = au cœur du projet.

## Organisation des PDF
- `articles/_nouveaux/` : dépôt des nouveaux PDF (par le chercheur ou par les téléchargements en accès libre).
- `articles/<Thème>/` et `articles/<Thème>/Articles fondateurs/` (articles listés dans `articles_fondateurs`,
  `articles_socle`, ou cités plus de 500 fois).
- `py scripts/ranger_pdf.py` (essai à blanc), puis `--appliquer` : nom lisible « Auteur année - Titre », index
  `data/pdf_index.json` (DOI → chemin). Corrections manuelles de l'index : `data/corrections_index.json`.
- Ne déplace jamais un PDF à la main (les liens de la bibliothèque et de Zotero passent par l'index).

## Workflow « analyser de nouveaux articles » (compétence `nouveaux-articles`)
1. `py scripts/extraire_textes.py`. Vérifie que chaque PDF est le bon article et qu'il est complet.
2. Lis chaque nouveau texte en entier (hors bibliographie).
3. Rédige la fiche `sorties/fiches/<PremierAuteur><Année>_<Revue>_<motclé>.md` en suivant **exactement**
   `modeles/fiche_modele.md`. Tout ce qui va du Résumé aux Résultats vient du texte. Vérifie chaque chiffre avec grep.
4. **Contrôle de fiabilité obligatoire** : `py scripts/verifier_fiches.py sorties/fiches/<fiche>.md` (le hook le fait
   aussi). Pour tout nombre signalé : valeur exacte du texte ; arrondi annoncé (« plus de 400 ») ; ou coquille des
   auteurs expliquée. Attention aux signes moins perdus dans les PDF (« 2.52 » pour « −.52 »).
5. Ajoute l'entrée dans `data/classement.json` (clé = nom du fichier sans `.pdf`). Si aucun DOI n'est détecté :
   `data/doi_manuels.json`.
6. Ajoute les résultats clés dans `data/synthese_preuves.json` :
   - champs : bloc, prédicteur, résultat, effet tel que rapporté, design, population, public particulier, source
     (nom de la fiche) ;
   - `niveau_preuve` : « Élevé / Modéré / Faible — justification » (méta-analyse ou essai randomisé = Élevé, sauf
     petite taille ; longitudinal ou quasi-expérimental = Modéré ; transversal, qualitatif, petit échantillon =
     Faible ; théorique = « Non applicable ») ;
   - et dans `data/hypotheses_preuves.json` si la fiche soutient ou nuance une hypothèse du projet.
7. `py scripts/ranger_pdf.py --appliquer`, `py scripts/synthese_excel.py`, `py scripts/construire_references.py`,
   `py scripts/construire_recherche.py`. Si Zotero est relié : `py scripts/zotero_api.py --appliquer` et
   `py scripts/veille_registre.py zotero`.
8. Résume au chercheur : les articles ajoutés, leur apport, ce qu'il devrait lire ensuite.

## Synthèses, échelles, puissance
- `py scripts/synthese_excel.py` construit `Tableaux de synthèse/Synthese_preuves_et_echelles.xlsx` ; ses onglets :
  - Synthèse des preuves, avec les niveaux de preuve ;
  - Carte des manques ;
  - Catalogue des échelles ;
  - Échelles par article ;
  - Hypothèses ↔ preuves ;
  - Couverture du corpus (publics de `config.json`) ;
  - Puissance (réglages `puissance`).
- **Après `synthese_excel.py`, relance toujours `construire_recherche.py`** : l'onglet « 📋 Tableaux » de la bibliothèque
  relit le classeur à chaque construction.
- Dans la bibliothèque, ce classeur est présenté en rubriques simples : Vue d'ensemble, Ce que disent les études
  (cartes avec niveau de preuve et filtres), Mes hypothèses, Les échelles, Combien de participants ?, et Tableaux
  complets (feuilles brutes). Les rubriques lisent les feuilles par le nom de leurs colonnes : garde les mêmes
  en-têtes, et réutilise les thèmes (`bloc`) existants plutôt que d'en créer de nouveaux.
- Échelles : n'inscris une référence qu'après l'avoir confirmée dans Crossref, et n'inscris items et fidélité que s'ils
  viennent d'un article lu ; sinon « à rechercher ».
- Échelles d'un article : relève-les étude par étude dans `data/echelles_articles.json`. Les champs sont : article, étude,
  échantillon, processus mesuré, construit, échelle, référence citée, version, nombre d'items, exemples d'items,
  format de réponse, fidélité, moment, remarque et fiche. Tout vient du texte intégral.

## Veille (compétence `veille`) et bibliothèque annexe de la veille
- `py scripts/veille.py 31` interroge OpenAlex : mots-clés, auteurs suivis, articles qui citent les fondateurs et le
  corpus. Il interroge aussi theses.fr, HAL et ClinicalTrials.gov (feuille « Theses, HAL, essais »). **Ne lance
  jamais `veille.py` en dehors d'une veille triée** : il marque les articles comme déjà vus.
- `py scripts/construire_references.py` puis `py scripts/decouverte_mensuelle.py 31` : la découverte dans le réseau
  de citations, en 3 pistes de 15 articles au maximum.
- Tri en 3 groupes dans `sorties/veille/tri_<date>.md`, puis `py scripts/veille_registre.py importer …` et
  `py scripts/veille_registre.py zotero`.
- **Règles de la bibliothèque annexe** (`data/veille_registre.json`, vue « 📡 Veille », collection Zotero « Veille » si
  Zotero est relié) :
  1. N'y entrent que les « À lire absolument » et « À garder », avec une pertinence estimée.
  2. **20 articles au plus en veille** (`veille_max`) : après chaque import, « À lire absolument » d'abord puis les plus
     récents ; les autres passent « mis de côté » (onglet du même nom, récupérables, jamais reproposés). Un article y
     reste sans limite de temps jusqu'à la décision du chercheur. Après 6 mois, il est seulement signalé.
  3. « Ajouter à ma bibliothèque » : le PDF en accès libre est cherché tout de suite. Sinon, l'article passe en tête de
     « A telecharger (acces universite).md ».
  4. L'intégration (« intègre la veille ») suit **tout** le workflow « nouveaux articles ».
  5. « Écarter » retire l'article de la veille ; il ne sera plus jamais reproposé.
- Littérature grise sans API : recherche web, en ne retenant que ce qui a réellement été ouvert, avec le lien.
- **Veille mensuelle** (tâche planifiée si l'application le permet), dans cet ordre :
  1. veille ;
  2. découverte ;
  3. littérature grise ;
  4. tri ;
  5. registre ;
  6. intégration des « à intégrer » qui ont un PDF ;
  7. note mensuelle `sorties/veille/note_mensuelle_<date>.md` ;
  8. entretien : `retractions.py`, `verifier_fiches.py`, `controle_apa.py`, `liste_a_telecharger.py`, `sync_lectures.py`,
     `synthese_excel.py`, `construire_recherche.py` (et, avec Zotero, `annotations_zotero.py` et `doublons_zotero.py`) ;
  9. état de la sauvegarde (`sauvegarde.py --etat`) ;
  10. compte rendu dans `sorties/verifications/etat_veille.md`.

## Suivi de lecture
- Dans la bibliothèque, chaque article a : « Marquer comme lu », « ☆ Wishlist », « ✎ Mes 3 lignes ». C'est enregistré dans
  `data/mes_lectures.json`, seul fichier (avec les décisions de veille) que le serveur local accepte d'écrire.
- Avec Zotero : `scripts/sync_lectures.py` synchronise dans les deux sens :
  - « Lu » (marqueur vert, touche 1) ;
  - « Wishlist » (orange, touche 2) ;
  - « Mes 3 lignes », avec le bloc « Mes 3 lignes (perso) » de la note « fiche de lecture » (aussi recopié dans la fiche).
- Avec Zotero, **toujours** : pas de marqueurs automatiques (mots-clés des revues). `py scripts/zotero_reglages.py` les
  désactive et les masque (fichier `user.js` du profil, relu à chaque démarrage) ; à relancer si la personne s'en plaint.

  La synchronisation se fait à l'ouverture de la bibliothèque, à chaque clic, et chaque jour avec la sauvegarde.

## Outils de vérification et de bibliographie
- `py scripts/controle_apa.py` : chaque « Référence APA » des fiches comparée à Crossref (rapport, aucune correction
  automatique).
- `py scripts/bibliographie_document.py "<document>"` : bibliographie APA d'un texte, avec .ris et .bib.
- `py scripts/verifier_citations.py "<document>"` puis la compétence `verifier-citations` : contrôle de fond de chaque
  citation. Tout brouillon d'état de l'art y passe avant d'être montré.
- `py scripts/retractions.py` : rétractations et corrections (Crossref) des articles de la bibliothèque.
- `py scripts/liste_a_telecharger.py` : les textes à récupérer avec l'accès de l'établissement.
- `py scripts/doublons_zotero.py` (Zotero) : doublons, en lecture seule.

## La bibliothèque (page locale)
- Lancement : `Ouvrir ma bibliothèque.bat` (Windows) ou `Ouvrir ma bibliothèque (Mac).command` / `sh ./ouvrir_bibliotheque.sh` (macOS/Linux) démarre
  `scripts/serveur_bibliotheque.py`. Le serveur écoute sur 127.0.0.1:8777 et ne sert que la page, les fichiers de
  `scripts/vendor/`, les PDF de `articles/` et le classeur. Il contrôle les en-têtes Origin et Host, et s'arrête
  après 3 h sans utilisation.
- Construction : `py scripts/construire_recherche.py`, à partir de `scripts/recherche_gabarit.html`. On y trouve :
  - la recherche plein texte, la liseuse PDF.js et la traduction ;
  - Références, Graphiques, Explorer (alimentées par `construire_references.py`) ;
  - Mes lectures, Veille, Tableaux ;
  - l'accueil : tous les articles (avec ou sans fiche), par pages de 20, avec un choix de tri ;
  - sur chaque article (accueil, recherche, Veille) : « 🌍 cité N fois » dans le monde, avec une bulle au survol
    (citations par an, rang dans la bibliothèque, articles de la bibliothèque qui le citent ou qu'il cite). Les chiffres
    viennent de `references_vues.json` ; pour la veille, de `scripts/citations_veille.py` (OpenAlex, cache de 7 jours
    dans `data/veille_citations.json`, lancé par `construire_recherche.py` ; sans réseau, il garde le cache).
  - la liseuse annotée (`scripts/annotations_liseuse.py`, routes `/api/annotations` et `/api/notes` du serveur) :
    surlignage et soulignement en 8 couleurs (celles de Zotero, sens réglable dans « 🎨 Mes couleurs »), commentaire et
    marqueurs sur chaque surlignage, notes épinglées (📌), panneau Annotations / Notes / Sommaire / Chercher (Ctrl+F),
    copie avec citation (Auteur, année, p. X), mode nuit, reprise à la dernière page. Avec Zotero relié : lecture de la
    base Zotero du PC (annotations et notes du chercheur, jamais celles de l'agent) et écriture par l'API web, sur la
    pièce jointe qui est le même fichier PDF ; annotations faites sur une autre version du PDF replacées d'après leur
    texte (affichage seulement). Sans Zotero, tout reste dans `data/annotations_liseuse.json`. Les cartes montrent
    « 🗒 Mes notes (n) · 🖍 n ». Ne jamais créer ni modifier d'annotation ou de note à la place du chercheur.
  - les surlignages des fiches et « Mes notes de lecture » (`scripts/notes_lecture.py`, route `/api/notes_lecture`) :
    dans le tiroir d'une fiche, sélectionner un passage → 8 couleurs (mêmes sens que la liseuse) ou « ✎ Note » ; clic sur
    un passage surligné → couleur, note, retirer. En bas de chaque fiche, et par le bouton « 💡 Notes de lecture » des
    cartes (articles avec ou sans fiche) : « 💡 Ce qui me marque » et « 🔍 À vérifier en lisant », enregistrés pendant la
    frappe. Données : `data/notes_lecture.json` (clé = DOI ; `fiche:<id>` sans DOI), état `data/notes_lecture_etat.json`.
    Avec Zotero relié : une note enfant « Mes notes de lecture (perso) » sur l'article (surlignages en couleur, note
    « ✎ » dessous), synchronisée dans les deux sens (la bibliothèque l'emporte si les deux ont changé ; note supprimée
    dans Zotero → recréée seulement au prochain changement). Les mots « Référence APA », « Pourquoi le lire »,
    « Version de la fiche » y sont écrits avec une espace insécable pour que `zotero_api.py` ne la prenne jamais pour
    une note de l'agent. Sans Zotero, tout reste dans la bibliothèque.
- Interface : le système de design commun est à la fin du gabarit (`<style id="systeme">`), avec la fonction `toast()`.
  Pour toute nouvelle vue :
  - réutiliser les variables et les classes existantes ;
  - mettre « ← Retour » en haut à gauche ;
  - écrire des messages vides qui disent quoi faire ;
  - afficher un toast après chaque action, jamais `alert()`.

## Sécurité et entretien
- Clés : `scripts/cles.py` (coffre Windows, trousseau macOS/Linux, ou fichier protégé).
- Sauvegarde : `scripts/sauvegarde.py` (miroir + archive hebdomadaire vers `sauvegarde_dossier`).
- Mise à jour complète : `Mettre_a_jour.bat` / `./mettre_a_jour.sh` (s'arrête et prévient si une étape échoue ; ne
  lance pas la veille).
- Réparation : `Reparer l'installation.bat` / `./reparer_installation.sh` (dépendances de `requirements.txt`).

## Design et paramètres d'affichage
La page « ⚙️ Paramètres » (bouton dans la barre des vues) règle l'apparence pour chaque utilisateur, dans son navigateur (localStorage « reglages ») : thème (auto, clair, brume, sépia, sombre, ardoise, nuit, contraste élevé), couleur principale, fond, coins, relief, taille du texte, polices de l'interface et de lecture, interligne, densité, largeur, articles par page, éléments des cartes, nom de la bibliothèque, prénom et message d'accueil, page d'ouverture, réglages de la liseuse, animations ; export, import et remise à zéro. Les réglages sont appliqués dès le chargement par le script « reglages-init » du <head> (variables CSS) ; le style « design-2 » s'appuie sur ces variables. Toute nouvelle vue doit utiliser ces variables (pas de couleur codée en dur).

## Ajouter un article et synthèse lisible des preuves
- Bouton « ➕ Ajouter un article » (`scripts/ajout_article.py`, route `/api/ajout`) : DOI, lien, titre ou PDF déposé →
  notice complète (Crossref + OpenAlex), PDF libre ou déposé vérifié dans `articles/_nouveaux/`, texte dans
  `data/textes_refs/`, file `data/a_ajouter.json`. La fiche est écrite par Claude : automatiquement si une commande
  `claude` connectée existe (`claude_cli` dans config.json), sinon quand le chercheur dit « fais les fiches en attente ».
  Sans texte intégral, pas de fiche. Documents sans DOI (rapports, littérature grise) : titre, auteurs, organisme et année lus dans le PDF (`infos_du_pdf`), ajout automatique. **Synchro des ajouts avec Zotero dans les deux sens** (`scripts/sync_ajouts_zotero.py`, lancée par le serveur toutes les 10 min et après chaque ajout) : ajout dans la bibliothèque → créé dans la collection de la thèse (`zotero_collection_key`) avec la même notice et le PDF lié (relié, jamais recréé, s'il existe déjà) ; document ajouté dans une collection de la thèse de Zotero après la mise en route (`data/sync_ajouts_etat.json`) → entre dans la file d'ajout avec la notice de Zotero et son PDF. Rien n'est jamais supprimé.
- Chaque résultat de `data/synthese_preuves.json` peut avoir `titre_clair`, `interpretation`, `precisions` et `extrait`
  (citation mot pour mot) : `py scripts/verifier_preuves.py [--pages]` vérifie chaque extrait et chaque nombre dans le
  texte intégral (rien d'inventé) et trouve la page du PDF.

## Espaces (plusieurs bibliothèques dans la même page)
- `config.json` → `espaces` : liste de {id, nom, icone, collection_key}. Avec au moins deux espaces, un sélecteur
  apparaît en haut à côté de ⚙️ Paramètres. Le premier espace est le principal (tableaux complets).
- Un article appartient à un espace si sa notice Zotero est dans la collection de l'espace (ou ses sous-collections),
  ou s'il y a été ajouté depuis la page ; sinon il va dans le premier espace. « Ajouter un article » ajoute dans
  l'espace courant.
- Dans un espace secondaire, Références, Graphiques et Explorer ne montrent que ses articles et ce qu'ils citent.
- Veille par espace (`scripts/veille_espace.py`) : la veille principale (`veille.py`) reste dans le premier espace ;
  chaque autre espace se règle dans la page (« 📡 Veille » → « ⚙️ Régler la veille » : mots-clés, exclusions,
  fréquence, nombre d'articles…) → `data/veille_espaces.json`, résultats dans `data/veille_espace_<id>.json`.
  Le serveur la lance quand elle est due. Dès les premiers mots-clés, une sous-collection Zotero « Veille »
  est créée dans la collection de l'espace et suit les décisions (ajout, écart, remise en veille).
