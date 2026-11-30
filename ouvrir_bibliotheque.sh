#!/bin/sh
# Ouvre la bibliothèque (macOS / Linux) : démarre le petit serveur local puis le navigateur.
cd "$(dirname "$0")" || exit 1
command -v python3 >/dev/null 2>&1 || { echo "Python 3 est introuvable : lancez ./reparer_installation.sh"; exit 1; }
[ -f "Recherche dans ma bibliothèque.html" ] || { echo "La page n'existe pas encore : lancez d'abord ./mettre_a_jour.sh"; exit 1; }
nohup python3 scripts/serveur_bibliotheque.py >/dev/null 2>&1 &
