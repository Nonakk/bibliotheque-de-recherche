"""Construit « Recherche dans ma bibliothèque.html » à la racine de l'agent : page autonome (hors ligne)
qui cherche dans les fiches de lecture ET dans le texte intégral de tous les PDF rangés (page par page).
À relancer après chaque série de nouvelles fiches ou de nouveaux PDF (fait aussi par « Mettre à jour » et par la veille mensuelle).
Usage : py scripts/construire_recherche.py
"""
import html
import datetime as dt
import json
import pathlib
import re
import urllib.parse

import pymupdf

from commun import CONFIG, DATA, RACINE, SORTIES, _requete_zotero, nettoyer_doi
from commun import lire_json  # noqa: E402

DEST = RACINE / "Recherche dans ma bibliothèque.html"
index_pdf = lire_json("pdf_index.json")

# clés Zotero (pour ouvrir l'article dans Zotero) : DOI -> clé, titre -> clé
cle_zotero = {}
for cle, doi, titre in _requete_zotero("""
  SELECT i.key,
   (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='DOI'),
   (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='title')
  FROM items i WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems) AND i.itemID NOT IN (SELECT itemID FROM itemAttachments)
  AND i.itemID NOT IN (SELECT itemID FROM itemNotes)"""):
    if doi:
        cle_zotero.setdefault(nettoyer_doi(doi), cle)
    if titre:
        cle_zotero.setdefault("t:" + re.sub(r"[^a-z0-9]", "", titre.lower())[:40], cle)


def url_fichier(rel):
    # chemin relatif : la liseuse intégrée l'ouvre via le petit serveur local (« Ouvrir ma bibliothèque »)
    return urllib.parse.quote(str(rel).replace("\\", "/"), safe="/")


# --- Fiches ----------------------------------------------------------------------------------
fiches = []
for f in sorted((SORTIES / "fiches").glob("*.md")):
    t = f.read_text(encoding="utf-8")
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", t)
    doi = nettoyer_doi(m.group(1)) if m else ""
    champ = lambda n: (re.search(r"\*\*" + n + r"[^*]*\*\* ?: ?(.+)", t) or [None, ""])[1].strip()
    res = re.search(r"## Résumé\s*\n(.*?)(?=\n## )", t, re.S)
    titre = t.split("\n")[0].lstrip("# ").strip()
    e = index_pdf.get(doi, {})
    if not doi:  # article sans DOI : on retrouve son PDF par « Auteur + année » (nom de la fiche, ex. Licata2007_...)
        cle = f.stem.split("_")[0].lower()
        doi, e = next(((k, v) for k, v in index_pdf.items() if not k.startswith("10.")
                       and re.sub(r"[^a-z0-9]", "", f"{v.get('auteur','')}{v.get('annee','')}".lower()) == re.sub(r"[^a-z0-9]", "", cle)), ("", {}))
    fiches.append({"id": "f:" + f.stem, "kind": "fiche", "titre": titre, "apa": champ("Référence APA"),
                   "theme": e.get("theme") or champ("Thématique").split("→")[0].strip(),
                   "etoiles": champ("Pertinence").count("★"), "design": champ("Type d"),
                   "population": champ("Population"), "resume": (res.group(1).strip() if res else ""),
                   "texte": t, "doi": doi if doi.startswith("10.") else "", "cle": doi, "pdf": url_fichier(e["chemin"]) if e.get("chemin") else "",
                   "zotero": cle_zotero.get(doi, ""), "annee": str(e.get("annee") or "")})
fiche_par_doi = {x["cle"]: x["id"] for x in fiches if x["cle"]}

# --- Passages des PDF (page par page) -------------------------------------------------------
passages, articles = [], []
for doi, e in index_pdf.items():
    p = RACINE / e["chemin"]
    if not p.exists():
        continue
    aid = len(articles)
    articles.append({"titre": e.get("titre") or p.stem, "auteur": e.get("auteur") or "", "annee": str(e.get("annee") or ""),
                     "theme": e.get("theme") or "", "fondateur": e.get("fondateur", False), "pdf": url_fichier(e["chemin"]),
                     "fiche": fiche_par_doi.get(doi, ""), "doi": doi if doi.startswith("10.") else "",
                     "zotero": cle_zotero.get(doi) or cle_zotero.get("t:" + re.sub(r"[^a-z0-9]", "", (e.get("titre") or "").lower())[:40], "")})
    try:
        doc = pymupdf.open(p)
    except Exception:
        continue
    fin = False
    for num, page in enumerate(doc, 1):
        if fin:
            break
        texte = page.get_text()
        mref = re.search(r"\n\s*(References|REFERENCES|Bibliographie|Références|Literature Cited)\s*\n", texte)
        if mref and num > 2:
            texte, fin = texte[:mref.start()], True
        texte = re.sub(r"-\n(?=[a-z])", "", texte)
        texte = re.sub(r"\s+", " ", texte).strip()
        for k in range(0, len(texte), 650):
            bout = texte[k:k + 750]
            if len(bout) > 120:
                passages.append({"id": f"p:{aid}:{num}:{k}", "kind": "passage", "a": aid, "page": num, "texte": bout})
    doc.close()

# --- Bibliographies (vues Références / Carte / Explorer), produites par construire_references.py ---
B = None
f_vues = DATA / "references_vues.json"
if f_vues.exists():
    B = json.loads(f_vues.read_text(encoding="utf-8"))
    B["maj"] = f_vues.stat().st_mtime  # date de la dernière mise à jour du réseau (affichée dans la bulle des citations)
    lib = {}
    for x in fiches:
        if x["doi"]:
            lib.setdefault(x["doi"], {}).update(fiche=x["id"], theme=x["theme"], etoiles=x["etoiles"], pdf=x["pdf"], zotero=x["zotero"])
    for x in articles:
        if x["doi"]:
            e = lib.setdefault(x["doi"], {})
            e.setdefault("theme", x["theme"]); e.setdefault("pdf", x["pdf"]); e.setdefault("zotero", x["zotero"])
            e["pdf"] = e.get("pdf") or x["pdf"]
    B["lib"] = lib
def tableaux():
    """Les onglets du classeur « Tableaux de synthèse » (relu à chaque construction : la page suit les mises à jour).
    Chaque onglet : en-têtes, lignes (valeurs), couleur de fond de chaque ligne. Les formules (onglet Puissance)
    sont gardées telles quelles : la page refait le calcul en direct."""
    import openpyxl
    f = RACINE / "Tableaux de synthèse" / "Synthese_preuves_et_echelles.xlsx"
    if not f.exists():
        return {"fichier": "", "onglets": []}
    wb = openpyxl.load_workbook(f)
    onglets = []
    for ws in wb.worksheets:
        lignes, couleurs = [], []
        for row in ws.iter_rows():
            vals = [("" if c.value is None else c.value) for c in row]
            while vals and vals[-1] == "":
                vals.pop()
            vals = [v if isinstance(v, (int, float, str)) else str(v) for v in vals]
            lignes.append(vals)
            fg = row[0].fill.fgColor.rgb if row and row[0].fill and row[0].fill.fill_type == "solid" else None
            couleurs.append(fg[-6:] if isinstance(fg, str) and fg not in ("00000000",) else "")
        onglets.append({"nom": ws.title, "lignes": lignes, "couleurs": couleurs})
    return {"fichier": url_fichier(str(f.relative_to(RACINE))), "maj": f.stat().st_mtime, "onglets": onglets}


# Profil du chercheur pour la page (titre, thèmes, exemples de recherche, Zotero relié ou non, traduction)
PROFIL = {"titre": CONFIG.get("titre_bibliotheque", "Ma bibliothèque de recherche"), "themes": CONFIG.get("themes", []),
          "exemples": CONFIG.get("exemples_recherche", []), "zotero": bool(CONFIG.get("zotero_actif")),
          "discipline": CONFIG.get("discipline", ""), "sujet": CONFIG.get("sujet_court", ""),
          "langue": CONFIG.get("langue_traduction", "français"), "dico": CONFIG.get("dico_fr_en", {})}

f_veille = DATA / "veille_registre.json"  # bibliothèque annexe de la veille (copie de secours si la page est ouverte sans serveur)
V = json.loads(f_veille.read_text(encoding="utf-8")) if f_veille.exists() else {}
# citations dans le monde des articles de la veille (OpenAlex, cache de 7 jours ; sans réseau, on garde le cache)
try:
    import citations_veille
    try:
        cache_vc, _ = citations_veille.mettre_a_jour()
    except (Exception, SystemExit) as e:
        print("Citations de la veille : pas de mise à jour (", e, ") — on garde le dernier relevé.")
        cache_vc = citations_veille.lire_json(citations_veille.DEST, {})
    VC = citations_veille.pour_la_page(cache_vc)
except Exception as e:
    print("Citations de la veille indisponibles :", e)
    VC = {}
# Date d'ajout à la bibliothèque (tri « Ajoutés le plus récemment ») : Zotero, sinon file d'ajout, sinon date du PDF
ajout_zotero = dict(_requete_zotero("SELECT key, dateAdded FROM items"))
try:
    _file_aj = json.loads((DATA / "a_ajouter.json").read_text(encoding="utf-8"))
except Exception:
    _file_aj = {}
for x in fiches + articles:
    cle_x = x.get("cle") or x.get("doi") or ""
    d = ajout_zotero.get(x.get("zotero") or "") or (_file_aj.get(cle_x) or {}).get("ajoute_le") or ""
    if not d and x.get("pdf"):
        p = RACINE / urllib.parse.unquote(x["pdf"])
        d = dt.datetime.fromtimestamp(p.stat().st_ctime).strftime("%Y-%m-%d %H:%M:%S") if p.exists() else ""
    x["ajoute"] = str(d)[:19]
# Espaces (config.json « espaces ») : une bibliothèque par projet (thèse, étude…) dans la même page.
# Un article est dans un espace si sa notice Zotero est dans la collection de cet espace (ou ses sous-collections,
# sauf la Veille), ou s'il y a été ajouté depuis la page ; sinon il reste dans le premier espace (la thèse).
ESPACES = CONFIG.get("espaces") or []
if len(ESPACES) > 1:
    _coll = {k: (p, n) for k, p, n in _requete_zotero("""SELECT c.key, p.key, c.collectionName FROM collections c
        LEFT JOIN collections p ON c.parentCollectionID=p.collectionID""")}
    _veille = CONFIG.get("zotero_collection_veille_key")
    def _sous(cle, exclure):  # la collection et ses sous-collections (hors celles des autres espaces et de la veille)
        res, pile = set(), [cle]
        while pile:
            c = pile.pop(); res.add(c)
            pile += [k for k, (p, _) in _coll.items() if p == c and k not in exclure]
        return res
    try:  # sous-collections « Veille » des espaces (scripts/veille_espace.py) : jamais dans la bibliothèque
        _veilles_esp = {c.get("zotero_veille_key") for c in json.loads((DATA / "veille_espaces.json").read_text(encoding="utf-8")).values()}
    except Exception:
        _veilles_esp = set()
    cles_esp = {e["collection_key"] for e in ESPACES if e.get("collection_key")} | {_veille} | (_veilles_esp - {None})
    membres = {}
    for e in ESPACES:
        cs = _sous(e.get("collection_key", ""), cles_esp - {e.get("collection_key")})
        liste = "','".join(cs)
        doi_t, tit_t = set(), set()
        for doi, titre in _requete_zotero(f"""SELECT
            (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='DOI'),
            (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='title')
            FROM items i JOIN collectionItems ci USING(itemID) JOIN collections c USING(collectionID)
            WHERE c.key IN ('{liste}') AND i.itemID NOT IN (SELECT itemID FROM deletedItems)"""):
            if doi:
                doi_t.add(nettoyer_doi(doi))
            if titre:
                tit_t.add(re.sub(r"[^a-z0-9]", "", titre.lower())[:40])
        membres[e["id"]] = (doi_t, tit_t)
    def _titre_court(x):
        return re.sub(r"[^a-z0-9]", "", re.sub(r"^.*?\)\s*[—-]\s*", "", x.get("titre") or "").lower())[:40]
    for x in fiches + articles:
        cle_x = x.get("cle") or x.get("doi") or ""
        esp = [e["id"] for e in ESPACES if x.get("doi") in membres[e["id"]][0] or _titre_court(x) in membres[e["id"]][1]
               or (_file_aj.get(cle_x) or {}).get("espace") == e["id"]]
        x["espaces"] = esp or [ESPACES[0]["id"]]
donnees = json.dumps({"espaces": [{k: e.get(k) for k in ("id", "nom", "icone")} for e in ESPACES],
                      "fiches": fiches, "articles": articles, "passages": passages, "B": B, "V": V, "VC": VC, "T": tableaux(), "P": PROFIL}, ensure_ascii=False)
minisearch = (RACINE / "scripts" / "vendor" / "minisearch.min.js").read_text(encoding="utf-8")
gabarit = (RACINE / "scripts" / "recherche_gabarit.html").read_text(encoding="utf-8")
page = gabarit.replace("/*MINISEARCH*/", minisearch).replace("/*DONNEES*/", donnees.replace("</", "<\\/"))
DEST.write_text(page, encoding="utf-8")
print(f"-> {DEST} : {len(fiches)} fiches, {len(articles)} PDF, {len(passages)} passages "
      f"({DEST.stat().st_size / 1e6:.1f} Mo)")
