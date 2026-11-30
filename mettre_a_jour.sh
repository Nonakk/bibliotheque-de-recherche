#!/bin/sh
# Met tout à jour (macOS / Linux). S'arrête et prévient si une étape échoue. Ne lance pas la veille.
cd "$(dirname "$0")" || exit 1
export PYTHONIOENCODING=utf-8
etape() { echo; echo "=== $1 ==="; shift; python3 "$@" || { echo; echo "UNE ETAPE A ECHOUE : le reste n'a pas ete lance. Montrez ce message a Claude."; exit 1; }; }
etape "1. Lecture des nouveaux PDF" scripts/extraire_textes.py
etape "2. Rangement des PDF par theme" scripts/ranger_pdf.py --appliquer
etape "3. Analyse des references" scripts/analyser_corpus.py
etape "4. Carte des citations" scripts/graphe.py
etape "5. Exports (.ris)" scripts/export_zotero.py
etape "6. Classeur de synthese" scripts/synthese_excel.py
etape "7. Bibliographies (References, Graphiques, Explorer)" scripts/construire_references.py
etape "8. Bibliotheque consultable" scripts/construire_recherche.py
echo; echo "==== Tout est a jour. ===="
