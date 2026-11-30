@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Réparation de l'installation de la bibliothèque de recherche ===
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python n'est pas installé sur cet ordinateur.
  echo Installez-le depuis https://www.python.org/downloads/ en cochant "Add python.exe to PATH",
  echo puis relancez ce fichier.
  pause
  exit /b 1
)
py --version
echo.
echo Installation des logiciels nécessaires (requirements.txt)...
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo L'installation a échoué : vérifiez la connexion internet, ou montrez cette fenêtre à Claude.
  pause
  exit /b 1
)
echo.
echo Vérification...
py -c "import requests, openpyxl, pymupdf, docx; print('Tout est en place.')"
echo.
echo Si une clé manque (nouvel ordinateur), lancez : py scripts\cles.py enregistrer openalex_api_key
pause
