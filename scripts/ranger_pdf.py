"""Range TOUS les PDF du projet dans articles/<Thème>/ (+ articles/<Thème>/Articles fondateurs/).
Sources :
  - les PDF de l'agent (articles/*.pdf, articles_references/, articles/_nouveaux/) : déplacés ;
  - un dossier personnel de PDF éventuel (config.json « dossier_pdf_perso ») : déplacés ;
  - si Zotero est relié : les PDF stockés dans Zotero pour les collections du projet : COPIÉS (Zotero n'est jamais modifié).
Doublons fusionnés par DOI (ou titre). Nom lisible : « Auteur année - Titre.pdf ».
Index : data/pdf_index.json (DOI -> chemin, thème, fondateur). Les nouveaux PDF déposés dans
articles/_nouveaux/ sont rangés à chaque exécution.
Usage : py scripts/ranger_pdf.py           (essai à blanc : affiche ce qui serait fait)
        py scripts/ranger_pdf.py --appliquer
"""
import json
import pathlib
import re
import shutil
import sys
import unicodedata

import pymupdf

from commun import CONFIG, DATA, DOI_RE, RACINE, THEMES, _requete_zotero, get_json, nettoyer_doi, OPENALEX
from commun import lire_json  # noqa: E402

APPLIQUER = "--appliquer" in sys.argv
ART = RACINE / "articles"
DOSSIER_PERSO = pathlib.Path(CONFIG["dossier_pdf_perso"]) if CONFIG.get("dossier_pdf_perso") else None
STOCK = pathlib.Path(CONFIG.get("zotero_dossier") or pathlib.Path.home() / "Zotero") / "storage"
# Collections Zotero du projet -> thème par défaut (config.json « zotero_collections_themes »)
COLLECTIONS = dict(CONFIG.get("zotero_collections_themes", {}))
if CONFIG.get("zotero_collection"):
    COLLECTIONS.setdefault(CONFIG["zotero_collection"], None)
FONDATEUR = "Articles fondateurs"
SEUIL_CITATIONS = 500


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def propre(s, n):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", s or "").strip()
    return re.sub(r"\s+", " ", s)[:n].rstrip(" .")


# --- Classements connus --------------------------------------------------------------------
corpus = lire_json("corpus.json")
classement = lire_json("classement.json")
cl_refs = lire_json("classement_refs.json")
theme_doi, etoiles = {}, {}
for w in corpus.values():
    d = nettoyer_doi(w.get("doi") or "")
    c = classement.get(w["fichier"], {})
    if c.get("thematique"):
        theme_doi[d] = THEMES.get(c["thematique"], c["thematique"])
for d, c in cl_refs.items():
    if c.get("thematique"):
        theme_doi[d] = THEMES.get(c["thematique"], c["thematique"])
fondateurs_listes = {nettoyer_doi(d) for d in CONFIG.get("articles_fondateurs", {}).values()} | \
                    {nettoyer_doi(d) for d in CONFIG.get("articles_socle", {}).values()}
# Règle « fondateur » : listés dans config.json (articles fondateurs, socle) OU cités plus de SEUIL_CITATIONS fois

# --- 1. Inventaire --------------------------------------------------------------------------
cands = []  # dict(chemin, action, doi, titre, annee, auteur, theme_coll)


CONNUS = {nettoyer_doi(w.get("doi") or "") for w in corpus.values()} | set(cl_refs)
CONNUS.discard("")


def doi_du_pdf(p):
    nom = p.name.lower()
    for d in sorted(CONNUS, key=len, reverse=True):  # DOI connu dont la forme « fichier » apparaît dans le nom
        if d.replace("/", "_").replace(":", "_") in nom:
            return d
    try:
        with pymupdf.open(p) as doc:
            t = "".join(doc[i].get_text() for i in range(min(2, doc.page_count)))
        m = DOI_RE.search(t)
        return nettoyer_doi(m.group(0)) if m else None
    except Exception:
        return None


# PDF déjà rangés (index) : ils gardent leur place et leur nom
f_idx = DATA / "pdf_index.json"
INDEX = json.loads(f_idx.read_text(encoding="utf-8")) if f_idx.exists() else {}
for d, e in INDEX.items():
    p = RACINE / e["chemin"]
    if p.exists():
        cands.append({"chemin": p, "action": "en_place", "doi": d if d.startswith("10.") else None,
                      "titre": e.get("titre"), "annee": e.get("annee"), "auteur": e.get("auteur"), "origine": "déjà rangé",
                      "cle_index": d})

for dossier, action in [(ART, "deplacer"), (RACINE / "articles_references", "deplacer"),
                        (ART / "_nouveaux", "deplacer"), (DOSSIER_PERSO, "deplacer")]:
    if dossier and dossier.exists():
        for p in dossier.glob("*.pdf"):
            cands.append({"chemin": p, "action": action, "doi": doi_du_pdf(p), "origine": dossier.name})

# Documents ajoutés depuis la bibliothèque (data/a_ajouter.json) : notice connue, y compris sans DOI (rapports)
try:
    _file = json.loads((DATA / "a_ajouter.json").read_text(encoding="utf-8"))
except Exception:
    _file = {}
_par_pdf = {(RACINE / e["pdf"]).resolve(): (k, e) for k, e in _file.items() if e.get("pdf")}
for c in cands:
    k_e = _par_pdf.get(c["chemin"].resolve())
    if k_e:
        k, e = k_e
        if not k.startswith("10."):
            c["cle_index"] = k
        c["doi"] = c.get("doi") or (k if k.startswith("10.") else None)
        c["titre"], c["annee"] = e.get("titre"), e.get("annee")
        c["auteur"] = ((e.get("auteurs") or [""])[0].split() or [None])[-1]

# PDF stockés dans Zotero pour les collections du projet (copie)
noms = "','".join(n.replace("'", "''") for n in COLLECTIONS)
lignes = _requete_zotero(f"""
 SELECT p.itemID, ai.key, a.path, c.collectionName,
  (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=p.itemID AND f.fieldName='DOI'),
  (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=p.itemID AND f.fieldName='title'),
  (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=p.itemID AND f.fieldName='date'),
  (SELECT c2.lastName FROM itemCreators ic JOIN creators c2 USING(creatorID) WHERE ic.itemID=p.itemID ORDER BY ic.orderIndex LIMIT 1)
 FROM collectionItems ci JOIN collections c USING(collectionID) JOIN items p ON p.itemID=ci.itemID
 JOIN itemAttachments a ON a.parentItemID=p.itemID JOIN items ai ON ai.itemID=a.itemID
 WHERE c.collectionName IN ('{noms}') AND a.contentType='application/pdf' AND a.linkMode IN (0, 1)
 AND p.itemID NOT IN (SELECT itemID FROM deletedItems) AND a.itemID NOT IN (SELECT itemID FROM deletedItems)""")
for item, cle, chemin, coll, doi, titre, date, auteur in lignes:
    p = STOCK / cle / (chemin or "").replace("storage:", "")
    if p.exists():
        cands.append({"chemin": p, "action": "copier", "doi": nettoyer_doi(doi) if doi else None, "titre": titre,
                      "annee": (re.search(r"\d{4}", date or "") or [None])[0], "auteur": auteur,
                      "theme_coll": COLLECTIONS.get(coll), "origine": f"Zotero ({coll})"})

# --- 2. Métadonnées manquantes (OpenAlex) ----------------------------------------------------
meta_cache = {}
for c in cands:  # sans DOI : recherche par titre (titre identique exigé)
    if not c.get("doi") and c.get("titre"):
        js = get_json(f"{OPENALEX}/works", {"search": c["titre"][:200], "per-page": 1, "select": "doi,title"})
        w = ((js or {}).get("results") or [{}])[0]
        if w.get("doi") and sans_accent(w.get("title"))[:50] == sans_accent(c["titre"])[:50]:
            c["doi"] = nettoyer_doi(w["doi"])
for c in cands:
    d = c.get("doi")
    if d and not (c.get("titre") and c.get("annee") and c.get("auteur")):
        if d not in meta_cache:
            meta_cache[d] = get_json(f"{OPENALEX}/works/doi:{d}", {"select": "title,publication_year,authorships,cited_by_count"}) or {}
        w = meta_cache[d]
        c.setdefault("titre", w.get("title"))
        c["titre"] = c.get("titre") or w.get("title")
        c["annee"] = c.get("annee") or w.get("publication_year")
        aut = (w.get("authorships") or [{}])[0].get("author", {}).get("display_name", "") if w.get("authorships") else ""
        c["auteur"] = c.get("auteur") or (aut.split()[-1] if aut else None)
    if d:
        if d not in meta_cache:
            meta_cache[d] = get_json(f"{OPENALEX}/works/doi:{d}", {"select": "title,publication_year,authorships,cited_by_count"}) or {}
        c["citations"] = meta_cache[d].get("cited_by_count") or 0

# --- 3. Dédoublonnage : un fichier par article (le plus volumineux = le plus complet) --------
groupes = {}
for c in cands:
    cle = c.get("doi") or c.get("cle_index") or ("titre:" + sans_accent(c.get("titre") or c["chemin"].stem)[:60])
    groupes.setdefault(cle, []).append(c)

plan, index = [], {}
for cle, cs in groupes.items():
    cs.sort(key=lambda x: (x["action"] != "deplacer" or x["origine"] != (DOSSIER_PERSO.name if DOSSIER_PERSO else ""), -x["chemin"].stat().st_size))
    en_place = [x for x in cs if x["action"] == "en_place"]
    garde = en_place[0] if en_place else max(cs, key=lambda x: x["chemin"].stat().st_size)
    d = garde.get("doi")
    if en_place:  # déjà rangé : on ne bouge rien, on retire seulement les nouvelles copies du même article
        plan.append((garde, garde["chemin"], [c for c in cs if c is not garde]))
        index[d or cle] = INDEX.get(d or cle, {})
        continue
    theme = theme_doi.get(d) or theme_doi.get(cle) or next((c.get("theme_coll") for c in cs if c.get("theme_coll")), None) or "À classer"
    if "memoire collective" in sans_accent(garde.get("titre") or "") or "se souvenir ensemble" in sans_accent(garde.get("titre") or ""):
        theme = theme_doi.get(d) or "Mémoire collective"
    fond = bool(d and (d in fondateurs_listes or (garde.get("citations") or 0) >= SEUIL_CITATIONS))
    nom = f"{propre(garde.get('auteur') or 'Inconnu', 30)} {garde.get('annee') or 's.d.'} - {propre(garde.get('titre') or garde['chemin'].stem, 80)}.pdf"
    dest = ART / theme / (FONDATEUR if fond else "") / nom
    plan.append((garde, dest, [c for c in cs if c is not garde]))
    index[d or cle] = {"chemin": str(dest.relative_to(RACINE)), "theme": theme, "fondateur": fond,
                       "titre": garde.get("titre"), "annee": garde.get("annee"), "auteur": garde.get("auteur")}

# --- 4. Rapport / exécution -----------------------------------------------------------------
from collections import Counter
print(f"{len(cands)} fichiers trouvés -> {len(plan)} articles distincts")
print(Counter(i["theme"] for i in index.values()))
print("fondateurs :", sum(i["fondateur"] for i in index.values()))
for garde, dest, autres in sorted(plan, key=lambda x: str(x[1])):
    print(f"  [{garde['action']:8}] {str(dest.relative_to(ART))[:110]}   <- {garde['origine']}" +
          (f"  (+{len(autres)} doublon(s))" if autres else ""))

if APPLIQUER:
    for garde, dest, autres in plan:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if garde["action"] == "en_place":
            pass
        elif not dest.exists():
            (shutil.move if garde["action"] == "deplacer" else shutil.copy2)(str(garde["chemin"]), str(dest))
        elif garde["action"] == "deplacer" and garde["chemin"].resolve() != dest.resolve():
            garde["chemin"].unlink()
        for a in autres:  # doublons de l'agent ou du Bureau : supprimés seulement si une copie est rangée
            if a["action"] == "deplacer" and a["chemin"].exists() and dest.exists():
                a["chemin"].unlink()
    ancien = {}
    f_idx = DATA / "pdf_index.json"
    if f_idx.exists():
        ancien = json.loads(f_idx.read_text(encoding="utf-8"))
    ancien.update(index)
    # Corrections manuelles (titre erroné dans Zotero, article sans DOI…) : data/corrections_index.json
    f_corr = DATA / "corrections_index.json"
    for cle_c, champs in (json.loads(f_corr.read_text(encoding="utf-8")) if f_corr.exists() else {}).items():
        if cle_c in ancien:
            ancien[cle_c].update({k: v for k, v in champs.items() if not k.startswith("_")})
    for e in ancien.values():  # année toujours en nombre
        if isinstance(e.get("annee"), str) and e["annee"].isdigit():
            e["annee"] = int(e["annee"])
    sans_doi = [k for k in ancien if not k.startswith("10.")]
    if sans_doi:
        print("ATTENTION : PDF sans DOI dans l'index (à compléter dans data/doi_manuels.json si un DOI existe) :", sans_doi)
    tmp_idx = f_idx.with_suffix(".tmp")  # écriture sûre : jamais de fichier à moitié écrit
    tmp_idx.write_text(json.dumps(ancien, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp_idx.replace(f_idx)
    if _file:  # file d'ajout : nouvel emplacement des PDF rangés
        for k, e in _file.items():
            if k in ancien and ancien[k].get("chemin") and e.get("pdf") != ancien[k]["chemin"]:
                e["pdf"] = ancien[k]["chemin"]
        (DATA / "a_ajouter.json").write_text(json.dumps(_file, ensure_ascii=False, indent=1), encoding="utf-8")
    # copies orphelines dans les dossiers de thèmes : supprimées seulement si identiques (même taille) à un PDF indexé
    indexes = {(RACINE / e["chemin"]).resolve() for e in ancien.values() if e.get("chemin")}
    tailles = {p.stat().st_size for p in indexes if p.exists()}
    for p in ART.rglob("*.pdf"):
        if "_anciens" in str(p) or "_nouveaux" in str(p):
            continue
        if p.resolve() not in indexes and p.stat().st_size in tailles:
            print(f"  [doublon supprimé] {p.relative_to(ART)}")
            p.unlink()
    print("Rangement APPLIQUÉ.")
else:
    print("ESSAI À BLANC : rien n'a été déplacé (ajouter --appliquer).")
