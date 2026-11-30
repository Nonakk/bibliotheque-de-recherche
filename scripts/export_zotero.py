"""Etape 5 - Exports RIS pour Zotero (et donc ResearchRabbit, qui se synchronise avec Zotero).
  sorties/zotero/corpus_classe.ris    : articles lus, avec etiquettes de classement + fiche en note
  sorties/zotero/a_lire_priorite.ris  : references citees >= 2 fois par le corpus, absentes de Zotero
Dans Zotero : Fichier > Importer... > choisir le .ris > "Placer dans une nouvelle collection".
"""
import json

import openpyxl

from commun import DATA, SORTIES, marqueurs, nettoyer_doi

dossier = SORTIES / "zotero"
dossier.mkdir(parents=True, exist_ok=True)
corpus = json.loads((DATA / "corpus.json").read_text(encoding="utf-8"))
classement = json.loads((DATA / "classement.json").read_text(encoding="utf-8"))
fiches = {f.stem: f for f in (SORTIES / "fiches").glob("*.md")}


def fiche_de(w):
    doi = nettoyer_doi(w.get("doi") or "")
    for f in fiches.values():
        if doi and doi in f.read_text(encoding="utf-8").lower():
            return f.read_text(encoding="utf-8")
    return ""


with open(dossier / "corpus_classe.ris", "w", encoding="utf-8-sig") as out:
    for w in corpus.values():
        c = classement.get(w["fichier"], {})
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "")
        out.write("TY  - JOUR\n")
        out.write(f"TI  - {w.get('title')}\nPY  - {w.get('publication_year')}\nJO  - {src}\n")
        for a in w.get("authorships", []) or []:
            out.write(f"AU  - {a['author']['display_name']}\n")
        doi = nettoyer_doi(w.get("doi") or "")
        if doi:
            out.write(f"DO  - {doi}\n")
        for tag in marqueurs(c):
            out.write(f"KW  - {tag}\n")
        fiche = fiche_de(w)
        if fiche:
            out.write("N1  - " + fiche.replace("\n", "<br>") + "\n")
        out.write("ER  - \n\n")

wb = openpyxl.load_workbook(SORTIES / "Revue_litterature.xlsx", read_only=True)
n = 0
with open(dossier / "a_lire_priorite.ris", "w", encoding="utf-8-sig") as out:
    for r in list(wb["A lire en priorite"].iter_rows(values_only=True))[1:]:
        score, freq, auteurs, annee, titre, revue, cit, doi, _ = r
        out.write(f"TY  - JOUR\nTI  - {titre}\nPY  - {annee}\nJO  - {revue}\n")
        for a in (auteurs or "").replace(" et al.", "").split(", "):
            if a:
                out.write(f"AU  - {a}\n")
        if doi:
            out.write(f"DO  - {doi}\nUR  - https://doi.org/{doi}\n")
        out.write(f"KW  - Cité par {freq} articles du corpus\nN1  - Score de poids : {score}\nER  - \n\n")
        n += 1
print(f"-> {dossier / 'corpus_classe.ris'} ({len(corpus)} articles)")
print(f"-> {dossier / 'a_lire_priorite.ris'} ({n} references)")
