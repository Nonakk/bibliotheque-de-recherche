"""Synchronisation automatique des AJOUTS entre la bibliothèque et Zotero, dans les deux sens.

- Bibliothèque -> Zotero : chaque article ajouté par « ➕ Ajouter un article » (data/a_ajouter.json) est créé dans
  la collection de la thèse (`zotero_collection_key`) avec la notice complète (auteurs, titre, année, revue,
  volume, numéro, pages, DOI, résumé ; rapport : institution) et son PDF lié. S'il existe déjà dans Zotero
  (même DOI, ou même titre pour un document sans DOI), il est seulement relié, jamais recréé.
- Zotero -> bibliothèque : chaque document ajouté dans une collection de la thèse APRÈS la mise en route
  (date gardée dans data/sync_ajouts_etat.json) entre dans la file d'ajout avec exactement la notice de Zotero et
  son PDF (stockage Zotero ou fichier lié ; sinon accès libre) ; sa fiche suit ensuite le circuit habituel.
Rien n'est supprimé, ni dans Zotero ni dans la bibliothèque. Lancé par le serveur de la bibliothèque toutes les
10 minutes et juste après chaque ajout. Usage : py scripts/sync_ajouts_zotero.py [--test]
"""
import base64
import datetime as dt
import json
import pathlib
import sys

from commun import CONFIG, DATA, _requete_zotero, nettoyer_doi
import ajout_article as A

ETAT = DATA / "sync_ajouts_etat.json"
STOCK = pathlib.Path(CONFIG.get("zotero_dossier") or pathlib.Path.home() / "Zotero") / "storage"
NOMS_THESE = {"Isolement social et solitude", "Rassemblement collectif, émotion collective", "RC", "Social Cure",
              "Théorie identité sociale", "Théorie de l'identité sociale", "Emotions collectives",
              CONFIG.get("zotero_collection", "")}


def _etat():
    try:
        return json.loads(ETAT.read_text(encoding="utf-8"))
    except Exception:
        e = {"depuis": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}  # 1re fois : seulement les ajouts à venir
        ETAT.write_text(json.dumps(e), encoding="utf-8")
        return e


def _q(s):
    return str(s).replace("'", "''")


# ---------- Bibliothèque -> Zotero ----------
def _item(e):
    rapport = str(e.get("doi", "")).startswith("sansdoi:") or e.get("type") == "rapport"
    noms = e.get("auteurs") or []
    crea = []
    for n in noms[:25]:
        p = n.split()
        org = rapport and (n == e.get("organisme") or len(p) > 3)
        crea.append({"creatorType": "author", "name": n} if org or len(p) < 2
                    else {"creatorType": "author", "lastName": p[-1], "firstName": " ".join(p[:-1])})
    it = {"itemType": "report" if rapport else "journalArticle", "title": e.get("titre", ""), "creators": crea,
          "date": str(e.get("annee") or ""), "abstractNote": e.get("resume") or "",
          "collections": [next((x["collection_key"] for x in CONFIG.get("espaces") or [] if x["id"] == e.get("espace")
                                and x.get("collection_key")), CONFIG["zotero_collection_key"])], "tags": [{"tag": "Ajouté depuis la bibliothèque"}]}
    if rapport:
        it["institution"] = e.get("organisme") or e.get("editeur") or ""
        it["pages"] = str(e.get("pages_pdf") or "")
    else:
        it.update(publicationTitle=e.get("revue") or "", volume=str(e.get("volume") or ""),
                  issue=str(e.get("numero") or ""), pages=str(e.get("pages") or ""), DOI=e.get("doi", ""))
    return it


def _deja_dans_zotero(e):
    if str(e.get("doi", "")).startswith("10."):
        return [r[0] for r in _requete_zotero(f"""SELECT i.key FROM items i JOIN itemData x USING(itemID) JOIN fields f USING(fieldID)
            JOIN itemDataValues v USING(valueID) WHERE f.fieldName IN ('DOI','extra') AND lower(v.value) LIKE '%{_q(e['doi'])}%'
            AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""")]
    return [r[0] for r in _requete_zotero(f"""SELECT i.key FROM items i JOIN itemData x USING(itemID) JOIN fields f USING(fieldID)
        JOIN itemDataValues v USING(valueID) WHERE f.fieldName='title' AND lower(v.value)=lower('{_q(e.get('titre', ''))}')
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""")]


def vers_zotero(test=False):
    import veille_registre as V
    faits = []
    for cle, e in A.charger().items():
        if e.get("zotero_key") or e.get("statut") in ("recherche_pdf", "erreur"):
            continue
        existants = _deja_dans_zotero(e)
        if existants:
            A.maj(cle, zotero_key=existants[0])
            faits.append(("relié", e.get("titre")))
            continue
        if test:
            faits.append(("à créer", e.get("titre")))
            continue
        r = V._api("POST", "/items", json=[_item(e)])
        k = (r.json().get("successful") or {}).get("0", {}).get("key") if r.ok else None
        if not k:
            continue
        pdf = A.RACINE / e["pdf"] if e.get("pdf") else None
        if pdf and pdf.exists():
            V._api("POST", "/items", json=[{"itemType": "attachment", "parentItem": k, "linkMode": "linked_file",
                                            "title": "PDF", "contentType": "application/pdf", "path": str(pdf.resolve())}])
        A.maj(cle, zotero_key=k)
        faits.append(("créé", e.get("titre")))
    return faits


# ---------- Zotero -> bibliothèque ----------
def depuis_zotero(test=False):
    depuis = _etat()["depuis"]
    noms = ",".join(f"'{_q(n)}'" for n in NOMS_THESE if n)
    esp_par_cle = {x["collection_key"]: x["id"] for x in CONFIG.get("espaces") or [] if x.get("collection_key")}
    cles_esp = {CONFIG.get("zotero_collection_key", "")} | set(esp_par_cle)
    lignes = _requete_zotero(f"""SELECT DISTINCT i.itemID, i.key FROM items i JOIN collectionItems ci USING(itemID)
        JOIN collections c USING(collectionID) JOIN itemTypes t USING(itemTypeID)
        WHERE (c.collectionName IN ({noms}) OR c.key IN ({",".join(f"'{_q(k)}'" for k in cles_esp)}))
        AND i.dateAdded > '{_q(depuis)}' AND t.typeName NOT IN ('attachment','note','annotation')
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""")
    file = A.charger()
    connues = {e.get("zotero_key") for e in file.values()}
    deja = A.deja_la()
    faits = []
    for iid, key in lignes:
        if key in connues:
            continue
        ch = dict(_requete_zotero(f"""SELECT f.fieldName, v.value FROM itemData JOIN fields f USING(fieldID)
            JOIN itemDataValues v USING(valueID) WHERE itemID={int(iid)}"""))
        doi = nettoyer_doi(ch.get("DOI", "")) if ch.get("DOI") else ""
        if doi and (doi in deja or doi in file):
            continue
        auteurs = [" ".join(x for x in (p, n) if x) for p, n in _requete_zotero(
            f"""SELECT c.firstName, c.lastName FROM itemCreators ic JOIN creators c USING(creatorID)
                WHERE itemID={int(iid)} ORDER BY orderIndex""")]
        an = (ch.get("date") or "")[:4]
        notice = {"doi": doi, "titre": ch.get("title", ""), "auteurs": auteurs, "annee": int(an) if an.isdigit() else None,
                  "revue": ch.get("publicationTitle", ""), "volume": ch.get("volume", ""), "numero": ch.get("issue", ""),
                  "pages": ch.get("pages", ""), "resume": ch.get("abstractNote", ""),
                  "organisme": ch.get("institution", ""), "editeur": ch.get("institution") or ch.get("publisher", ""),
                  "type": "rapport" if ch.get("institution") else ""}
        if not notice["titre"]:
            continue
        data = None
        for akey, chemin in _requete_zotero(f"""SELECT i.key, a.path FROM itemAttachments a JOIN items i USING(itemID)
            WHERE a.parentItemID={int(iid)} AND a.contentType='application/pdf'"""):
            p = STOCK / akey / chemin[8:] if (chemin or "").startswith("storage:") else pathlib.Path(chemin or "")
            if p.is_file():
                data = p.read_bytes()
                break
        if not doi and not data:
            faits.append(("sans DOI ni PDF : ignoré", notice["titre"]))
            continue
        if test:
            faits.append(("à ajouter", notice["titre"]))
            continue
        if doi:  # complète par OpenAlex (PDF libre, citations), sans écraser les champs de Zotero
            try:
                extra = (A.chercher(doi) or [{}])[0]
                notice = {**extra, **{k: v for k, v in notice.items() if v}}
            except Exception:
                pass
        cols = {r[0] for r in _requete_zotero(f"""SELECT c.key FROM collectionItems ci JOIN collections c USING(collectionID)
            WHERE ci.itemID={int(iid)}""")}
        notice["espace"] = next((esp_par_cle[k] for k in cols if k in esp_par_cle and k != CONFIG.get("zotero_collection_key")), "")
        e = A.ajouter(notice, base64.b64encode(data).decode() if data else None)
        A.maj(e["doi"], zotero_key=key, origine="Zotero")
        faits.append(("ajouté", notice["titre"]))
    return faits


def synchroniser(test=False):
    sortie = []
    for f in (depuis_zotero, vers_zotero):
        try:
            sortie += f(test)
        except Exception as x:
            sortie.append(("erreur", f"{f.__name__} : {x}"))
    return sortie


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    for quoi, titre in synchroniser("--test" in sys.argv) or [("rien", "aucun ajout à synchroniser")]:
        print(f"{quoi:28} {str(titre)[:90]}")
