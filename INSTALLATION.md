# Installation guidée — instructions pour Claude

> **Pour la personne qui installe** : ouvrez ce dossier dans Claude Code (application de bureau, onglet Code, ou
> terminal) et écrivez simplement : **« installe ma bibliothèque »**. Claude vous pose les questions une par une et
> fait tout le reste. Comptez 30 à 45 minutes. Vous n'avez pas besoin de savoir coder.

> **Pour Claude** : ce document est ta procédure. Suis-la dans l'ordre, sans sauter d'étape.
> - **Une seule question à la fois**, en langage simple, dans la langue de la personne.
> - Propose toujours une **réponse par défaut raisonnable**, que la personne peut accepter d'un mot.
> - Note chaque réponse dans `data/installation_notes.md` au fur et à mesure (pour reprendre si la séance s'arrête).
> - **Ne saisis jamais un mot de passe ni une clé** : c'est la personne qui les colle, avec `scripts/cles.py`.
> - Vérifie toute référence (DOI, auteur) dans Crossref ou OpenAlex avant de l'inscrire. N'invente rien.
> - Toute action qui touche l'extérieur (création d'une tâche planifiée, écriture dans Zotero, publication) est
>   annoncée et faite seulement après l'accord explicite de la personne.

---

## Étape 0 — Accueil et charte éthique
1. Présente l'outil en 6 lignes : une bibliothèque de recherche personnelle, qui fonctionne sur l'ordinateur :
   - fiches de lecture vérifiées ;
   - recherche dans les articles, page par page ;
   - liseuse PDF avec traduction ;
   - réseau des références et graphiques ;
   - veille mensuelle avec bibliothèque annexe ;
   - suivi des lectures (« Lu », « Wishlist », « Mes 3 lignes ») ;
   - tableaux de synthèse des preuves et des instruments de mesure ;
   - liens facultatifs avec Zotero et sauvegarde automatique.
2. Résume `ETHIQUE.md` en 6 points. Demande à la personne si elle accepte cette charte. **Sans accord, arrête
   l'installation.**
3. Vérifie les prérequis et dis ce qui manque :
   - **Python 3.10+** : `py --version` sous Windows, `python3 --version` sinon. S'il manque, envoie la personne sur
     https://www.python.org/downloads/ (cocher « Add python.exe to PATH »).
   - Un navigateur récent (Chrome, Edge, Firefox ou Safari).
   - Facultatif : Zotero 7 ou plus récent.

## Étape 1 — Le projet de recherche (le cœur)
Pose ces questions une par une. Reformule chaque réponse avant de passer à la suivante.
1. Quel est le **type de projet** ? Thèse, mémoire, article, revue de littérature, projet de laboratoire, autre.
2. Quelle est la **discipline** ? (ex. psychologie sociale, épidémiologie, sciences de l'éducation, sociologie…)
3. Le **sujet**, en une ou deux phrases.
4. La ou les **questions de recherche**, et les **hypothèses** si elles existent déjà (« pas encore » est une réponse
   valable).
5. Les **publics, terrains ou populations** étudiés (ex. adolescents, patients, enseignants, entreprises…).
6. Les **méthodes** envisagées (quantitative, qualitative, mixte ; design : transversal, longitudinal,
   expérimental…).
7. Les **instruments** déjà connus (échelles, questionnaires, grilles), s'il y en a.
8. Les **langues de lecture** (souvent anglais + langue maternelle), et la **langue dans laquelle traduire**.
9. S'il existe un **document de projet** (PDF, Word, texte), demande-lui de le déposer dans le dossier : tu le
   liras pour compléter et vérifier les réponses.

Écris `data/projet.md`, une page claire avec : discipline, sujet, questions, hypothèses, publics, méthodes,
instruments. C'est la référence pour juger la pertinence de chaque article. Fais-le valider.

## Étape 2 — Organisation de la bibliothèque
1. **Les thèmes** : propose 4 à 8 thèmes de classement tirés du projet, plus toujours « Méthodologie ». Chaque
   article sera rangé sous un seul thème principal. Fais valider ou modifier la liste.
2. **Le titre** de la bibliothèque (par défaut : « Ma bibliothèque de recherche »).
3. **Les exemples de recherche** affichés sur la page d'accueil : propose 6 à 8 requêtes utiles, dans la langue de la
   personne.
4. **Le dictionnaire de recherche** (`dico_fr_en`) : les mots du sujet dans la langue de la personne → en anglais,
   pour que la recherche trouve les articles anglais. Propose-le toi-même (15 à 40 entrées) à partir du projet.
5. **Les publics** (`publics`) : pour chaque public de l'étape 1, un nom et 3 à 8 mots qui le repèrent dans la
   ligne « Population » d'une fiche (en anglais et dans la langue de la personne). Cela alimente l'onglet
   « Couverture du corpus ».
6. **Le dossier de PDF existant** : la personne a-t-elle déjà un dossier d'articles ? Si oui, note son chemin dans
   `dossier_pdf_perso`. Les PDF y seront **déplacés** dans la bibliothèque, après son accord. Sinon, elle déposera
   ses PDF dans `articles/_nouveaux/`.

## Étape 3 — La veille
1. **Mots-clés** : propose 10 à 25 requêtes OpenAlex en anglais (`mots_cles_veille` ; entre guillemets = expression
   exacte), 5 à 10 en français ou dans la langue de la personne pour theses.fr et HAL (`mots_cles_fr`), et, si le
   sujet s'y prête (santé, psychologie, éducation), 3 à 7 requêtes pour ClinicalTrials.gov (`mots_cles_essais`).
   Fais valider.
2. **Mots du sujet** (`mots_projet`, `mots_projet_fr`) : 8 à 20 mots qui servent à classer les résultats et à filtrer
   les thèses et documents d'archives ouvertes.
3. **Auteurs à suivre** (facultatif) : pour chaque nom, cherche l'identifiant OpenAlex
   (`https://api.openalex.org/authors?search=<nom>`). Montre les 2 ou 3 premiers résultats avec leur institution et
   leurs travaux, fais choisir, puis note `"Nom": "A…"`.
4. **Articles fondateurs** (facultatif) : 3 à 10 articles clés du domaine (DOI). Vérifie chaque DOI dans Crossref.
   La veille suivra les nouveaux articles qui les citent.
5. **Clé OpenAlex** (gratuite, recommandée : elle évite le blocage quand le quota du jour est dépassé). Explique
   comment l'obtenir (https://openalex.org, compte gratuit, rubrique API). Puis la personne lance elle-même, dans un
   terminal : `py scripts/cles.py enregistrer openalex_api_key` (macOS/Linux : `python3 scripts/cles.py …`) et
   colle sa clé. Vérifie avec `py scripts/cles.py etat`.
6. **Veille automatique : un choix, pas une obligation.** Explique en 3 lignes la différence :
   - *sans automatisation*, la personne dit « fais la veille » quand elle veut (une fois par mois est un bon rythme) ;
   - *avec automatisation*, Claude la fait seul à date fixe et prépare une note de lecture.

   Demande si elle veut l'automatiser. **Si non, passe à l'étape 4.** Si oui, pose ces questions une par une :
   1. **Le rythme** : tous les mois (recommandé), toutes les deux semaines, ou toutes les semaines.
   2. **Le jour et l'heure** (par défaut : le 1er du mois à 8 h). L'ordinateur doit être allumé, et l'application
      Claude ouverte si l'option a) ci-dessous est choisie ; sinon la veille se fera au prochain démarrage.
   3. **La période couverte** : par défaut, depuis la veille précédente (31 jours pour un rythme mensuel).
   4. **Le contenu** :
      - la découverte dans le réseau de citations, oui ou non ;
      - la littérature grise (rapports d'organismes), oui ou non, et **lesquels** suivre (noms et sites) ;
      - les thèses et les archives ouvertes, oui ou non.
   5. **L'intégration automatique** des articles déjà marqués « Ajouter à ma bibliothèque » (fiches comprises),
      oui ou non. Prévenir : c'est plus long et cela consomme plus d'usage de Claude.
   6. **La note de lecture** :
      - oui ou non ;
      - pour qui : soi-même, ou un directeur ou une directrice à qui l'envoyer ;
      - en quelle langue ;
      - sur quelle longueur (une page par défaut).
   7. **Le compte rendu** : où le noter. Par défaut dans `sorties/verifications/etat_veille.md`, ou dans un carnet
      de bord que la personne indique.

   Note les réponses dans `config.json` (clé `veille_auto`). Ensuite, **avec son accord**, crée l'automatisation :
   - a) **dans l'application de bureau Claude** (tâches planifiées), si elle est disponible : une tâche dont les
     instructions reprennent la procédure « Veille mensuelle » du `CLAUDE.md`, adaptée à ses réponses ;
   - b) sinon, **dans le planificateur du système** : Planificateur de tâches sous Windows, `cron` ou `launchd`
     sous macOS ou Linux. La tâche lance `claude -p "fais la veille selon CLAUDE.md"` dans le dossier, si
     Claude Code est installé en ligne de commande. Montre la commande exacte avant de la créer.

   Fais un essai immédiat avec une période courte (7 jours) pour vérifier que tout marche. Rappelle qu'on peut la
   modifier ou la supprimer à tout moment, en le demandant à Claude.

## Étape 4 — Zotero : relier ou non ?
Explique le choix en 4 lignes :
- **Avec Zotero** : tes fiches apparaissent en notes dans Zotero et tes PDF y sont liés. « Lu » et « Wishlist »
  deviennent des marqueurs colorés (touches 1 et 2). « Mes 3 lignes » se synchronisent dans les deux sens. Les
  articles de la veille arrivent dans une collection « Veille ». Les doublons sont signalés.
- **Sans Zotero** : tout fonctionne dans la bibliothèque, qui garde tes lectures et tes notes. Les références
  s'exportent en fichiers `.ris` et `.bib`, importables dans n'importe quel logiciel (Zotero, Mendeley, EndNote,
  Word). La bibliographie d'un document se fait en un clic avec `scripts/bibliographie_document.py`.

**Si la personne choisit Zotero** :
1. Le dossier de données Zotero : Zotero › Paramètres › Avancé › Fichiers et dossiers. Souvent `C:\Users\<nom>\Zotero`
   ou `~/Zotero`. Note-le dans `zotero_dossier`.
2. La collection principale du projet : existante ou à créer. Note son nom dans `zotero_collection` (et, plus tard,
   sa clé dans `zotero_collection_key`). Demande si certaines collections correspondent à des thèmes
   (`zotero_collections_themes`), et où ranger la collection « Veille » (`zotero_parent_veille`, vide = premier
   niveau).
3. L'identifiant et la clé API Zotero : https://www.zotero.org/settings/keys. L'identifiant (« Your user ID ») va dans
   `zotero_user_id`. Pour la clé, cocher « Allow library access » et « Allow write access ». La personne la colle
   elle-même : `py scripts/cles.py enregistrer zotero_api_key`.
4. Explique les garanties :
   - aucun document n'est supprimé définitivement ;
   - les documents ajoutés avant l'installation (`date_installation`) ne sont jamais mis à la corbeille ;
   - chaque envoi se fait d'abord en essai à blanc (`--test`).
5. Mets `zotero_actif` à `true`. Avec l'accord de la personne, crée les marqueurs colorés « Lu » et « Wishlist » : la
   première synchronisation (`py scripts/sync_lectures.py`) le fait.
6. Propose (sans l'imposer) d'alléger la liste des marqueurs : les revues joignent des centaines de mots-clés que
   Zotero ajoute comme marqueurs « automatiques » (Well-being, Mental health…), qui noient les marqueurs utiles.
   Rien n'est supprimé, ils restent consultables par la recherche. Si la personne est d'accord :
   - clic droit dans la zone des marqueurs (en bas à gauche) › décocher « Afficher les marqueurs ajoutés
     automatiquement » ;
   - Paramètres › Général › Divers › décocher « Ajouter automatiquement aux documents des marqueurs à partir des
     mots-clés fournis ».

**Sinon** : `zotero_actif` à `false`.

## Étape 5 — Traduction
La traduction se fait d'un clic droit (ou avec la bulle « 🌐 Traduire ») dans les fiches et dans les PDF. Elle
utilise une IA, avec la clé de la personne, rangée **dans son navigateur** :
- **Gemini** : gratuit dans certaines limites, clé sur https://aistudio.google.com ;
- **Claude** : payant à l'usage, clé sur https://console.anthropic.com.

La clé se colle dans la bibliothèque : bouton « 🌐 Traducteur », puis Réglages. Rappelle la règle de la charte : pas
de document confidentiel. Facultatif : sans clé, tout le reste fonctionne.

## Étape 6 — Sauvegarde
1. Demande où sauvegarder : un dossier synchronisé (Google Drive, OneDrive, Dropbox, Nextcloud, iCloud Drive) ou un
   disque externe. **Ne devine jamais un dossier** : demande le chemin exact et vérifie qu'il existe. Note-le dans
   `sauvegarde_dossier`.
2. Avec l'accord de la personne, crée la tâche quotidienne :
   - **Windows** (PowerShell) : une tâche planifiée « Sauvegarde bibliotheque » qui lance
     `pyw "<dossier>\scripts\sauvegarde.py"` chaque jour à 12 h 30, avec « lancer dès que possible si l'heure est
     passée » (`Register-ScheduledTask` avec `-StartWhenAvailable`).
   - **macOS / Linux** : une ligne `crontab` (`30 12 * * * cd "<dossier>" && python3 scripts/sauvegarde.py`).
3. Lance une première sauvegarde (`py scripts/sauvegarde.py`) et montre le résultat (`--etat`).

## Étape 7 — Puissance statistique (facultatif)
Si le projet compare des groupes ou teste des liens, propose de régler l'onglet « Puissance » dans la clé `puissance` :
titre du design, alpha, puissance, corrélation entre mesures, nombre de mesures après la mesure initiale, perdus de
vue attendus. Les tailles d'effet de référence viendront des fiches, quand il y en aura (avec leur source). Par
défaut, ce sont les repères de Cohen (1988).

## Étape 8 — Création des fichiers et premier lancement
1. Écris `config.json` à partir de `config.exemple.json` avec toutes les réponses. Mets `date_installation` à
   aujourd'hui. **Aucune clé dans ce fichier.**
2. Crée les fichiers de données vides s'ils n'existent pas :
   - `{}` : `data/pdf_index.json`, `data/classement.json`, `data/classement_refs.json`, `data/suivi_fiches.json`,
     `data/veille_registre.json` ;
   - `[]` : `data/synthese_preuves.json`, `data/catalogue_echelles.json`, `data/hypotheses_preuves.json`,
     `data/echelles_articles.json`.
3. Si des instruments ont été cités à l'étape 1, ajoute-les dans `data/catalogue_echelles.json`. N'inscris une
   référence qu'après l'avoir confirmée dans Crossref ; sinon écris « à rechercher ».
4. Installe les dépendances : `py -m pip install -r requirements.txt`, ou lance `Reparer l'installation.bat`.
   Sous macOS/Linux : `python3 -m pip install -r requirements.txt` (et `pip install keyring` pour le trousseau).
5. Installe le contrôle automatique des fiches : crée `.claude/settings.json` avec un hook `PostToolUse` sur
   `Write|Edit` qui lance `scripts/hook_verifier_fiche.py`, avec le bon interpréteur (`py` sous Windows, `python3`
   sinon) et un chemin absolu vers le dossier. Teste-le en lui envoyant un JSON factice sur l'entrée standard.
6. Si la personne a des PDF :
   - `py scripts/extraire_textes.py`, puis `py scripts/ranger_pdf.py` (essai à blanc), montre le plan, puis
     `--appliquer` après son accord ;
   - fais les premières fiches avec la compétence `nouveaux-articles`. Propose de commencer par les 3 à 5 articles
     les plus importants : les fiches prennent du temps.
7. Construis tout :
   - `py scripts/synthese_excel.py` ;
   - `py scripts/construire_references.py` ;
   - `py scripts/construire_recherche.py`.
8. Ouvre la bibliothèque : double-clic sur `Ouvrir ma bibliothèque.bat` (Windows) ou
   « Ouvrir ma bibliothèque (Mac).command » (Mac : double-clic ; au premier lancement, clic droit puis « Ouvrir » si macOS le demande) ou `sh ./ouvrir_bibliotheque.sh` (Linux). Vérifie avec la personne que la page s'ouvre et qu'une recherche
   fonctionne.

9. **Démarrage automatique du serveur (recommandé, avec l'accord de la personne).** Sans le petit serveur, la page
   ouverte comme un simple fichier n'a ni liseuse, ni traduction, ni synchronisation : elle affiche un bandeau qui le
   dit. Si le serveur tourne déjà, elle y bascule toute seule. Propose de faire démarrer le serveur avec la session, en
   mode `--permanent` (il reste disponible et n'écoute que 127.0.0.1) :
   - **Windows** : un raccourci « Ma bibliotheque (serveur) » dans le dossier Démarrage
     (`[Environment]::GetFolderPath("Startup")`). Cible : `pyw.exe`, arguments
     `"<dossier>\scripts\serveur_bibliotheque.py" --sans-navigateur --permanent`, dossier de travail `<dossier>`.
   - **macOS** : un LaunchAgent `~/Library/LaunchAgents/fr.bibliotheque.serveur.plist` (`RunAtLoad`) qui lance
     `python3 <dossier>/scripts/serveur_bibliotheque.py --sans-navigateur --permanent`, puis
     `launchctl load` sur ce fichier.
   - **Linux** : un fichier `.desktop` dans `~/.config/autostart/` avec la même commande.

   Démarre-le une première fois, et vérifie qu'il répond (`http://127.0.0.1:8777/api/veille`).

## Étape 9 — Prise en main (5 minutes)
Fais une visite guidée, en lui faisant faire chaque geste :
- **🔎 Recherche** : chercher, ouvrir une fiche, ouvrir le PDF dans la liseuse, surligner une phrase puis la traduire.
- **📖 Mes lectures** : « Marquer comme lu », « ☆ Wishlist », « ✎ Mes 3 lignes ».
- **📚 Références**, **📊 Graphiques**, **🧭 Explorer** : le réseau des références.
- **📡 Veille** : ajouter ou écarter, aussi par clic droit.
- **📋 Tableaux** : les synthèses, et « Ouvrir dans Excel ».
- **Ce qu'elle peut me dire** : « j'ai ajouté des articles », « fais la veille », « intègre la veille », « fais-moi un
  état de l'art sur… », « vérifie mes citations dans <fichier> », « quelles études parlent de… ? ».

Termine par un récapitulatif de ce qui est installé, de ce qui est automatique et de ce qui reste à faire. Supprime
`data/installation_notes.md` seulement si la personne le souhaite.
