@echo off
chcp 65001 >nul
cd /d "%~dp0"
where pyw >nul 2>nul || (echo Python est introuvable sur cet ordinateur. Double-cliquez sur "Reparer l'installation.bat". & pause & exit /b 1)
if not exist "Recherche dans ma bibliothèque.html" (echo La page n'existe pas encore : lancez d'abord "Mettre_a_jour.bat". & pause & exit /b 1)
start "" pyw scripts\serveur_bibliotheque.py
