"""Envoie des articles directement dans Zotero (application ouverte, sans cle),
par le meme canal que l'extension Zotero du navigateur.
Les articles arrivent dans la collection SELECTIONNEE dans Zotero, avec marqueurs + fiche en note.
Les articles dont le DOI est deja dans Zotero sont ignores (pas de doublon).

Usage : py scripts/envoyer_zotero.py corpus      -> les articles lus (avec fiches et classement)
        py scripts/envoyer_zotero.py priorite    -> les references "a lire en priorite"
        py scripts/envoyer_zotero.py veille      -> les nouveaux articles de la derniere veille
        ajouter --test pour voir ce qui serait envoye sans rien envoyer
"""
import html
import json
import re
import sys
import uuid

import openpyxl
import requests

from commun import (CONFIG, DATA, SORTIES, dois_zotero, marqueurs, nettoyer_doi, oa_par_dois, revue,
                    titres_zotero_existants)
from commun import ZOTERO_ACTIF  # noqa: E402

if not ZOTERO_ACTIF:
    sys.exit("Zotero n'est pas relié à cette bibliothèque : utilisez plutôt les fichiers .ris de sorties/ "
             "(importables dans n'importe quel logiciel de références).")

ZOTERO = "http://127.0.0.1:23119/connector"
quoi = next((a for a in sys.argv[1:] if not a.startswith("--")), "corpus")
test = "--test" in sys.argv
forcer = "--forcer" in sys.argv   # renvoie meme si le DOI est deja dans Zotero (puis fusionner les doublons)


def createurs(noms):
    out = []
    for n in noms:
        n = n.strip()
        if not n:
            continue
        prenom, _, nom = n.rpartition(" ")
        out.append({"firstName": prenom, "lastName": nom or n, "creatorType": "author"})
    return out


def md_vers_html(md):
    lignes = []
    for l in html.escape(md).split("\n"):
        l = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", l)
        l = re.sub(r"\*(.+?)\*", r"<i>\1</i>", l)
        if l.startswith("|"):  # tableau markdown -> "Clé : valeur"
            cellules = [x.strip() for x in l.strip("|").split("|")]
            if set("".join(cellules)) <= set("-: ") or cellules == ["Classement", ""]:
                continue
            l = f"<b>{cellules[0]}</b> : {' | '.join(cellules[1:])}<br/>"
        elif l.startswith("# "):
            l = f"<h1>{l[2:]}</h1>"
        elif l.startswith("## "):
            l = f"<h2>{l[3:]}</h2>"
        elif l.startswith("- "):
            l = f"• {l[2:]}<br/>"
        elif not l.strip():
            continue
        else:
            l = f"<p>{l}</p>"
        lignes.append(l)
    return "".join(lignes)


def article(titre, auteurs, annee, revue, doi, tags, note=None, resume=None, type_doc="journalArticle"):
    it = {"itemType": type_doc, "id": uuid.uuid4().hex[:8], "title": titre or "",
          "creators": createurs(auteurs), "date": str(annee or ""),
          "DOI": doi or "", "url": f"https://doi.org/{doi}" if doi else "",
          "tags": [{"tag": t} for t in tags], "notes": [{"note": note}] if note else []}
    if type_doc == "journalArticle":
        it["publicationTitle"] = revue or ""
    elif type_doc == "bookSection":
        it["bookTitle"] = revue or ""
    else:
        it["publisher"] = revue or ""
        it.pop("DOI")
    if resume:
        it["abstractNote"] = resume
    return it


# --- Construire la liste ------------------------------------------------------------------
items = []
if quoi == "corpus":
    corpus = json.loads((DATA / "corpus.json").read_text(encoding="utf-8"))
    classement = json.loads((DATA / "classement.json").read_text(encoding="utf-8"))
    fiches = [f.read_text(encoding="utf-8") for f in (SORTIES / "fiches").glob("*.md")]
    for w in corpus.values():
        doi = nettoyer_doi(w.get("doi") or "")
        c = classement.get(w["fichier"], {})
        tags = marqueurs(c)
        fiche = next((f for f in fiches if doi and doi in f.lower()), None)
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "")
        items.append(article(w.get("title"), [a["author"]["display_name"] for a in w.get("authorships", [])],
                             w.get("publication_year"), src, doi, tags, md_vers_html(fiche) if fiche else None))
elif quoi == "priorite":
    wb = openpyxl.load_workbook(SORTIES / "Revue_litterature.xlsx", read_only=True)
    lignes = list(wb["A lire en priorite"].iter_rows(values_only=True))[1:]
    complets = oa_par_dois([r[7] for r in lignes if r[7]], "doi,authorships,primary_location,type,abstract_inverted_index")
    f_cl = DATA / "classement_refs.json"
    cl_refs = json.loads(f_cl.read_text(encoding="utf-8")) if f_cl.exists() else {}
    for score, freq, auteurs, annee, titre, nom_revue, cit, doi, _ in lignes:
        w = complets.get((doi or "").lower())
        c = cl_refs.get((doi or titre or "").lower(), {})
        noms = c.get("auteurs") or ([a["author"]["display_name"] for a in w["authorships"] if a.get("author")] if w
                                    else (auteurs or "").replace(" et al.", "").split(", "))
        type_doc = c.get("type") or {"book": "book", "book-chapter": "bookSection"}.get((w or {}).get("type"), "journalArticle")
        tags = marqueurs(c) + (["À lire rapidement"] if c.get("a_lire_rapidement") else [])
        note = (f"<p><b>Pourquoi le lire</b> : {html.escape(c['pourquoi'])}</p>" if c.get("pourquoi") else "")
        note += f"<p>Cité par {freq} des articles de ton corpus (score de poids : {score}/100).</p>"
        inv = (w or {}).get("abstract_inverted_index") or {}
        resume = " ".join(m for _, m in sorted((p, m) for m, ps in inv.items() for p in ps)) or None
        items.append(article(c.get("titre") or titre, noms, c.get("annee") or annee,
                             c.get("revue", (revue(w)[0] if w else None) or nom_revue),
                             None if c.get("doi_faux") else doi, tags, note, resume, type_doc))
elif quoi == "classes":
    # toutes les références classées dans data/classement_refs.json (socle, élargissement…)
    cl_refs = json.loads((DATA / "classement_refs.json").read_text(encoding="utf-8"))
    dois = [d for d in cl_refs if d.startswith("10.") and not cl_refs[d].get("doi_faux")]
    complets = oa_par_dois(dois, "doi,title,authorships,publication_year,primary_location,type,abstract_inverted_index")
    fiches_md = {f.read_text(encoding="utf-8"): f for f in (SORTIES / "fiches").glob("*.md")}
    for doi in dois:
        c, w = cl_refs[doi], complets.get(doi)
        if not w:
            continue
        fiche = next((t for t in fiches_md if doi in t.lower()), None)
        tags = marqueurs(c) + (["À lire rapidement"] if c.get("a_lire_rapidement") else [])
        note = md_vers_html(fiche) if fiche else (f"<p><b>Pourquoi le lire</b> : {html.escape(c['pourquoi'])}</p>" if c.get("pourquoi") else None)
        inv = w.get("abstract_inverted_index") or {}
        resume = " ".join(m for _, m in sorted((p, m) for m, ps in inv.items() for p in ps)) or None
        type_doc = {"book": "book", "book-chapter": "bookSection"}.get(w.get("type"), "journalArticle")
        items.append(article(w.get("title"), [a["author"]["display_name"] for a in w["authorships"] if a.get("author")],
                             w.get("publication_year"), revue(w)[0], doi, tags, note, resume, type_doc))
elif quoi == "veille":
    fichiers = sorted((SORTIES / "veille").glob("veille_*.xlsx"))
    if not fichiers:
        sys.exit("Aucune veille trouvee : lancez d'abord py scripts/veille.py")
    f = fichiers[-1]
    # Si Claude a fait le tri (tri_<date>.md), on n'envoie que les DOI qu'il a retenus
    tri = SORTIES / "veille" / f.name.replace("veille_", "tri_").replace(".xlsx", ".md")
    retenus = None
    if tri.exists():
        t = tri.read_text(encoding="utf-8").lower()
        t = t.split("hors sujet")[0]
        retenus = set(re.findall(r"10\.\d{4,9}/[^\s|)]+", t))
    date = f.stem.replace("veille_", "")
    f_cl = DATA / "classement_refs.json"
    cl_refs = json.loads(f_cl.read_text(encoding="utf-8")) if f_cl.exists() else {}
    lignes = [r for r in list(openpyxl.load_workbook(f, read_only=True).active.iter_rows(values_only=True))[1:]
              if retenus is None or (r[10] or "").lower() in retenus]
    complets = oa_par_dois([r[10] for r in lignes if r[10]], "doi,authorships")
    for score, d, auteurs, titre, nom_revue, cit, pourquoi, mots, oa, resume, doi, lien in lignes:
        c = cl_refs.get((doi or "").lower(), {})
        w = complets.get((doi or "").lower())
        noms = ([a["author"]["display_name"] for a in w["authorships"] if a.get("author")] if w
                else (auteurs or "").replace(" et al.", "").split(", "))
        tags = (marqueurs(c) + (["À lire rapidement"] if c.get("a_lire_rapidement") else [])
                if c else ["À trier"]) + [f"Veille {date}"]
        note = f"<p><b>Pourquoi le lire</b> : {html.escape(c['pourquoi'])}</p>" if c.get("pourquoi") else None
        items.append(article(titre, noms, (d or "")[:4], nom_revue, doi, tags, note, resume=resume))
    # Découverte « façon Research Rabbit » du même mois (seulement les articles retenus dans le tri)
    fd = SORTIES / "veille" / f"decouverte_{date}.xlsx"
    if fd.exists() and retenus is not None:
        deja = {(i.get("DOI") or "").lower() for i in items}
        lignes_d = list(openpyxl.load_workbook(fd, read_only=True).active.iter_rows(values_only=True))[1:]
        choisies = [r for r in lignes_d if r[7] and r[7].lower() in retenus and r[7].lower() not in deja]
        complets_d = oa_par_dois([r[7] for r in choisies], "doi,authorships")
        for piste, score, titre, auteurs, annee, nom_revue, cit, doi, lien, relie in choisies:
            c = cl_refs.get(doi.lower(), {})
            w = complets_d.get(doi.lower())
            noms = ([a["author"]["display_name"] for a in w["authorships"] if a.get("author")] if w
                    else (auteurs or "").replace(" et al.", "").split(", "))
            tags = (marqueurs(c) if c else ["À trier"]) + [f"Veille {date}", "Découverte réseau"]
            note = f"<p><b>Découverte dans le réseau de ta bibliothèque</b> ({html.escape(piste)}) : reliée à {score} de tes articles ({html.escape(relie or '')}).</p>"
            items.append(article(titre, noms, str(annee or ""), nom_revue, doi, tags, note))
else:
    sys.exit(__doc__)

deja = dois_zotero()
titres_zotero = titres_zotero_existants()


def present(i):
    return bool((i.get("DOI") and nettoyer_doi(i["DOI"]) in deja) or i["title"].lower().strip() in titres_zotero)


a_envoyer = items if forcer else [i for i in items if not present(i)]
n_deja = sum(1 for i in items if present(i))
print(f"{len(items)} articles, dont {n_deja} deja dans Zotero -> {len(a_envoyer)} a envoyer"
      + (" (--forcer : doublons a fusionner ensuite dans Zotero)" if forcer and n_deja else ""))

# --- Verifier Zotero et la collection cible -----------------------------------------------
try:
    sel = requests.post(f"{ZOTERO}/getSelectedCollection", json={}, timeout=10).json()
except requests.RequestException:
    sys.exit("Zotero n'est pas ouvert : ouvrez Zotero puis relancez.")
voulue = CONFIG.get("zotero_collection")
cible_id, cible = None, sel.get("name") or sel.get("libraryName") or "?"
if voulue:
    trouve = [t for t in sel.get("targets", []) if t["name"] == voulue]
    if not trouve:
        sys.exit(f"Collection '{voulue}' (config.json) introuvable dans Zotero.")
    cible_id, cible = trouve[0]["id"], voulue
    print(f"Collection de destination (config.json) : {cible}")
else:
    print(f"Collection selectionnee dans Zotero : {cible}  (bibliotheque : {sel.get('libraryName')})")
for i in a_envoyer:
    print(f"  - {i['date']} {i['title'][:85]}")
if test or not a_envoyer:
    print("(mode test : rien n'a ete envoye)" if test else "Rien a envoyer.")
    sys.exit()

session = uuid.uuid4().hex
for k in range(0, len(a_envoyer), 10):
    sid = session + str(k)
    r = requests.post(f"{ZOTERO}/saveItems", timeout=60,
                      json={"sessionID": sid, "uri": "https://openalex.org", "items": a_envoyer[k:k + 10]})
    if r.status_code not in (200, 201):
        sys.exit(f"Erreur Zotero ({r.status_code}) : {r.text[:300]}")
    if cible_id:  # deplace les articles dans la collection voulue (comme le menu de l'extension navigateur)
        r = requests.post(f"{ZOTERO}/updateSession", timeout=60, json={"sessionID": sid, "target": cible_id})
        if r.status_code not in (200, 201):
            print(f"Attention : articles ajoutes mais pas deplaces dans '{cible}' ({r.status_code} {r.text[:200]})")
print(f"\n{len(a_envoyer)} articles ajoutes dans Zotero, collection : {cible}")
