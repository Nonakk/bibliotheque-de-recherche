"""Etape 4 - Veille bibliographique.
  1. Recherche par mots-cles (config.json) des articles publies ces N derniers jours.
  2. Articles recents qui CITENT les articles du corpus (principe "Later work" de ResearchRabbit).
  3. Sources francaises et registres : theses.fr, HAL, ClinicalTrials.gov (scripts/sources_complementaires.py),
     dans une feuille a part « Theses, HAL, essais ».
Ne propose jamais deux fois le meme article (data/veille_vus.json).
Produit : sorties/veille/veille_AAAA-MM-JJ.xlsx  +  .ris (a importer dans Zotero)

Usage : py scripts/veille.py [nb_jours]      (ex. py scripts/veille.py 365 pour une premiere veille large)
"""
import datetime as dt
import json
import sys

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from commun import (CONFIG, DATA, OPENALEX, SORTIES, auteurs_courts, dois_zotero, get_json, oa_id, revue)
from commun import lire_json  # noqa: E402
import sources_complementaires

jours = int(sys.argv[1]) if len(sys.argv) > 1 else CONFIG.get("veille_depuis_jours", 30)
depuis = (dt.date.today() - dt.timedelta(days=jours)).isoformat()
CHAMPS = ("id,doi,title,publication_year,publication_date,authorships,primary_location,"
          "cited_by_count,abstract_inverted_index,primary_topic,type,open_access")
f_vus = DATA / "veille_vus.json"
vus = set(json.loads(f_vus.read_text(encoding="utf-8"))) if f_vus.exists() else set()
corpus = lire_json("corpus.json") if (DATA / "corpus.json").exists() else {}
en_zotero = dois_zotero()
trouves = {}


def resume(w):
    inv = w.get("abstract_inverted_index") or {}
    pos = sorted((p, mot) for mot, ps in inv.items() for p in ps)
    return " ".join(m for _, m in pos)


def ajouter(w, raison):
    wid = oa_id(w["id"])
    if wid in corpus:
        return
    e = trouves.setdefault(wid, {"w": w, "raisons": set()})
    e["raisons"].add(raison)


def chercher(params, raison, max_pages=3):
    curseur = "*"
    for _ in range(max_pages):
        js = get_json(f"{OPENALEX}/works", {**params, "per-page": 100, "cursor": curseur, "select": CHAMPS})
        if not js:
            return
        for w in js.get("results", []):
            ajouter(w, raison)
        curseur = (js.get("meta") or {}).get("next_cursor")
        if not curseur:
            return


filtre_date = (f"from_publication_date:{depuis},type:article|review|book-chapter|preprint,"
               f"language:{'|'.join(CONFIG.get('langues', ['en', 'fr', 'es']))}")
for mc in CONFIG["mots_cles_veille"]:
    # Entre guillemets dans config.json = expression exacte ; sans guillemets = tous les mots, dans le titre/resume
    requete = mc.replace(",", " ")
    chercher({"filter": f"title_and_abstract.search:{requete},{filtre_date}"}, f"mot-cle : {mc}", max_pages=2)
    print(f"[mot-cle] {mc} -> {len(trouves)} candidats cumules")

for nom, ids in CONFIG.get("auteurs_suivis", {}).items():
    chercher({"filter": f"authorships.author.id:{ids},{filtre_date}"}, f"auteur suivi : {nom}", max_pages=1)
print(f"[auteurs suivis] -> {len(trouves)} candidats cumules")

for nom, doi in CONFIG.get("articles_fondateurs", {}).items():
    w = get_json(f"{OPENALEX}/works/doi:{doi}", {"select": "id"})
    if w:
        chercher({"filter": f"cites:{oa_id(w['id'])},{filtre_date}"}, f"cite un fondateur : {nom}", max_pages=2)
print(f"[articles fondateurs] -> {len(trouves)} candidats cumules")

if CONFIG.get("veille_suivre_citations_du_corpus", True):
    for cid, w in corpus.items():
        chercher({"filter": f"cites:{cid},{filtre_date}"}, f"cite : {w['fichier']}")
    print(f"[citations du corpus] -> {len(trouves)} candidats cumules")

autres = [d for d in sources_complementaires.tout(CONFIG, depuis)
          if d["id"] not in vus and not (d["doi"] and d["doi"] in en_zotero)]
print(f"[theses.fr, HAL, essais] -> {len(autres)} nouveaux")

# Score de pertinence : nb de raisons + citations du corpus pesent plus + mots du projet dans le resume
MOTS_PROJET = [m.lower() for m in CONFIG.get("mots_projet", [])]  # mots du sujet (config.json)
lignes = []
for wid, e in trouves.items():
    w = e["w"]
    texte = ((w.get("title") or "") + " " + resume(w)).lower()
    mots = [m for m in MOTS_PROJET if m in texte]
    n_cite = sum(1 for r in e["raisons"] if r.startswith("cite") or r.startswith("auteur suivi"))
    score = 3 * n_cite + 2 * (len(e["raisons"]) - n_cite) + len(mots)
    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
    lignes.append({"id": wid, "score": score, "nouveau": wid not in vus, "w": w, "doi": doi,
                   "mots": ", ".join(mots), "raisons": " | ".join(sorted(e["raisons"])),
                   "resume": resume(w), "zotero": doi in en_zotero})
lignes.sort(key=lambda l: (-l["nouveau"], -l["score"], -(l["w"].get("cited_by_count") or 0)))
nouveaux = [l for l in lignes if l["nouveau"] and not l["zotero"]]

dossier = SORTIES / "veille"
dossier.mkdir(parents=True, exist_ok=True)
date = dt.date.today().isoformat()

wb = Workbook()
ws = wb.active
ws.title = "Nouveaux articles"
ws.append(["Score", "Date", "Auteurs", "Titre", "Revue", "Citations", "Pourquoi", "Mots du projet",
           "Acces libre", "Resume", "DOI", "Lien"])
for c in ws[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", fgColor="1F4E79")
for l in nouveaux:
    w = l["w"]
    oa = (w.get("open_access") or {})
    ws.append([l["score"], w.get("publication_date"), auteurs_courts(w), w.get("title"), revue(w)[0],
               w.get("cited_by_count"), l["raisons"], l["mots"], "oui" if oa.get("is_oa") else "non",
               l["resume"][:3000], l["doi"], oa.get("oa_url") or (f"https://doi.org/{l['doi']}" if l["doi"] else "")])
for col, larg in zip("ABCDEFGHIJKL", [7, 11, 28, 60, 28, 9, 40, 30, 9, 80, 28, 40]):
    ws.column_dimensions[col].width = larg
ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
ws2 = wb.create_sheet("Theses, HAL, essais")
ws2.append(["Source", "Date", "Auteurs", "Titre", "Type / lieu", "Pourquoi", "Resume", "DOI", "Lien"])
for c in ws2[1]:
    c.font = Font(bold=True, color="FFFFFF")
    c.fill = PatternFill("solid", fgColor="7B3F00")
for d in sorted(autres, key=lambda d: (d["source"], d["date"]), reverse=True):
    ws2.append([d["source"], d["date"], d["auteurs"], d["titre"], d["lieu"], d["raison"], d["resume"], d["doi"], d["lien"]])
for col, larg in zip("ABCDEFGHI", [16, 11, 30, 70, 40, 40, 80, 26, 40]):
    ws2.column_dimensions[col].width = larg
ws2.freeze_panes = "A2"
wb.save(dossier / f"veille_{date}.xlsx")

# RIS pour import Zotero (Fichier > Importer) : les articles arrivent dans une collection dediee
with open(dossier / f"veille_{date}.ris", "w", encoding="utf-8-sig") as f:
    for l in nouveaux:
        w = l["w"]
        f.write("TY  - JOUR\n")
        f.write(f"TI  - {w.get('title') or ''}\n")
        for a in w.get("authorships", []):
            if a.get("author"):
                f.write(f"AU  - {a['author']['display_name']}\n")
        f.write(f"PY  - {w.get('publication_year') or ''}\n")
        f.write(f"JO  - {revue(w)[0]}\n")
        if l["doi"]:
            f.write(f"DO  - {l['doi']}\nUR  - https://doi.org/{l['doi']}\n")
        if l["resume"]:
            f.write(f"AB  - {l['resume']}\n")
        f.write(f"KW  - veille {date}\nKW  - a trier\n")
        f.write("ER  - \n\n")

    for d in autres:
        if d["source"] == "ClinicalTrials.gov":
            continue  # un essai n'est pas une publication : il reste dans l'Excel seulement
        f.write("TY  - THES\n" if d["source"] == "theses.fr" else "TY  - GEN\n")
        f.write(f"TI  - {d['titre']}\n")
        for a in d["auteurs"].split(" (dir.")[0].split(", "):
            if a and a != "et al.":
                f.write(f"AU  - {a}\n")
        f.write(f"PY  - {d['date'][:4]}\nUR  - {d['lien']}\n")
        if d["doi"]:
            f.write(f"DO  - {d['doi']}\n")
        if d["resume"]:
            f.write(f"AB  - {d['resume']}\n")
        f.write(f"N1  - {d['lieu']}\nKW  - veille {date}\nKW  - a trier\nER  - \n\n")

vus.update(l["id"] for l in lignes)
vus.update(d["id"] for d in autres)
f_vus.write_text(json.dumps(sorted(vus)), encoding="utf-8")
print(f"\n{len(nouveaux)} nouveaux articles (depuis le {depuis}) -> {dossier / f'veille_{date}.xlsx'}")
for l in nouveaux[:15]:
    print(f"  [{l['score']:>2}] {auteurs_courts(l['w'], 1)} ({l['w'].get('publication_year')}) - {(l['w'].get('title') or '')[:90]}")
