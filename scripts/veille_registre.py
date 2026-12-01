"""Bibliothèque annexe de la VEILLE : les articles retenus par les veilles restent ici tant que le chercheur ne les a pas
ajoutés à sa bibliothèque (ou écartés). Registre : data/veille_registre.json. Zotero (si relié) : collection « Veille ».

RÈGLES DE GESTION
1. Entrée : seuls les articles retenus par le tri mensuel (« À lire absolument », « À garder ») entrent, avec la date
   de la veille, la provenance, la justification du tri et une pertinence ESTIMÉE sur le résumé (4 = à lire
   absolument, 3 = à garder). Les « Hors sujet » n'entrent pas. Un article déjà dans la bibliothèque n'entre pas.
2. Limite : 20 articles « en veille » au maximum (config.json : veille_max). Après chaque import, les mieux placés
   restent (« À lire absolument » d'abord, puis les veilles les plus récentes) ; les autres passent « mis de côté » :
   retirés de la collection Zotero Veille (corbeille s'ils ont été créés par l'agent, recréés s'ils reviennent),
   gardés dans le registre (jamais reproposés par une veille), visibles dans l'onglet « Mis de côté », d'où
   « Remettre en veille » ou « Ajouter à ma bibliothèque » restent possibles.
   Durée : un article reste « en veille » sans limite de temps, jusqu'à une décision du chercheur. Après 6 mois, il est
   seulement signalé « ancien » dans la vue Veille (jamais supprimé automatiquement).
3. Décisions du chercheur (clic droit ou boutons dans la bibliothèque, vue « 📡 Veille ») :
   - « Ajouter à ma bibliothèque » -> statut « à intégrer » : le PDF en accès libre est cherché tout de suite
     (articles/_nouveaux) ; sinon l'article passe en tête de « A telecharger (acces universite).md ».
   - « Écarter » -> statut « écarté » : retiré de la collection Zotero Veille (mis à la corbeille Zotero s'il a été
     créé par l'agent, récupérable 30 jours) ; il reste dans le registre pour ne jamais être reproposé.
   - « Remettre en veille » annule une décision.
4. Intégration (faite par Claude, workflow « nouveaux articles » du CLAUDE.md, rien n'est sauté) : PDF vérifié
   (bon article, complet), fiche de lecture vérifiée (verifier_fiches.py), classement.json (thème, design, pertinence
   ★ réelle pour le projet), synthese_preuves.json, hypotheses_preuves.json si besoin, ranger_pdf.py, puis
   zotero_api.py. Dès que l'article est dans la bibliothèque (pdf_index ou fiche), il passe « intégré » tout seul :
   il quitte la collection Zotero Veille et rejoint la collection du projet.
5. Zotero : chaque article en veille est dans la collection « Veille », avec les marqueurs « Veille <date> » et
   « Veille : à lire absolument » / « Veille : à garder ». Seul ce qui concerne la veille est touché.

Usage :
  py scripts/veille_registre.py importer sorties/veille/tri_<date>.md   (après le tri mensuel)
  py scripts/veille_registre.py plafonner                               (limite à 20 en veille)
  py scripts/veille_registre.py zotero [--test]                        (aligne Zotero sur le registre)
  py scripts/veille_registre.py etat                                    (résumé ; liste des « à intégrer »)
  py scripts/veille_registre.py pdf                                     (cherche les PDF libres des « à intégrer »)
"""
import datetime as dt
import json
import pathlib
import re
import sys
import threading
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from commun import CONFIG, DATA, RACINE, SESSION, SORTIES, _requete_zotero, auteurs_courts, nettoyer_doi, oa_par_dois, revue  # noqa: E402
from commun import lire_json  # noqa: E402

REG = DATA / "veille_registre.json"
VERROU = threading.Lock()
BASE = f"https://api.zotero.org/users/{CONFIG.get('zotero_user_id')}"
NOM_COLLECTION = "Veille"
PARENT = CONFIG.get("zotero_parent_veille", "")  # collection parente de « Veille » (vide = au premier niveau)
DEBUT_AGENT = CONFIG.get("date_installation", "2000-01-01")  # avant : documents du chercheur, jamais à la corbeille
STATUTS = {"en_veille", "a_integrer", "integre", "ecarte", "reserve"}
VEILLE_MAX = int(CONFIG.get("veille_max", 20))
PDF_DIR = RACINE / "articles" / "_nouveaux"


# ---------- stockage --------------------------------------------------------------------------
def charger():
    try:
        return json.loads(REG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def enregistrer(reg):
    tmp = REG.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(REG)


def dans_bibliotheque():
    """DOI des articles de la bibliothèque (PDF rangé ou fiche)."""
    dois = set()
    try:
        dois |= {k for k in lire_json("pdf_index.json") if k.startswith("10.")}
    except Exception:
        pass
    for f in (SORTIES / "fiches").glob("*.md"):
        m = re.search(r"https://doi\.org/(10\.\S+?)[\s)*]", f.read_text(encoding="utf-8")[:3000] + " ")
        if m:
            dois.add(m.group(1).rstrip(".").lower())
    return dois


# ---------- 1. importer un tri ---------------------------------------------------------------
def importer(tri):
    tri = pathlib.Path(tri)
    date = re.search(r"\d{4}-\d{2}-\d{2}", tri.name).group(0)
    texte = tri.read_text(encoding="utf-8")
    biblio = dans_bibliotheque()
    reg = charger()
    nouveaux, groupe, entetes = [], None, None
    for l in texte.splitlines():
        if l.startswith("## "):
            t = l.lower()
            groupe = "À lire absolument" if "absolument" in t else "À garder" if "garder" in t else None
            entetes = None
            continue
        if not groupe or not l.startswith("|"):
            continue
        cellules = [c.strip() for c in l.strip().strip("|").split("|")]
        if entetes is None:
            entetes = [c.lower() for c in cellules]
            continue
        if set(l.replace("|", "").strip()) <= set("-: "):
            continue
        ligne = dict(zip(entetes, cellules))
        brut = " ".join(cellules)
        m = re.search(r"10\.\d{4,9}/[^\s|)]+", brut)
        doi = nettoyer_doi(m.group(0)) if m else ""
        lien = (re.search(r"https?://\S+", ligne.get("lien", "") + " " + brut) or [""])[0].rstrip(").,")
        cle = doi or lien or (ligne.get("titre") or "")[:80].lower()
        if not cle or doi in biblio:
            continue
        e = reg.get(cle)
        if e:  # déjà en veille : on garde la décision du chercheur, on note seulement la nouvelle veille
            if date not in e["veilles"]:
                e["veilles"].append(date)
            continue
        reg[cle] = {"cle": cle, "doi": doi, "lien": lien or (f"https://doi.org/{doi}" if doi else ""),
                    "titre": ligne.get("titre", ""), "auteurs": ligne.get("auteurs", ""),
                    "annee": ligne.get("année", ligne.get("annee", "")), "revue": ligne.get("revue", ""),
                    "provenance": ligne.get("provenance", ligne.get("source", "veille")), "tri": groupe,
                    "pourquoi": ligne.get("pourquoi") or ligne.get("justification", ""), "pertinence_estimee": 4 if "absolument" in groupe else 3,
                    "veilles": [date], "ajoute_le": date, "statut": "en_veille", "decision_le": "",
                    "resume": "", "pdf_libre": "", "pdf": "", "zotero": []}
        nouveaux.append(cle)
    # compléments OpenAlex (résumé, lien PDF libre, auteurs complets)
    meta = oa_par_dois([reg[c]["doi"] for c in nouveaux if reg[c]["doi"]],
                       "doi,title,authorships,publication_year,primary_location,abstract_inverted_index,open_access,best_oa_location,type")
    for c in nouveaux:
        w = meta.get(reg[c]["doi"])
        if not w:
            continue
        inv = w.get("abstract_inverted_index") or {}
        e = reg[c]
        e["resume"] = " ".join(m for _, m in sorted((p, m) for m, ps in inv.items() for p in ps))[:4000]
        e["pdf_libre"] = (w.get("best_oa_location") or {}).get("pdf_url") or ""
        e["auteurs_complets"] = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
        e["type"] = w.get("type", "")
        e["titre"] = e["titre"] or w.get("title", "")
        e["revue"] = e["revue"] or revue(w)[0]
        e["annee"] = e["annee"] or w.get("publication_year", "")
    n_reserve = plafonner(reg)
    enregistrer(reg)
    print(f"{len(nouveaux)} article(s) ajouté(s) à la veille ({len(reg)} au total dans le registre)"
          + (f" ; {n_reserve} mis de côté pour rester à {VEILLE_MAX} articles en veille" if n_reserve else ""))


def plafonner(reg, maximum=None):
    """Garde au plus `maximum` articles en veille : « À lire absolument » d'abord, puis les plus récents."""
    maximum = VEILLE_MAX if maximum is None else maximum
    en_veille = [e for e in reg.values() if e["statut"] == "en_veille"]
    en_veille.sort(key=lambda e: (e.get("pertinence_estimee") or 0, max(e.get("veilles") or [e.get("ajoute_le", "")])),
                   reverse=True)
    for e in en_veille[maximum:]:
        e["statut"], e["decision_le"] = "reserve", dt.date.today().isoformat()
    return max(0, len(en_veille) - maximum)
    return nouveaux


# ---------- 2. Zotero (API web) ------------------------------------------------------------
def _h(x=None):
    return {"Zotero-API-Key": CONFIG.get("zotero_api_key", ""), "Zotero-API-Version": "3", **(x or {})}


def _api(methode, chemin, **kw):
    for essai in range(4):
        r = requests.request(methode, BASE + chemin, headers=_h(kw.pop("headers", None)), timeout=60, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(int(r.headers.get("Retry-After", 2 + 3 * essai)))
            continue
        return r
    return r


def cle_collection(creer=True):
    if CONFIG.get("zotero_collection_veille_key"):
        return CONFIG["zotero_collection_veille_key"]
    cols = _api("GET", "/collections", params={"limit": 100}).json()
    parent = next((c["key"] for c in cols if PARENT and c["data"]["name"] == PARENT and not c["data"].get("parentCollection")), None)
    cle = next((c["key"] for c in cols if c["data"]["name"] == NOM_COLLECTION
                and c["data"].get("parentCollection") == (parent or False)), None)
    if not cle and creer:
        r = _api("POST", "/collections", json=[{"name": NOM_COLLECTION, "parentCollection": parent or False}])
        cle = r.json()["successful"]["0"]["key"]
    if cle:
        f = RACINE / "config.json"
        cfg = json.loads(f.read_text(encoding="utf-8"))
        cfg["zotero_collection_veille_key"] = cle
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(f)
        CONFIG["zotero_collection_veille_key"] = cle
    return cle


def items_par_doi(doi, cles_connues=()):
    """Documents Zotero portant ce DOI : clés trouvées dans la base locale (+ celles déjà notées dans le registre),
    puis lues par l'API web (la recherche web ne cherche pas dans le champ DOI)."""
    if not doi:
        return []
    d = doi.replace("'", "")
    cles = {l[0] for l in _requete_zotero(f"""SELECT i.key FROM items i JOIN itemData x USING(itemID)
        JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
        WHERE f.fieldName IN ('DOI','extra') AND lower(v.value) LIKE '%{d}%'""")} | set(cles_connues)
    sortie = []
    for k in cles:
        r = _api("GET", f"/items/{k}")
        if r.status_code == 200:
            it = r.json()
            # un document à la corbeille n'est gardé que si le registre le connaît (pour pouvoir le ressortir)
            if (not it["data"].get("deleted") or k in cles_connues) and it["data"].get("itemType") not in ("attachment", "note"):
                sortie.append(it)
    return sortie


def _createurs(noms):
    sortie = []
    for n in noms[:25]:
        p = n.split()
        sortie.append({"creatorType": "author", "lastName": p[-1], "firstName": " ".join(p[:-1])} if len(p) > 1
                      else {"creatorType": "author", "name": n})
    return sortie


def _nouvel_item(e, col):
    type_doc = {"book": "book", "book-chapter": "bookSection"}.get(e.get("type"), "journalArticle")
    it = {"itemType": type_doc, "title": e["titre"], "creators": _createurs(e.get("auteurs_complets") or
                                                                              [a.strip() for a in e["auteurs"].replace(" et al.", "").replace("&", ",").split(",") if a.strip()]),
          "date": str(e.get("annee") or ""), "url": e.get("lien", ""), "abstractNote": e.get("resume", ""),
          "collections": [col], "tags": [{"tag": f"Veille {e['ajoute_le']}"}, {"tag": f"Veille : {e['tri'].lower()}"}],
          "extra": f"Veille ({e.get('provenance', '')}) : {e.get('pourquoi', '')}"[:1000]}
    if type_doc == "journalArticle":
        it["publicationTitle"] = e.get("revue", "")
    if e.get("doi") and type_doc == "journalArticle":
        it["DOI"] = e["doi"]
    elif e.get("doi"):
        it["extra"] = f"DOI: {e['doi']}\n" + it["extra"]
    return it


def _patch(it, data):
    return _api("PATCH", f"/items/{it['key']}", json=data, headers={"If-Unmodified-Since-Version": str(it["version"])})


def aligner_zotero(test=False, seulement=None):
    """Met Zotero en accord avec le registre (collection Veille). seulement = liste de clés à traiter.
    Sans Zotero relié : on note seulement les articles devenus « intégrés » (présents dans la bibliothèque)."""
    from commun import ZOTERO_ACTIF
    if not ZOTERO_ACTIF:
        biblio = dans_bibliotheque()
        with VERROU:
            reg = charger()
            n = 0
            for e in reg.values():
                if e["statut"] in ("en_veille", "a_integrer") and e.get("doi") in biblio:
                    e["statut"], e["decision_le"] = "integre", dt.date.today().isoformat()
                    n += 1
            if not test:
                enregistrer(reg)
        return {"zotero": "non relié", "integres": n}
    with VERROU:
        reg = charger()
    biblio = dans_bibliotheque()
    col = cle_collection(creer=not test) or ("(à créer)" if test else None)
    principale = CONFIG.get("zotero_collection_key")
    bilan = {"crees": 0, "ranges_en_veille": 0, "integres": 0, "ecartes": 0}
    a_creer = []
    for cle, e in reg.items():
        if seulement and cle not in seulement:
            continue
        if e["statut"] in ("en_veille", "a_integrer") and e.get("doi") in biblio:
            e["statut"], e["decision_le"] = "integre", dt.date.today().isoformat()
        items = items_par_doi(e.get("doi"), e.get("zotero") or []) if e.get("doi") else []
        e["zotero"] = [it["key"] for it in items]
        for it in items:
            if it["data"].get("deleted"):
                if e["statut"] in ("en_veille", "a_integrer"):  # « Remettre en veille » après un « Écarter »
                    bilan["ranges_en_veille"] += 1
                    if not test:
                        r = _patch(it, {"deleted": 0})
                        it["version"] = int(r.headers.get("Last-Modified-Version", it["version"]))
                        it["data"]["deleted"] = 0
                else:
                    continue
            cols = list(it["data"].get("collections", []))
            de_lagent = it["data"].get("dateAdded", "")[:10] >= DEBUT_AGENT and any(
                t["tag"].startswith("Veille") for t in it["data"].get("tags", []))
            if e["statut"] in ("en_veille", "a_integrer"):
                nouv = [c for c in cols if not (de_lagent and c == principale)]
                if col and col not in nouv:
                    nouv.append(col)
                if nouv != cols:
                    bilan["ranges_en_veille"] += 1
                    if not test:
                        _patch(it, {"collections": nouv})
            elif e["statut"] == "integre" and col in cols:
                nouv = [c for c in cols if c != col] + ([principale] if principale and principale not in cols else [])
                bilan["integres"] += 1
                if not test:
                    _patch(it, {"collections": nouv})
            elif e["statut"] in ("ecarte", "reserve") and (col in cols or de_lagent):
                bilan["ecartes"] += 1
                if not test:
                    _patch(it, {"deleted": 1} if de_lagent else {"collections": [c for c in cols if c != col]})
        if not items and e["statut"] in ("en_veille", "a_integrer") and col:
            a_creer.append(cle)
    for k in range(0, len(a_creer), 50):
        lot = a_creer[k:k + 50]
        bilan["crees"] += len(lot)
        if not test:
            r = _api("POST", "/items", json=[_nouvel_item(reg[c], col) for c in lot])
            for i, cle_z in (r.json().get("successful") or {}).items():
                reg[lot[int(i)]]["zotero"] = [cle_z["key"]]
    if not test:
        with VERROU:
            actuel = charger()
            for cle, e in reg.items():  # ne pas écraser une décision prise pendant l'alignement
                if cle in actuel and actuel[cle].get("statut") == e.get("statut"):
                    actuel[cle]["zotero"] = e.get("zotero", [])
                elif cle in actuel and e["statut"] == "integre":
                    actuel[cle].update(statut="integre", decision_le=e["decision_le"])
            enregistrer(actuel)
    return bilan


# ---------- 3. décisions du chercheur (appelé par le serveur de la bibliothèque) --------------------
def decider(cle, statut):
    if statut not in {"en_veille", "a_integrer", "ecarte"}:
        raise ValueError(statut)
    with VERROU:
        reg = charger()
        if cle not in reg:
            raise KeyError(cle)
        reg[cle]["statut"] = statut
        reg[cle]["decision_le"] = dt.date.today().isoformat() if statut != "en_veille" else ""
        enregistrer(reg)
    return reg[cle]


def apres_decision(cle):
    """En arrière-plan : PDF libre si « à intégrer », puis Zotero."""
    try:
        if charger().get(cle, {}).get("statut") == "a_integrer":
            chercher_pdf([cle])
    except Exception:
        pass
    try:
        aligner_zotero(seulement=[cle])
    except Exception:
        pass


# ---------- 4. PDF en accès libre des articles « à intégrer » ----------------------------------
def chercher_pdf(cles=None):
    with VERROU:
        reg = charger()
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    cibles = [c for c, e in reg.items() if e["statut"] == "a_integrer" and e.get("doi") and not e.get("pdf")
              and (cles is None or c in cles)]
    meta = oa_par_dois([reg[c]["doi"] for c in cibles], "doi,authorships,publication_year,best_oa_location,locations")
    for c in cibles:
        e, w = reg[c], meta.get(reg[c]["doi"]) or {}
        urls = [l.get("pdf_url") for l in [w.get("best_oa_location") or {}] + (w.get("locations") or [])] + [e.get("pdf_libre")]
        nom = re.sub(r"[^\w\-.]", "_", f"veille_{e['doi'].replace('/', '_')}")[:90] + ".pdf"
        e["pdf"] = "à télécharger avec l'accès université"
        for u in dict.fromkeys(u for u in urls if u):
            try:
                r = SESSION.get(u, timeout=60, headers={"Accept": "application/pdf,*/*", "User-Agent": "Mozilla/5.0"})
                if r.ok and r.content[:5] == b"%PDF-":
                    (PDF_DIR / nom).write_bytes(r.content)
                    e["pdf"] = f"articles/_nouveaux/{nom}"
                    break
            except Exception:
                pass
    with VERROU:
        actuel = charger()
        for c in cibles:
            if c in actuel:
                actuel[c]["pdf"] = reg[c]["pdf"]
        enregistrer(actuel)
    return {c: reg[c]["pdf"] for c in cibles}


# ---------- 5. état ------------------------------------------------------------------------
def etat():
    reg = charger()
    from collections import Counter
    n = Counter(e["statut"] for e in reg.values())
    print(f"Registre de la veille : {len(reg)} articles — en veille {n['en_veille']}, à intégrer {n['a_integrer']}, "
          f"intégrés {n['integre']}, écartés {n['ecarte']}, mis de côté {n['reserve']}")
    for e in reg.values():
        if e["statut"] == "a_integrer":
            print(f"  À INTÉGRER : {e['titre'][:90]} — {e.get('doi') or e.get('lien')} — PDF : {e.get('pdf') or 'pas encore cherché'}")
    anciens = [e for e in reg.values() if e["statut"] == "en_veille"
               and e["ajoute_le"] < (dt.date.today() - dt.timedelta(days=183)).isoformat()]
    if anciens:
        print(f"  {len(anciens)} article(s) en veille depuis plus de 6 mois (à décider)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["importer"] and len(a) > 1:
        importer(a[1])
    elif a[:1] == ["plafonner"]:
        with VERROU:
            r = charger()
            n = plafonner(r)
            enregistrer(r)
        print(f"{n} article(s) mis de côté ; {VEILLE_MAX} au plus restent en veille")
    elif a[:1] == ["zotero"]:
        print(aligner_zotero(test="--test" in a), "(ESSAI : rien n'a été changé)" if "--test" in a else "")
    elif a[:1] == ["pdf"]:
        print(chercher_pdf())
    elif a[:1] == ["etat"]:
        etat()
    else:
        print(__doc__)
