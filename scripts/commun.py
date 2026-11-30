"""Fonctions partagées : accès OpenAlex / Crossref, lecture (facultative) de la bibliothèque Zotero, réglages.
Tous les réglages propres au chercheur sont dans config.json (créé à l'installation, voir INSTALLATION.md)."""
import json
import pathlib
import re
import shutil
import sqlite3
import tempfile
import time

import requests

RACINE = pathlib.Path(__file__).resolve().parent.parent
DATA = RACINE / "data"
SORTIES = RACINE / "sorties"
_f_config = RACINE / "config.json"
if not _f_config.exists():
    raise SystemExit("config.json introuvable : l'outil n'est pas encore installé. Ouvrez ce dossier dans Claude Code "
                     "et dites « installe ma bibliothèque » (voir INSTALLATION.md).")
CONFIG = json.loads(_f_config.read_text(encoding="utf-8"))
ZOTERO_ACTIF = bool(CONFIG.get("zotero_actif"))  # le chercheur a choisi (ou non) de relier Zotero
try:  # clés secrètes : coffre du système (scripts/cles.py), jamais dans config.json
    import cles as _cles
    for _nom in _cles.CLES:
        CONFIG[_nom] = _cles.lire(_nom) or CONFIG.get(_nom, "")
except Exception:
    pass

def lire_json(nom, defaut=None):
    """Lit data/<nom> ; un fichier absent (installation neuve) ou abîmé vaut « vide » au lieu de tout arrêter."""
    try:
        return json.loads((DATA / nom).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {} if defaut is None else defaut


OPENALEX = "https://api.openalex.org"
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "bibliotheque-de-recherche/1.0"
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>,;]+", re.I)


def get_json(url, params=None, essais=4):
    params = dict(params or {})
    if CONFIG.get("openalex_api_key") and "openalex.org" in url:  # Crossref refuse ce paramètre (erreur 400)
        params["api_key"] = CONFIG["openalex_api_key"]
    for i in range(essais):
        try:
            r = SESSION.get(url, params=params, timeout=30)
            if r.status_code == 404:
                return None
            if r.status_code == 429:
                if "Insufficient budget" in r.text or "budget" in r.text.lower():
                    raise SystemExit("Quota OpenAlex du jour epuise (remise a zero a minuit UTC). "
                                     "Verifiez la cle OpenAlex (coffre Windows, scripts/cles.py) ou relancez demain.")
                time.sleep(2 + 3 * i)
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            time.sleep(1 + 2 * i)
    return None


def nettoyer_doi(doi):
    doi = doi.strip().rstrip(".").lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    # Coupe les caracteres colles au DOI dans les PDF (ex. "...897Group")
    m = re.match(r"(10\.\d{4,9}/[a-z0-9._()/:-]+?)(group|journal|abstract|keywords|received|article)?$", doi)
    return m.group(1) if m else doi


def oa_id(w):
    return (w or "").rsplit("/", 1)[-1]


def oa_par_ids(ids, champs=None):
    """Recupere des oeuvres OpenAlex par paquets de 50."""
    resultats = {}
    ids = [oa_id(i) for i in ids if i]
    for k in range(0, len(ids), 50):
        paquet = ids[k:k + 50]
        params = {"filter": "openalex_id:" + "|".join(paquet), "per-page": 50}
        if champs:
            params["select"] = champs
        js = get_json(f"{OPENALEX}/works", params)
        for w in (js or {}).get("results", []):
            resultats[oa_id(w["id"])] = w
    return resultats


def oa_par_dois(dois, champs=None):
    resultats = {}
    dois = [d for d in dois if d]
    for k in range(0, len(dois), 50):
        params = {"filter": "doi:" + "|".join(dois[k:k + 50]), "per-page": 50}
        if champs:
            params["select"] = champs
        js = get_json(f"{OPENALEX}/works", params)
        for w in (js or {}).get("results", []):
            resultats[(w.get("doi") or "").replace("https://doi.org/", "").lower()] = w
    return resultats


def sources_par_ids(ids):
    """Indicateurs des revues : h-index et citations moyennes a 2 ans."""
    resultats = {}
    ids = sorted({oa_id(i) for i in ids if i})
    for k in range(0, len(ids), 50):
        js = get_json(f"{OPENALEX}/sources", {
            "filter": "openalex_id:" + "|".join(ids[k:k + 50]), "per-page": 50,
            "select": "id,display_name,summary_stats,type,host_organization_name"})
        for s in (js or {}).get("results", []):
            resultats[oa_id(s["id"])] = s
    return resultats


def references_crossref(doi):
    """Secours si OpenAlex n'a pas la liste des references : Crossref."""
    js = get_json(f"https://api.crossref.org/works/{doi}")
    refs = ((js or {}).get("message") or {}).get("reference", [])
    return [r["DOI"].lower() for r in refs if r.get("DOI")]


def _requete_zotero(sql):
    if not ZOTERO_ACTIF:
        return []
    base = pathlib.Path(CONFIG.get("zotero_dossier") or pathlib.Path.home() / "Zotero") / "zotero.sqlite"
    if not base.exists():
        return []
    tmp = pathlib.Path(tempfile.mkdtemp()) / "z.sqlite"
    shutil.copy2(base, tmp)
    for ext in ("-wal", "-shm"):
        if base.with_name(base.name + ext).exists():
            shutil.copy2(base.with_name(base.name + ext), tmp.with_name(tmp.name + ext))
    try:
        con = sqlite3.connect(tmp)
        rows = con.execute(sql).fetchall()
        con.close()
        return rows
    except sqlite3.Error:
        return []


def titres_zotero_existants():
    """Titres (en minuscules) des documents non supprimes de Zotero : sert pour les livres sans DOI."""
    return {r[0].lower().strip() for r in _requete_zotero(
        """SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
           WHERE f.fieldName='title' AND d.itemID NOT IN (SELECT itemID FROM deletedItems)""") if r[0]}


def dois_zotero():
    """DOI deja presents dans la bibliotheque Zotero locale (lecture seule, sur une copie)."""
    if not ZOTERO_ACTIF:
        return set()
    base = pathlib.Path(CONFIG.get("zotero_dossier") or pathlib.Path.home() / "Zotero") / "zotero.sqlite"
    if not base.exists():
        return set()
    tmp = pathlib.Path(tempfile.mkdtemp()) / "z.sqlite"
    shutil.copy2(base, tmp)
    # Les derniers ajouts sont dans le journal -wal tant que Zotero est ouvert
    for ext in ("-wal", "-shm"):
        if base.with_name(base.name + ext).exists():
            shutil.copy2(base.with_name(base.name + ext), tmp.with_name(tmp.name + ext))
    try:
        con = sqlite3.connect(tmp)
        rows = con.execute("""SELECT v.value FROM itemData d JOIN fields f USING(fieldID)
                              JOIN itemDataValues v USING(valueID) WHERE f.fieldName='DOI'
                              AND d.itemID NOT IN (SELECT itemID FROM deletedItems)""").fetchall()
        con.close()
    except sqlite3.Error:
        return set()
    return {nettoyer_doi(r[0]) for r in rows if r[0]}


def _sans_accent(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", s or "") if unicodedata.category(ch) != "Mn")


# Thèmes du projet (config.json « themes ») : toute écriture (avec ou sans accent) -> nom affiché
THEMES = {}
for _t in CONFIG.get("themes", []):
    THEMES[_t] = _t
    THEMES[_sans_accent(_t)] = _t
THEMES.setdefault("Methodologie", "Méthodologie")


def marqueurs(c):
    """3 familles de marqueurs Zotero : Thème, intérêt pour le projet (étoiles), Design."""
    tags = []
    if c.get("thematique"):
        tags.append("Thème : " + THEMES.get(c["thematique"], c["thematique"]))
    if c.get("pertinence_projet"):
        n = int(c["pertinence_projet"])
        tags.append("Projet " + "★" * n + "☆" * (5 - n))
    if c.get("design_court"):
        tags.append("Design : " + c["design_court"])
    return tags


def auteurs_courts(w, n=3):
    noms = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
    if len(noms) > n:
        return ", ".join(noms[:n]) + " et al."
    return ", ".join(noms)


def revue(w):
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    return src.get("display_name") or "", oa_id(src.get("id"))
