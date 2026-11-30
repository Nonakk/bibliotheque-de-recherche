#!/bin/sh
# Double-clic sur Mac : met tout a jour.
cd "$(dirname "$0")" && sh ./mettre_a_jour.sh
printf "
Appuyez sur Entree pour fermer."; read r
