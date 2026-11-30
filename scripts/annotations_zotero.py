import sys
"""Importe les annotations du chercheur (surlignages, soulignements, commentaires faits dans le lecteur PDF
de Zotero) dans les fiches de lecture : section « ## Mes notes (annotations Zotero) » en fin de fiche,
réécrite à chaque passage. Lecture seule de Zotero (sur une copie de la base).
Les annotations des articles qui n'ont pas encore de fiche sont gardées dans data/annotations/<doi>.md,
pour être intégrées quand la fiche sera écrite.
Usage : py scripts/annotations_zotero.py
"""
import json
import re

from commun import DATA, SORTIES, ZOTERO_ACTIF, _requete_zotero, nettoyer_doi

if not ZOTERO_ACTIF:
    print("Zotero n'est pas relié : vos notes se prennent dans la bibliothèque (« Mes 3 lignes »).")
    sys.exit(0)

COULEURS = {"#ffd400": "jaune", "#ff6666": "rouge", "#5fb236": "vert", "#2ea8e5": "bleu", "#a28ae5": "violet",
            "#e56eee": "magenta", "#f19837": "orange", "#aaaaaa": "gris"}
TYPES = {1: "surlignage", 2: "note", 3: "image", 4: "dessin", 5: "soulignement", 6: "texte"}
TITRE_SECTION = "## Mes notes (annotations Zotero)"

lignes = _requete_zotero("""
 SELECT p.itemID,
  (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=p.itemID AND f.fieldName='DOI'),
  (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=p.itemID AND f.fieldName='title'),
  an.type, an.text, an.comment, an.color, an.pageLabel, an.sortIndex
 FROM itemAnnotations an JOIN itemAttachments at ON at.itemID=an.parentItemID JOIN items p ON p.itemID=at.parentItemID
 WHERE an.itemID NOT IN (SELECT itemID FROM deletedItems) AND p.itemID NOT IN (SELECT itemID FROM deletedItems)
 ORDER BY p.itemID, an.sortIndex""")


def cle_titre(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())[:50]


par_doi, par_titre, titres = {}, {}, {}
for item, doi, titre, typ, texte, comm, coul, page, _ in lignes:
    if typ in (3, 4) and not comm:
        continue  # images et dessins sans commentaire : rien à reporter
    entree = {"type": TYPES.get(typ, "?"), "texte": (texte or "").strip(), "commentaire": (comm or "").strip(),
              "couleur": COULEURS.get((coul or "").lower(), coul or ""), "page": page or "?"}
    if doi:
        par_doi.setdefault(nettoyer_doi(doi), []).append(entree)
    par_titre.setdefault(cle_titre(titre), []).append(entree)
    titres[cle_titre(titre)] = titre


def section(annots):
    out = [TITRE_SECTION, "",
           f"*{len(annots)} annotation(s) importée(s) de Zotero. Cette section est réécrite automatiquement : "
           "annote dans Zotero plutôt qu'ici.*", ""]
    for a in annots:
        ligne = f"- **p. {a['page']}** ({a['couleur']}, {a['type']})"
        if a["texte"]:
            ligne += f" : « {a['texte']} »"
        if a["commentaire"]:
            ligne += f"\n  - 💬 *{a['commentaire']}*"
        out.append(ligne)
    return "\n".join(out) + "\n"


maj, sans_fiche = 0, set(par_doi)
for f in (SORTIES / "fiches").glob("*.md"):
    t = f.read_text(encoding="utf-8")
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", t)
    doi = nettoyer_doi(m.group(1)) if m else None
    titre = re.match(r"# .*? — (.+)", t)
    annots = par_doi.get(doi) or (par_titre.get(cle_titre(titre.group(1))) if titre else None)
    base = t.split("\n" + TITRE_SECTION)[0].rstrip() + "\n"
    nouveau = base + ("\n" + section(annots) if annots else "")
    if nouveau != t:
        f.write_text(nouveau, encoding="utf-8")
        maj += 1
    sans_fiche.discard(doi)

dossier = DATA / "annotations"
dossier.mkdir(exist_ok=True)
for doi in sans_fiche:
    (dossier / (doi.replace("/", "_") + ".md")).write_text(section(par_doi[doi]), encoding="utf-8")
print(f"{len(lignes)} annotations lues ; {maj} fiche(s) mise(s) à jour ; "
      f"{len(sans_fiche)} article(s) annoté(s) sans fiche (gardés dans data/annotations/).")
