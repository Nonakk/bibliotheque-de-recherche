"""Etape 1 - Extrait le texte de tous les PDF du dossier articles/ vers data/textes/.

Usage : py scripts/extraire_textes.py [dossier_pdf] [dossier_sortie]
        (references : py scripts/extraire_textes.py articles_references data/textes_refs)
Ne retraite pas un PDF deja extrait (sauf s'il a ete modifie depuis).
"""
import sys
import pathlib
import warnings

warnings.filterwarnings("ignore")
import pymupdf

RACINE = pathlib.Path(__file__).resolve().parent.parent
SOURCE = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else RACINE / "articles" / "_nouveaux"
SORTIE = RACINE / sys.argv[2] if len(sys.argv) > 2 else RACINE / "data" / "textes"
SORTIE.mkdir(parents=True, exist_ok=True)

for pdf in sorted(SOURCE.rglob("*.pdf")):
    cible = SORTIE / (pdf.stem + ".txt")
    if cible.exists() and cible.stat().st_mtime >= pdf.stat().st_mtime:
        continue
    try:
        with pymupdf.open(pdf) as doc:
            texte = "\n".join(page.get_text() for page in doc)
            pages = doc.page_count
    except Exception as e:
        print(f"[ERREUR] {pdf.name} : {e}")
        continue
    cible.write_text(texte, encoding="utf-8")
    print(f"[OK] {pdf.name} ({pages} pages, {len(texte)} caracteres)")
