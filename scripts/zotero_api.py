"""Mise a jour de la bibliotheque Zotero via l'API web (cle dans config.json : zotero_api_key).
Pour chaque article qui a une fiche (corpus + references) :
  - marqueurs : retire les anciens marqueurs de l'agent, pose Thème / Projet ★ / Design (+ À lire rapidement) ;
  - note : met a la corbeille l'ancienne note de l'agent, ajoute la fiche a jour ;
  - PDF : joint le PDF s'il est dans articles/ ou articles_references/ et pas deja joint ;
  - doublons : garde l'exemplaire le plus ancien (le tien), l'ajoute a la collection de l'agent,
    met les copies creees par l'agent a la corbeille (rien n'est supprime definitivement).
Par defaut : MODE TEST (affiche ce qui serait fait). Ajouter --appliquer pour executer.
Usage : py scripts/zotero_api.py [--appliquer] [--doi 10.xxxx/yyyy]
"""
import hashlib
import json
import pathlib
import re
import sys
import time

import requests

from commun import CONFIG, DATA, RACINE, SORTIES, marqueurs, nettoyer_doi
from commun import lire_json  # noqa: E402

APPLIQUER = "--appliquer" in sys.argv
SEUL = sys.argv[sys.argv.index("--doi") + 1].lower() if "--doi" in sys.argv else None
from commun import ZOTERO_ACTIF
if not ZOTERO_ACTIF:
    print("Zotero n'est pas relié à cette bibliothèque (config.json « zotero_actif »). Rien à faire.")
    sys.exit(0)
CLE = CONFIG.get("zotero_api_key", "")
if not CLE or "COLLE" in CLE:
    sys.exit("Cle Zotero absente : lancez « py scripts/cles.py enregistrer zotero_api_key » (c'est vous qui la collez).")
BASE = f"https://api.zotero.org/users/{CONFIG['zotero_user_id']}"
COLL = CONFIG["zotero_collection_key"]
H = {"Zotero-API-Key": CLE, "Zotero-API-Version": "3"}
ANCIENS = re.compile(r"^(1-Theme|1b-Sous-theme|2-Population|3-Design|4-Pertinence|Agent - |Thème : |Thèse [★☆]|Projet [★☆]|Design : )")
MARQUE_NOTE = ("Référence APA", "Pourquoi le lire")
DEBUT_AGENT = CONFIG.get("date_installation", "2000-01-01")


def api(methode, chemin, **kw):
    for essai in range(5):
        r = requests.request(methode, BASE + chemin, headers={**H, **kw.pop("headers", {})}, timeout=60, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(int(r.headers.get("Retry-After", 2 + 3 * essai)))
            continue
        if "Backoff" in r.headers:
            time.sleep(int(r.headers["Backoff"]))
        return r
    return r


def tous(chemin, params=None):
    out, start = [], 0
    while True:
        r = api("GET", chemin, params={**(params or {}), "limit": 100, "start": start})
        r.raise_for_status()
        lot = r.json()
        out += lot
        if len(lot) < 100:
            return out
        start += 100


def md_vers_html(md):
    import html as h
    lignes = []
    for l in h.escape(md).split("\n"):
        l = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", l)
        l = re.sub(r"\*(.+?)\*", r"<i>\1</i>", l)
        if l.startswith("|"):
            c = [x.strip() for x in l.strip("|").split("|")]
            if set("".join(c)) <= set("-: "):
                continue
            l = "<b>" + c[0] + "</b> : " + " | ".join(c[1:]) + "<br/>"
        elif l.startswith("# "):
            l = f"<h1>{l[2:]}</h1>"
        elif l.startswith("## "):
            l = f"<h2>{l[3:]}</h2>"
        elif l.lstrip().startswith("- "):
            l = f"• {l.lstrip()[2:]}<br/>"
        elif not l.strip():
            continue
        else:
            l = f"<p>{l}</p>"
        lignes.append(l)
    return "".join(lignes)


# --- Ce qu'on veut dans Zotero -----------------------------------------------------------
fiches = {}
for f in (SORTIES / "fiches").glob("*.md"):
    t = f.read_text(encoding="utf-8")
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", t)
    if m:
        fiches[nettoyer_doi(m.group(1))] = t
# Fiches sans DOI (rapports, littérature grise, chapitres) : clé du suivi (ex. « sansdoi:… »)
_suivi = json.loads((DATA / "suivi_fiches.json").read_text(encoding="utf-8")) if (DATA / "suivi_fiches.json").exists() else {}
for _k, _v in _suivi.items():
    _f = SORTIES / "fiches" / str(_v.get("fiche") or "")
    if not _k.startswith("10.") and _v.get("fiche") and _f.is_file():
        fiches.setdefault(_k, _f.read_text(encoding="utf-8"))
classement = lire_json("classement.json")
corpus = lire_json("corpus.json")
cl_doi = {nettoyer_doi(w.get("doi") or ""): classement.get(w["fichier"], {}) for w in corpus.values()}
cl_doi.update(lire_json("classement_refs.json"))
pdfs = {}
for dossier in (RACINE / "articles_references", RACINE / "articles"):
    for p in dossier.glob("*.pdf"):
        pdfs[p.stem.lower()] = p
corpus_pdf = {nettoyer_doi(w.get("doi") or ""): RACINE / "articles" / "" for w in corpus.values()}


INDEX_PDF = lire_json("pdf_index.json") if (DATA / "pdf_index.json").exists() else {}


def pdf_de(doi):
    """Chemin du PDF rangé par thème (data/pdf_index.json, tenu à jour par ranger_pdf.py)."""
    e = INDEX_PDF.get(doi)
    if e and (RACINE / e["chemin"]).exists():
        return RACINE / e["chemin"]
    return None


# --- Ce qu'il y a dans Zotero ------------------------------------------------------------
print("Lecture de la bibliotheque Zotero...")
tous_items = tous("/items/top", {"includeTrashed": 0})
items = [i for i in tous_items if i["data"].get("DOI")]
par_doi = {}
for it in items:
    par_doi.setdefault(nettoyer_doi(it["data"]["DOI"]), []).append(it)
# Documents sans DOI : reliés par la file d'ajout (clé Zotero notée) ou par leur titre exact (index des PDF)
par_cle = {i["key"]: i for i in tous_items}
_file = json.loads((DATA / "a_ajouter.json").read_text(encoding="utf-8")) if (DATA / "a_ajouter.json").exists() else {}
par_titre = {}
for it in tous_items:
    par_titre.setdefault((it["data"].get("title") or "").strip().lower(), []).append(it)
for _k in [k for k in fiches if not k.startswith("10.")]:
    _z = (_file.get(_k) or {}).get("zotero_key")
    if _z in par_cle:
        par_doi[_k] = [par_cle[_z]]
    elif (INDEX_PDF.get(_k) or {}).get("titre"):
        par_doi[_k] = par_titre.get(INDEX_PDF[_k]["titre"].strip().lower(), [])

cibles = sorted(set(fiches) | {d for d in cl_doi if d in par_doi})
if SEUL:
    cibles = [SEUL]
journal = []
for doi in cibles:
    exemplaires = sorted(par_doi.get(doi, []), key=lambda i: i["data"]["dateAdded"])
    if not exemplaires:
        continue
    # On ne touche JAMAIS aux exemplaires du chercheur : seules les copies ajoutees par l'agent
    # (a partir de la date d'installation de l'outil) peuvent aller a la corbeille.
    originaux = [e for e in exemplaires if e["data"]["dateAdded"] < DEBUT_AGENT]
    agent = [e for e in exemplaires if e["data"]["dateAdded"] >= DEBUT_AGENT]
    garde = originaux[0] if originaux else agent[0]
    copies = [e for e in agent if e is not garde]
    d = garde["data"]
    c = cl_doi.get(doi, {})
    actions = []

    # 1. marqueurs
    tags = [t for t in d.get("tags", []) if not ANCIENS.match(t["tag"])]
    for t in marqueurs(c) + [t["tag"] for cp in copies for t in cp["data"].get("tags", [])
                             if t["tag"] in ("À lire rapidement", "Wishlist", "Lu")]:
        if t not in [x["tag"] for x in tags]:
            tags.append({"tag": t})
    colls = list(dict.fromkeys(d.get("collections", []) + [COLL]))
    if {t["tag"] for t in tags} != {t["tag"] for t in d.get("tags", [])} or set(colls) != set(d.get("collections", [])):
        actions.append(("maj", f"marqueurs {[t['tag'] for t in tags]} ; collection agent"))
        if APPLIQUER:
            r = api("PATCH", f"/items/{garde['key']}", json={"tags": tags, "collections": colls},
                    headers={"If-Unmodified-Since-Version": str(garde["version"])})
            if r.status_code != 204:
                actions.append(("ERREUR", f"maj {r.status_code} {r.text[:120]}"))

    # 2. notes : ancienne note de l'agent -> corbeille ; nouvelle fiche
    enfants = tous(f"/items/{garde['key']}/children")
    notes_agent = [n for n in enfants if n["data"]["itemType"] == "note"
                   and any(m in n["data"].get("note", "") for m in MARQUE_NOTE)]
    # fiche au format actuel = contient « Résumé » et « Question(s) de recherche »
    actuelles = sorted([n for n in notes_agent if "Résumé" in n["data"].get("note", "")
                        and "Question(s) de recherche" in n["data"].get("note", "")],
                       key=lambda n: n["data"].get("dateAdded", ""), reverse=True)
    # la note n'est gardée que si elle porte l'empreinte de la version actuelle de la fiche
    empreinte = hashlib.sha1(fiches[doi].encode("utf-8")).hexdigest()[:10] if doi in fiches else None
    garder_note = next((n for n in actuelles if empreinte and f"Version de la fiche : {empreinte}"
                        in n["data"].get("note", "")), None)
    if "--forcer-notes" in sys.argv:
        garder_note = None
    if doi not in fiches:
        a_jeter = []  # pas de fiche : on ne touche pas aux notes existantes
    else:
        a_jeter = [n for n in notes_agent if n is not garder_note]
    for n in a_jeter:
        actions.append(("corbeille", f"ancienne note {n['key']}"))
        if APPLIQUER:
            api("PATCH", f"/items/{n['key']}", json={"deleted": 1},
                headers={"If-Unmodified-Since-Version": str(n["version"])})
    if doi in fiches and not garder_note:
        actions.append(("note", "fiche de lecture a jour"))
        if APPLIQUER:
            api("POST", "/items", json=[{"itemType": "note", "parentItem": garde["key"],
                                          "note": md_vers_html(fiches[doi]) +
                                          f"<p><i>Version de la fiche : {empreinte}</i></p>",
                                          "tags": [], "collections": []}])
    elif doi not in fiches and c.get("pourquoi") and not any(
            "Pourquoi le lire" in n["data"].get("note", "") for n in enfants):
        actions.append(("note", "« pourquoi le lire » (pas encore de fiche)"))
        if APPLIQUER:
            api("POST", "/items", json=[{"itemType": "note", "parentItem": garde["key"],
                                          "note": f"<p><b>Pourquoi le lire</b> : {c['pourquoi']}</p>",
                                          "tags": [], "collections": []}])

    # 3. PDF
    # pieces jointes vides laissees par un envoi interrompu -> corbeille
    for n in enfants:
        nd = n["data"]
        if nd["itemType"] == "attachment" and nd.get("linkMode") == "imported_file" and nd.get("title") == "PDF" \
                and not nd.get("md5") and nd.get("dateAdded", "") >= DEBUT_AGENT:
            actions.append(("corbeille", f"piece jointe vide {n['key']}"))
            if APPLIQUER:
                api("PATCH", f"/items/{n['key']}", json={"deleted": 1},
                    headers={"If-Unmodified-Since-Version": str(n["version"])})
    p = pdf_de(doi)
    # liens vers un PDF de l'agent devenus invalides (fichiers rangés par thème) -> nouveau chemin
    for n in enfants:
        nd = n["data"]
        if nd["itemType"] == "attachment" and nd.get("linkMode") == "linked_file" and p \
                and not pathlib.Path(nd.get("path") or "").exists() and nd.get("path") != str(p.resolve()):
            actions.append(("relien", f"{pathlib.Path(nd.get('path') or '').name} -> {p.relative_to(RACINE)}"))
            if APPLIQUER:
                api("PATCH", f"/items/{n['key']}", json={"path": str(p.resolve())},
                    headers={"If-Unmodified-Since-Version": str(n["version"])})
    a_pdf = any(n["data"]["itemType"] == "attachment" and n["data"].get("contentType") == "application/pdf"
                and (n["data"].get("md5") or n["data"].get("linkMode") == "linked_file") for n in enfants)
    if p and not a_pdf and CONFIG.get("zotero_pdf_mode", "lien") == "lien":
        # Stockage en ligne plein (300 Mo) : on cree un LIEN vers le PDF du dossier de l'agent
        actions.append(("pdf-lien", p.name))
        if APPLIQUER:
            api("POST", "/items", json=[{"itemType": "attachment", "parentItem": garde["key"],
                                          "linkMode": "linked_file", "title": "PDF (dossier de l'agent)",
                                          "contentType": "application/pdf", "path": str(p.resolve()),
                                          "tags": [], "relations": {}}])
    elif p and not a_pdf:
        actions.append(("pdf", p.name))
        if APPLIQUER:
            octets = p.read_bytes()
            r = api("POST", "/items", json=[{"itemType": "attachment", "parentItem": garde["key"],
                                              "linkMode": "imported_file", "title": "PDF", "contentType": "application/pdf",
                                              "filename": p.name, "tags": [], "relations": {}}])
            cle_pj = r.json()["successful"]["0"]["key"]
            r = api("POST", f"/items/{cle_pj}/file", headers={"If-None-Match": "*",
                    "Content-Type": "application/x-www-form-urlencoded"},
                    data={"md5": hashlib.md5(octets).hexdigest(), "filename": p.name,
                          "filesize": len(octets), "mtime": int(p.stat().st_mtime * 1000)})
            if r.status_code != 200:
                actions.append(("ERREUR", f"PDF refuse par Zotero ({r.status_code}) : {r.text[:150]}"))
                api("DELETE", f"/items/{cle_pj}", headers={"If-Unmodified-Since-Version": str(
                    api("GET", f"/items/{cle_pj}").json()["version"])})  # retire la piece jointe vide
                auth = {"exists": True}
            else:
                auth = r.json()
            if not auth.get("exists"):
                requests.post(auth["url"], data=auth["prefix"].encode("latin-1") + octets + auth["suffix"].encode("latin-1"),
                              headers={"Content-Type": auth["contentType"]}, timeout=120)
                api("POST", f"/items/{cle_pj}/file", headers={"If-None-Match": "*",
                    "Content-Type": "application/x-www-form-urlencoded"}, data={"upload": auth["uploadKey"]})

    # 4. doublons crees par l'agent -> corbeille
    for cp in copies:
        actions.append(("corbeille", f"doublon {cp['key']} ajoute le {cp['data']['dateAdded'][:10]}"))
        if APPLIQUER:
            api("PATCH", f"/items/{cp['key']}", json={"deleted": 1},
                headers={"If-Unmodified-Since-Version": str(cp["version"])})

    if actions:
        journal.append((doi, d.get("title", "")[:70], actions))

for doi, titre, actions in journal:
    print(f"\n{titre}  ({doi})")
    for a, detail in actions:
        print(f"   - {a:9} {detail}")
print(f"\n{len(journal)} documents concernes. " + ("Modifications APPLIQUEES." if APPLIQUER else
      "MODE TEST : rien n'a ete modifie (ajouter --appliquer)."))
