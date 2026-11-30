---
name: chercher
description: Répond à une question du chercheur sur sa bibliothèque (« quelles études utilisent telle échelle ? », « que dit tel auteur de tel concept ? », « qui a étudié tel public ? ») à partir des fiches et du texte intégral des PDF, avec les passages exacts, les pages et les références. À utiliser pour toute question sur le contenu des articles déjà rassemblés.
---

# Répondre à une question sur la bibliothèque

1. **Traduis la question en mots-clés**, dans la langue du chercheur ET en anglais (la plupart des articles sont en anglais).
2. **Cherche partout, dans cet ordre** :
   - les fiches `sorties/fiches/*.md` (Grep) ;
   - le texte intégral des PDF rangés : pour chaque PDF de `data/pdf_index.json`, cherche page par page avec pymupdf, afin de pouvoir citer la page ;
   - les textes `data/textes/` et `data/textes_refs/` ;
   - les notes personnelles : section « Mes 3 lignes (perso) » des fiches, `data/mes_lectures.json`, `data/annotations/`.
3. **Réponds en t'appuyant uniquement sur ce que tu as trouvé** :
   - une courte synthèse (3 à 8 lignes) ;
   - puis, pour chaque source : la référence APA courte, le passage exact recopié entre guillemets avec sa page (« p. 7 »), et le chemin du PDF ;
   - signale ce que la bibliothèque **ne contient pas** sur la question, et propose des pistes (veille, élargissement).
4. **Règles** : ne jamais compléter de mémoire ; ne citer que des passages réellement trouvés ; distinguer ce que dit l'article et ce que tu en déduis.
5. Rappelle, une fois, que la bibliothèque (« Ouvrir ma bibliothèque ») permet la même recherche en direct.
