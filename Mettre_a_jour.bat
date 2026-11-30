@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
where py >nul 2>nul || (echo Python est introuvable. Double-cliquez sur "Reparer l'installation.bat". & pause & exit /b 1)

rem La veille n'est PAS lancee ici : elle se fait le 1er de chaque mois avec Claude, qui trie les articles.
rem (La lancer ici marquerait les nouveautes comme "deja vues" sans qu'elles soient triees.)

call :etape 1 "Lecture des nouveaux PDF" scripts\extraire_textes.py || goto :erreur
call :etape 2 "Rangement des PDF par theme" scripts\ranger_pdf.py --appliquer || goto :erreur
call :etape 3 "Analyse des references" scripts\analyser_corpus.py || goto :erreur
call :etape 4 "Carte des citations" scripts\graphe.py || goto :erreur
call :etape 5 "Exports Zotero" scripts\export_zotero.py || goto :erreur
call :etape 6 "Classeur de synthese" scripts\synthese_excel.py || goto :erreur
call :etape 7 "Bibliographies (References, Graphiques, Explorer)" scripts\construire_references.py || goto :erreur
call :etape 8 "Bibliotheque consultable" scripts\construire_recherche.py || goto :erreur

echo.
echo ==== Tout est a jour. ====
echo Les resultats sont dans "sorties" et "Tableaux de synthese".
echo (Les fiches des nouveaux articles se font avec Claude : "analyse les nouveaux articles")
pause
exit /b 0

:etape
echo.
echo === %1. %~2 ===
py %3 %4
exit /b %errorlevel%

:erreur
echo.
echo ######################################################################
echo   UNE ETAPE A ECHOUE : le reste n'a pas ete lance.
echo   Lisez le message juste au-dessus, ou montrez cette fenetre a Claude.
echo ######################################################################
pause
exit /b 1
