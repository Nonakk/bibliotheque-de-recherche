#!/bin/sh
# Réinstalle les logiciels Python nécessaires (macOS / Linux).
cd "$(dirname "$0")" || exit 1
command -v python3 >/dev/null 2>&1 || { echo "Installez Python 3 (https://www.python.org/downloads/) puis relancez."; exit 1; }
python3 -m pip install --upgrade pip && python3 -m pip install -r requirements.txt keyring || { echo "L'installation a echoue."; exit 1; }
python3 -c "import requests, openpyxl, pymupdf, docx; print('Tout est en place.')"
echo "Si une cle manque : python3 scripts/cles.py enregistrer openalex_api_key"
