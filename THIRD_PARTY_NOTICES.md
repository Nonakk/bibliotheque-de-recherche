# Logiciels tiers inclus

Ces bibliothèques sont copiées sans modification dans `scripts/vendor/` pour que l'outil fonctionne hors ligne.

| Bibliothèque | Version | Licence | Usage |
|---|---|---|---|
| [PDF.js](https://github.com/mozilla/pdf.js) (`pdf.min.js`, `pdf.worker.min.js`) | 3.11.174 | Apache License 2.0 | Liseuse PDF intégrée |
| [D3.js](https://github.com/d3/d3) (`d3.min.js`) | 7.9.0 | ISC | Graphiques et réseau des références |
| [MiniSearch](https://github.com/lucaong/minisearch) (`minisearch.min.js`) | 7.1.0 | MIT | Recherche plein texte hors ligne |

Bibliothèques Python installées par `requirements.txt` (non incluses) : requests (Apache 2.0), openpyxl (MIT),
PyMuPDF (AGPL-3.0 ou licence commerciale d'Artifex), python-docx (MIT), keyring (MIT, facultatif).

Services interrogés (aucun n'est inclus) : OpenAlex (données CC0), Crossref (métadonnées), theses.fr (ABES), HAL
(CCSD), ClinicalTrials.gov (NLM), API web de Zotero (si reliée), Gemini ou Claude (traduction, si une clé est fournie).
