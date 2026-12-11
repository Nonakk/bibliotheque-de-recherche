"""Annotations et notes de la liseuse de la bibliothèque, reliées à Zotero dans les deux sens.

- Lecture : la base Zotero de cet ordinateur (sur une copie, jamais modifiée). Ce que le chercheur surligne,
  commente ou écrit comme note dans Zotero apparaît donc tout de suite dans la bibliothèque.
- Écriture : l'API web de Zotero (clé dans le coffre du système, scripts/cles.py). Un surlignage fait dans la liseuse devient
  une vraie annotation Zotero, sur la pièce jointe qui est le même fichier PDF ; une note créée dans la
  bibliothèque devient une note enfant de l'article dans Zotero.
- En attente : data/annotations_liseuse.json garde ce qui vient d'être envoyé (tant que Zotero ne l'a
  pas encore reçu par sa synchronisation) et ce qui n'a pas pu partir (internet coupé) : renvoyé ensuite.
- Notes du chercheur seulement : les notes de l'agent (« fiche de lecture », « Pourquoi le lire ») sont exclues.
Utilisé par serveur_bibliotheque.py. Essai : py scripts/annotations_liseuse.py <chemin du PDF>
"""
import datetime as dt
import hashlib
import html
import json
import os
import pathlib
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from commun import CONFIG, DATA, RACINE, ZOTERO_ACTIF, nettoyer_doi  # noqa: E402

F_ATTENTE = DATA / "annotations_liseuse.json"
F_INDEX = DATA / "pdf_index.json"
ZDIR = pathlib.Path(CONFIG.get("zotero_dossier") or pathlib.Path.home() / "Zotero")
VERROU = threading.Lock()
TYPES = {1: "highlight", 2: "note", 3: "image", 4: "ink", 5: "underline", 6: "text"}
NOTES_AGENT = ("Version de la fiche", "Pourquoi le lire")
COULEURS = {"#ffd400", "#ff6666", "#5fb236", "#2ea8e5", "#a28ae5", "#e56eee", "#f19837", "#aaaaaa"}


def _maintenant():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _lire(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return defaut


def _ecrire(f, d):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def _zotero(requetes):
    """Exécute plusieurs requêtes sur UNE copie de la base Zotero (Zotero peut rester ouvert)."""
    if not ZOTERO_ACTIF:  # Zotero non relié : surlignages et notes restent dans la bibliothèque seule
        return None
    base = ZDIR / "zotero.sqlite"
    if not base.exists():
        return None
    d = pathlib.Path(tempfile.mkdtemp())
    try:
        tmp = d / "z.sqlite"
        shutil.copy2(base, tmp)
        for ext in ("-wal", "-shm"):
            if base.with_name(base.name + ext).exists():
                shutil.copy2(base.with_name(base.name + ext), tmp.with_name(tmp.name + ext))
        con = sqlite3.connect(tmp)
        try:
            return [con.execute(sql, p).fetchall() for sql, p in requetes]
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------- Quel article, quel PDF ----------------------------------------------------------------
def index_pdf():
    return _lire(F_INDEX, {})


def article_du_pdf(rel):
    """Chemin relatif du PDF (articles/...) -> (doi, infos de l'index) ; doi None si inconnu."""
    rel_n = rel.replace("/", "\\").lower()
    for doi, e in index_pdf().items():
        if (e.get("chemin") or "").lower() == rel_n:
            return (doi if doi.startswith("10.") else None), e
    return None, {}


def _fichier_piece(cle, mode, chemin):
    """Chemin réel sur ce PC du fichier d'une pièce jointe Zotero (ou None)."""
    if not chemin:
        return None
    if chemin.startswith("storage:"):
        return ZDIR / "storage" / cle / chemin[8:]
    p = chemin.replace("/", "\\")
    m = re.search(r"\\articles\\(.+)$", p, re.I)  # PDF lié depuis le dossier de l'agent (l'un ou l'autre PC)
    if m:
        return RACINE / "articles" / m.group(1)
    return pathlib.Path(p)


_MD5 = {}


def _md5(f):
    try:
        st = f.stat()
    except OSError:
        return None
    k = (str(f), st.st_size, st.st_mtime)
    if k not in _MD5:
        h = hashlib.md5()
        with open(f, "rb") as fh:
            for bloc in iter(lambda: fh.read(1 << 20), b""):
                h.update(bloc)
        _MD5[k] = h.hexdigest()
    return _MD5[k]


def meme_fichier(a, b):
    try:
        if a.resolve() == b.resolve():
            return True
        return a.stat().st_size == b.stat().st_size and _md5(a) == _md5(b)
    except OSError:
        return False


SQL_DOI = """SELECT i.itemID, i.key FROM items i JOIN itemData d USING(itemID) JOIN fields f USING(fieldID)
  JOIN itemDataValues v USING(valueID) WHERE f.fieldName='DOI' AND lower(v.value) LIKE ?
  AND i.itemID NOT IN (SELECT itemID FROM deletedItems)"""
SQL_PIECES = """SELECT i.itemID, i.key, at.linkMode, at.path, at.parentItemID, p.key FROM itemAttachments at
  JOIN items i USING(itemID) LEFT JOIN items p ON p.itemID=at.parentItemID
  WHERE at.contentType='application/pdf' AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
  AND (at.parentItemID IS NULL OR at.parentItemID NOT IN (SELECT itemID FROM deletedItems))"""
SQL_ANNOTS = """SELECT i.key, i.version, an.parentItemID, an.type, an.text, an.comment, an.color, an.pageLabel,
  an.sortIndex, an.position, i.dateModified,
  (SELECT group_concat(t.name, '|') FROM itemTags it JOIN tags t USING(tagID) WHERE it.itemID=i.itemID)
  FROM itemAnnotations an JOIN items i USING(itemID)
  WHERE an.parentItemID IN ({}) AND i.itemID NOT IN (SELECT itemID FROM deletedItems)"""
SQL_NOTES = """SELECT i.key, i.version, n.note, n.title, i.dateModified, n.parentItemID FROM itemNotes n JOIN items i USING(itemID)
  WHERE n.parentItemID IN ({}) AND i.itemID NOT IN (SELECT itemID FROM deletedItems) ORDER BY i.dateAdded"""


def _note_du_chercheur(h):
    return not any(m in (h or "") for m in NOTES_AGENT)


def etat_zotero(rel):
    """Tout ce que Zotero sait de ce PDF : pièces jointes, annotations, notes (lecture de la base locale)."""
    local = RACINE / rel
    doi, infos = article_du_pdf(rel)
    r = _zotero([(SQL_DOI, ("%" + doi,) if doi else ("<aucun>",)), (SQL_PIECES, ()), ("SELECT max(version) FROM libraries", ())])
    if r is None:
        return None
    parents_doi = {iid for iid, _ in r[0]}
    nom = local.name.lower()
    pieces = []
    for iid, cle, mode, chemin, parent, pcle in r[1]:
        f = _fichier_piece(cle, mode, chemin)
        par_nom = f is not None and f.name.lower() == nom
        if parent in parents_doi or par_nom or (f is not None and local.exists() and f.exists()
                                                 and f.stat().st_size == local.stat().st_size):
            meme = f is not None and f.exists() and local.exists() and meme_fichier(f, local)
            if parent in parents_doi or meme:
                pieces.append({"id": iid, "cle": cle, "parent": parent, "parent_cle": pcle, "meme": meme})
    ids = [p["id"] for p in pieces]
    parents = sorted({p["parent"] for p in pieces if p["parent"]} | parents_doi)
    annots, notes = [], []
    if ids or parents:
        q = []
        if ids:
            q.append((SQL_ANNOTS.format(",".join("?" * len(ids))), tuple(ids)))
        if parents:
            q.append((SQL_NOTES.format(",".join("?" * len(parents))), tuple(parents)))
        r2 = _zotero(q) or []
        if ids and r2:
            par_id = {p["id"]: p for p in pieces}
            for cle, version, pid, typ, texte, comm, coul, plabel, tri, pos, modif, tags in r2.pop(0):
                try:
                    position = json.loads(pos or "{}")
                except ValueError:
                    position = {}
                annots.append({"id": cle, "cle": cle, "version": version, "piece": par_id[pid]["cle"],
                               "place": par_id[pid]["meme"], "type": TYPES.get(typ, "?"), "texte": texte or "",
                               "commentaire": comm or "", "couleur": (coul or "#ffd400").lower(), "page_label": plabel or "",
                               "tri": tri or "", "position": position, "maj": modif,
                               "tags": [t for t in (tags or "").split("|") if t], "source": "zotero"})
        if parents and r2:
            for cle, version, note, titre, modif, pid in r2.pop(0):
                if _note_du_chercheur(note):
                    notes.append({"cle": cle, "version": version, "html": note or "", "titre": titre or "", "maj": modif})
    return {"doi": doi, "infos": infos, "pieces": pieces, "annotations": annots, "notes": notes,
            "version_biblio": (r[2][0][0] or 0) if r[2] else 0}


# ---------- Vue de la page : Zotero + ce qui est en attente ------------------------------------------
def _cle_article(rel, doi):
    return doi or "pdf:" + rel.replace("\\", "/").lower()


def pour_la_page(rel):
    z = etat_zotero(rel)
    doi, infos = (z["doi"], z["infos"]) if z else article_du_pdf(rel)
    k = _cle_article(rel, doi)
    with VERROU:
        attente = _lire(F_ATTENTE, {})
        mien = attente.get(k, {"annotations": {}})
        annots = {a["cle"]: a for a in (z["annotations"] if z else [])}
        vbib = z["version_biblio"] if z else 0
        garde = {}
        for aid, a in mien.get("annotations", {}).items():
            cz = a.get("cle")
            if a.get("op") == "supprimer" or a.get("supprime"):
                if cz and cz in annots and z:
                    annots.pop(cz)  # suppression pas encore arrivée dans Zotero
                    garde[aid] = a
                elif cz and z and vbib < (a.get("version") or 0):
                    garde[aid] = a
                continue
            if cz and cz in annots:
                if (a.get("version") or 0) > annots[cz]["version"] or a.get("op"):
                    annots[cz] = {**annots[cz], **{c: a[c] for c in ("couleur", "commentaire", "tags", "maj") if c in a},
                                  "en_attente": True}
                    garde[aid] = a
                continue
            if cz and z and vbib >= (a.get("version") or 0) and not a.get("op"):
                continue  # supprimée dans Zotero depuis
            annots[cz or aid] = {**a, "id": cz or aid, "place": True, "en_attente": True, "source": "liseuse"}
            garde[aid] = a
        # notes créées depuis la bibliothèque, pas encore redescendues par la synchronisation de Zotero
        notes = list((z or {}).get("notes", []))
        connues = {n["cle"] for n in notes}
        notes_garde = {c: n for c, n in mien.get("notes", {}).items()
                       if c not in connues and not (z and vbib >= (n.get("version") or 0))}
        notes += list(notes_garde.values())
        if garde != mien.get("annotations", {}) or notes_garde != mien.get("notes", {}):
            if garde or notes_garde:
                attente[k] = {"annotations": garde, "notes": notes_garde}
            else:
                attente.pop(k, None)
            _ecrire(F_ATTENTE, attente)
    piece = cible(z)
    return {"article": k, "doi": doi, "titre": infos.get("titre", ""), "auteur": infos.get("auteur", ""),
            "annee": infos.get("annee", ""), "zotero": z is not None, "piece_zotero": bool(piece),
            "annotations": sorted(annots.values(), key=lambda a: a.get("tri") or ""), "notes": notes}


def cible(z):
    """Pièce jointe Zotero où écrire : le même fichier PDF, de préférence celui déjà le plus annoté."""
    if not z:
        return None
    memes = [p for p in z["pieces"] if p["meme"]]
    if not memes:
        return None
    n = {}
    for a in z["annotations"]:
        n[a["piece"]] = n.get(a["piece"], 0) + 1
    return max(memes, key=lambda p: n.get(p["cle"], 0))


# ---------- Écritures (API web de Zotero) ---------------------------------------------------------------
def _api(*a, **k):
    import sync_lectures
    return sync_lectures._api(*a, **k)


def _valider(a):
    out = {"type": a.get("type") if a.get("type") in ("highlight", "underline", "note") else "highlight",
           "couleur": a.get("couleur", "#ffd400").lower() if a.get("couleur", "").lower() in COULEURS else "#ffd400",
           "texte": str(a.get("texte", ""))[:20000], "commentaire": str(a.get("commentaire", ""))[:20000],
           "page_label": str(a.get("page_label", ""))[:20], "tri": str(a.get("tri", "00000|000000|00000"))[:18],
           "tags": [str(t)[:80] for t in (a.get("tags") or [])][:30]}
    p = a.get("position") or {}
    rects = [[round(float(x), 3) for x in r[:4]] for r in (p.get("rects") or [])[:400] if len(r) >= 4]
    out["position"] = {"pageIndex": int(p.get("pageIndex", 0)), "rects": rects}
    if not re.fullmatch(r"\d{5}\|\d{6}\|\d{5}", out["tri"]):
        out["tri"] = f"{out['position']['pageIndex']:05d}|000000|00000"
    return out


def _vers_zotero(a, piece_cle):
    return {"itemType": "annotation", "parentItem": piece_cle, "annotationType": a["type"],
            **({"annotationText": a["texte"]} if a["type"] != "note" else {}),
            "annotationComment": a["commentaire"], "annotationColor": a["couleur"],
            "annotationPageLabel": a["page_label"], "annotationSortIndex": a["tri"],
            "annotationPosition": json.dumps(a["position"], separators=(",", ":")),
            "tags": [{"tag": t} for t in a["tags"]]}


def _envoyer(a, piece_cle):
    """Applique une annotation en attente dans Zotero. Renvoie l'annotation mise à jour (op retirée si réussi)."""
    try:
        if a.get("op") == "creer":
            if not piece_cle:
                return a
            r = _api("POST", "/items", json=[_vers_zotero(a, piece_cle)])
            ok = (r.json().get("successful") or {}).get("0") if r.status_code == 200 else None
            if ok:
                return {**a, "cle": ok["key"], "version": ok["version"], "op": None}
        elif a.get("op") in ("modifier", "supprimer") and a.get("cle"):
            g = _api("GET", f"/items/{a['cle']}")
            if g.status_code == 404:
                return {**a, "op": None, "version": 0, "supprime": True}
            if g.status_code != 200:
                return a
            v = g.json()["version"]
            if a["op"] == "supprimer":
                d = _api("DELETE", f"/items/{a['cle']}", headers={"If-Unmodified-Since-Version": str(v)})
                if d.status_code == 204:
                    return {**a, "op": None, "supprime": True, "version": int(d.headers.get("Last-Modified-Version", v))}
            else:
                corps = {"annotationColor": a["couleur"], "annotationComment": a["commentaire"],
                         "tags": [{"tag": t} for t in a.get("tags", [])]}
                p = _api("PATCH", f"/items/{a['cle']}", json=corps, headers={"If-Unmodified-Since-Version": str(v)})
                if p.status_code == 204:
                    return {**a, "op": None, "version": int(p.headers.get("Last-Modified-Version", v))}
    except Exception:
        pass
    return a


def ecrire(rel, action, donnees):
    """action : creer | modifier | supprimer. Renvoie {"ok", "annotation", "zotero": envoyé ou non}."""
    z = etat_zotero(rel)
    doi = z["doi"] if z else article_du_pdf(rel)[0]
    k = _cle_article(rel, doi)
    piece = cible(z)
    with VERROU:
        attente = _lire(F_ATTENTE, {})
        mien = attente.setdefault(k, {"annotations": {}})["annotations"]
        if action == "creer":
            a = {**_valider(donnees), "op": "creer", "maj": _maintenant(), "cle": None}
            aid = "L" + uuid.uuid4().hex[:10]
        else:
            aid = str(donnees.get("id") or "")
            ex = mien.get(aid) or next((x for x in mien.values() if x.get("cle") == aid), None)
            zx = next((x for x in (z or {}).get("annotations", []) if x["cle"] == aid), None)
            if ex is None and zx is None:
                return {"ok": False, "erreur": "annotation introuvable"}
            base = ex or {**zx, "op": None}
            if ex:
                aid = next(i for i, x in mien.items() if x is ex)
            if action == "supprimer":
                if base.get("op") == "creer":  # jamais partie dans Zotero : on l'oublie simplement
                    mien.pop(aid, None)
                    _ecrire(F_ATTENTE, attente)
                    return {"ok": True, "zotero": True}
                a = {**base, "op": "supprimer", "maj": _maintenant()}
            else:
                v = _valider({**base, **{c: donnees[c] for c in ("couleur", "commentaire", "tags") if c in donnees}})
                a = {**base, **{c: v[c] for c in ("couleur", "commentaire", "tags")}, "maj": _maintenant(),
                     "op": base.get("op") or "modifier"}
        a = _envoyer(a, piece["cle"] if piece else None)
        mien[aid] = a
        _ecrire(F_ATTENTE, attente)
    envoye = not a.get("op")
    return {"ok": True, "zotero": envoye, "piece_zotero": bool(piece),
            "annotation": {**a, "id": a.get("cle") or aid, "place": True, "en_attente": True}}


def renvoyer_en_attente():
    """Renvoie vers Zotero ce qui n'a pas pu partir (lancé en arrière-plan à l'ouverture d'un PDF)."""
    attente = _lire(F_ATTENTE, {})
    idx = {(_cle_article(e.get("chemin", ""), d if d.startswith("10.") else None)): e.get("chemin", "")
           for d, e in index_pdf().items()}
    for k, bloc in attente.items():
        if not any(a.get("op") for a in bloc.get("annotations", {}).values()):
            continue
        rel = idx.get(k) or (k[4:] if k.startswith("pdf:") else None)
        if not rel:
            continue
        piece = cible(etat_zotero(rel))
        with VERROU:
            frais = _lire(F_ATTENTE, {})
            mien = frais.get(k, {}).get("annotations", {})
            for aid, a in list(mien.items()):
                if a.get("op"):
                    mien[aid] = _envoyer(a, piece["cle"] if piece else None)
            _ecrire(F_ATTENTE, frais)


# ---------- Notes ----------------------------------------------------------------------------------------
def creer_note(rel, texte_html):
    z = etat_zotero(rel)
    if not z:
        return {"ok": False, "erreur": "Zotero n'est pas relié à la bibliothèque" if not ZOTERO_ACTIF else "Zotero introuvable sur cet ordinateur"}
    piece = cible(z)
    parent = (piece or {}).get("parent_cle") or next((p["parent_cle"] for p in z["pieces"] if p["parent_cle"]), None)
    if not parent:
        return {"ok": False, "erreur": "Cet article n'est pas dans Zotero"}
    h = str(texte_html)[:500000]
    h = re.sub(r"<\s*(script|style|iframe|object)[^>]*>.*?<\s*/\s*\1\s*>", "", h, flags=re.S | re.I)
    h = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", h, flags=re.I)
    r = _api("POST", "/items", json=[{"itemType": "note", "parentItem": parent, "note": h, "tags": []}])
    ok = (r.json().get("successful") or {}).get("0") if r.status_code == 200 else None
    if not ok:
        return {"ok": False, "erreur": f"Zotero a refusé la note ({r.status_code})"}
    note = {"cle": ok["key"], "version": ok["version"], "html": h, "maj": _maintenant(), "en_attente": True}
    k = _cle_article(rel, z["doi"])
    with VERROU:
        attente = _lire(F_ATTENTE, {})
        attente.setdefault(k, {"annotations": {}}).setdefault("notes", {})[note["cle"]] = note
        _ecrire(F_ATTENTE, attente)
    return {"ok": True, "note": note}


def notes_bibliotheque():
    """Pour les cartes de la bibliothèque : DOI -> {notes: [...], annotations: n} (notes du chercheur seulement)."""
    idx = index_pdf()
    dois = [d for d in idx if d.startswith("10.")]
    r = _zotero([("""SELECT lower(v.value), i.itemID FROM items i JOIN itemData d USING(itemID) JOIN fields f USING(fieldID)
        JOIN itemDataValues v USING(valueID) WHERE f.fieldName='DOI' AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""", ()),
                  ("""SELECT n.parentItemID, i.key, n.note, i.dateModified FROM itemNotes n JOIN items i USING(itemID)
        WHERE n.parentItemID IS NOT NULL AND i.itemID NOT IN (SELECT itemID FROM deletedItems) ORDER BY i.dateAdded""", ()),
                  ("""SELECT at.parentItemID, count(*) FROM itemAnnotations an JOIN items i USING(itemID)
        JOIN itemAttachments at ON at.itemID=an.parentItemID WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
        AND an.type IN (1,2,5) GROUP BY 1""", ())])
    if r is None:
        return {}
    doi_de = {}
    for v, iid in r[0]:
        d = nettoyer_doi(v or "")
        if d:
            doi_de[iid] = d
    voulus = set(dois)
    sortie = {}
    for pid, cle, note, modif in r[1]:
        d = doi_de.get(pid)
        if d in voulus and _note_du_chercheur(note):
            sortie.setdefault(d, {"notes": [], "annotations": 0})["notes"].append({"cle": cle, "html": note or "", "maj": modif})
    for pid, n in r[2]:
        d = doi_de.get(pid)
        if d in voulus:
            sortie.setdefault(d, {"notes": [], "annotations": 0})["annotations"] += n
    return sortie


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        v = pour_la_page(sys.argv[1])
        print(json.dumps({**v, "annotations": v["annotations"][:3], "notes": [n["html"][:200] for n in v["notes"]],
                          "n_annotations": len(v["annotations"])}, ensure_ascii=False, indent=1))
    else:
        nb = notes_bibliotheque()
        print(f"{len(nb)} articles avec des notes ou annotations ; "
              f"{sum(len(e['notes']) for e in nb.values())} notes, {sum(e['annotations'] for e in nb.values())} annotations")
