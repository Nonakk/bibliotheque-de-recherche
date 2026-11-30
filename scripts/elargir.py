"""Etape 6 - Elargissement "boule de neige" : on lit la bibliographie des articles du corpus ET des references
classees (data/classement_refs.json), puis on classe les references qu'elles citent le plus souvent.
Exclut ce qui est deja dans le corpus, deja classe ou deja dans Zotero, et les references purement statistiques.
Produit : sorties/elargissement.xlsx

Usage : py scripts/elargir.py
"""
import collections
import json

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from commun import (DATA, SORTIES, auteurs_courts, dois_zotero, oa_id, oa_par_dois, oa_par_ids, revue,
                    titres_zotero_existants)

corpus = json.loads((DATA / "corpus.json").read_text(encoding="utf-8"))
classees = json.loads((DATA / "classement_refs.json").read_text(encoding="utf-8"))

# Sources = corpus (poids 2) + references classees (poids 1, ou 2 si 4-5 etoiles)
graines = {cid: (2, w["fichier"]) for cid, w in corpus.items()}
seeds = oa_par_dois([k for k in classees if k.startswith("10.")], "id,doi,title,referenced_works,authorships,publication_year")
refs_de = {cid: w["refs"] for cid, w in corpus.items()}
for doi, w in seeds.items():
    c = classees.get(doi, {})
    poids = 2 if c.get("pertinence_projet", 0) >= 4 else 1
    nom = f"{auteurs_courts(w, 1)} ({w.get('publication_year')})"
    graines[oa_id(w["id"])] = (poids, nom)
    refs_de[oa_id(w["id"])] = [oa_id(r) for r in w.get("referenced_works", [])]

score, cite_par = collections.Counter(), collections.defaultdict(list)
for g, refs in refs_de.items():
    for r in refs:
        score[r] += graines[g][0]
        cite_par[r].append(graines[g][1])

deja_doi, deja_titre = dois_zotero(), titres_zotero_existants()
candidats = [r for r, s in score.most_common() if r not in graines and len(cite_par[r]) >= 3][:400]
meta = oa_par_ids(candidats, "id,doi,title,publication_year,authorships,primary_location,cited_by_count,type")

MOTS_METHODO = ("meta-analy", "r package", "regression", "statistical", "structural equation", "multilevel",
                "factor analysis", "missing data", "effect size", "power analysis", "fit index", "bootstrap")
lignes = []
for r in candidats:
    w = meta.get(r)
    if not w:
        continue
    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
    titre = w.get("title") or ""
    if (doi and doi in deja_doi) or titre.lower().strip() in deja_titre or doi in classees:
        continue
    if any(m in titre.lower() for m in MOTS_METHODO):
        continue
    lignes.append([score[r], len(cite_par[r]), auteurs_courts(w), w.get("publication_year"), titre,
                   revue(w)[0], w.get("cited_by_count"), "; ".join(sorted(set(cite_par[r])))[:500], doi])

wb = Workbook()
ws = wb.active
ws.title = "Elargissement"
ws.append(["Score", "Cite par N sources", "Auteurs", "Annee", "Titre", "Revue", "Citations", "Cite par", "DOI"])
for c in ws[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", fgColor="1F4E79")
for l in lignes:
    ws.append(l)
for col, larg in zip("ABCDEFGHI", [7, 10, 28, 7, 60, 28, 10, 60, 28]):
    ws.column_dimensions[col].width = larg
ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
wb.save(SORTIES / "elargissement.xlsx")
print(f"{len(graines)} sources lues, {len(score)} references distinctes, {len(lignes)} candidats nouveaux "
      f"(cites par >= 3 sources) -> {SORTIES / 'elargissement.xlsx'}")
for l in lignes[:30]:
    print(f"  [{l[0]:>2} | {l[1]} sources] {l[2].split(',')[0]} ({l[3]}) - {l[4][:80]} | {l[5][:35]}")
