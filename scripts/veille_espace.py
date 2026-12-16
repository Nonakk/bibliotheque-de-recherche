"""Veille propre à chaque espace de la bibliothèque (autre que l'espace principal), réglée depuis la page.

- Réglages : data/veille_espaces.json → {espace: {mots_cles, exclure, frequence_jours, max_articles,
  premiere_periode_jours, annee_min, types, actif, derniere}}.
- Articles trouvés : data/veille_espace_<espace>.json (même forme que la veille principale, à part :
  la veille de l'espace principal, ses fichiers et sa collection Zotero ne sont jamais touchés).
- Recherche : OpenAlex (mots-clés, articles publiés depuis la dernière veille), sans les articles déjà
  dans la bibliothèque ni déjà proposés. Les mieux classés (pertinence OpenAlex, nombre de mots-clés
  trouvés, citations) sont gardés, dans la limite choisie.
- « Ajouter à ma bibliothèque » : l'article part dans la file d'ajout (scripts/ajout_article.py) avec son
  espace : PDF libre, fiche, collection Zotero de l'espace.
- Zotero : au premier réglage avec des mots-clés, une sous-collection « Veille » est créée dans la collection
  de l'espace ; chaque article en veille y est ajouté. « Ajouter à ma bibliothèque » le passe dans la collection
  de l'espace ; « Écarter » le met à la corbeille (s'il a été créé par la veille, récupérable 30 jours) ;
  « Remettre en veille » le ressort.
Rien n'est jamais supprimé.
"""
import datetime as dt
import json
import math
import re
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from commun import CONFIG, DATA, OPENALEX, get_json, nettoyer_doi  # noqa: E402

F_CONF = DATA / "veille_espaces.json"
VERROU = threading.Lock()
DEFAUT = {"mots_cles": [], "exclure": [], "frequence_jours": 30, "max_articles": 20,
          "premiere_periode_jours": 365, "annee_min": None, "types": ["article", "review"],
          "actif": True, "derniere": ""}


def _lire(f, defaut):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except Exception:
        return defaut


def _ecrire(f, d):
    f = Path(f)
    t = f.with_suffix(".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    t.replace(f)


def espaces_secondaires():
    E = CONFIG.get("espaces") or []
    return {e["id"]: e for e in E[1:]}


def _ok(espace):
    if espace not in espaces_secondaires():
        raise ValueError("espace inconnu")
    return espace


def f_registre(espace):
    return DATA / f"veille_espace_{re.sub(r'[^a-z0-9-]', '', _ok(espace))}.json"


def reglages(espace=None):
    conf = _lire(F_CONF, {})
    tout = {e: {**DEFAUT, **conf.get(e, {})} for e in espaces_secondaires()}
    for e, c in tout.items():
        c["prochaine"] = (dt.date.fromisoformat(c["derniere"][:10]) + dt.timedelta(days=int(c["frequence_jours"]))
                          ).isoformat() if c["derniere"] else ""
        c["en_veille"] = sum(1 for x in registre(e).values() if x.get("statut") == "en_veille")
    return tout[espace] if espace else tout


def enregistrer_reglages(espace, nouveaux):
    _ok(espace)
    with VERROU:
        conf = _lire(F_CONF, {})
        c = {**DEFAUT, **conf.get(espace, {})}
        mots = lambda v: [m.strip() for m in (v if isinstance(v, list) else str(v).split("\n")) if m.strip()][:30]
        if "mots_cles" in nouveaux:
            c["mots_cles"] = mots(nouveaux["mots_cles"])
        if "exclure" in nouveaux:
            c["exclure"] = mots(nouveaux["exclure"])
        for k, lo, hi in (("frequence_jours", 1, 365), ("max_articles", 1, 100), ("premiere_periode_jours", 7, 3650)):
            if k in nouveaux:
                c[k] = max(lo, min(hi, int(nouveaux[k])))
        if "annee_min" in nouveaux:
            c["annee_min"] = int(nouveaux["annee_min"]) if str(nouveaux["annee_min"] or "").isdigit() else None
        if "types" in nouveaux:
            c["types"] = [t for t in nouveaux["types"] if t in ("article", "review", "book-chapter", "book", "preprint")] or ["article"]
        if "actif" in nouveaux:
            c["actif"] = bool(nouveaux["actif"])
        conf[espace] = c
        _ecrire(F_CONF, conf)
    if c["mots_cles"]:  # la veille est créée : sa collection Zotero aussi
        _en_fond(collection_veille, espace)
    return reglages(espace)


# ---------- Zotero : sous-collection « Veille » de l'espace ----------
def collection_veille(espace, creer=True):
    import veille_registre as VR
    conf = _lire(F_CONF, {})
    cle = (conf.get(espace) or {}).get("zotero_veille_key")
    if cle:
        return cle
    parent = espaces_secondaires()[espace].get("collection_key")
    if not parent:
        return None
    cols = VR._api("GET", f"/collections/{parent}/collections", params={"limit": 100}).json()
    cle = next((c["key"] for c in cols if c["data"]["name"] == "Veille"), None)
    if not cle and creer:
        r = VR._api("POST", "/collections", json=[{"name": "Veille", "parentCollection": parent}])
        cle = r.json()["successful"]["0"]["key"]
    if cle:
        with VERROU:
            conf = _lire(F_CONF, {})
            conf.setdefault(espace, {**DEFAUT})["zotero_veille_key"] = cle
            _ecrire(F_CONF, conf)
    return cle


def aligner_zotero(espace, cles=None):
    """Met la sous-collection « Veille » de l'espace en accord avec sa veille."""
    import veille_registre as VR
    col = collection_veille(espace)
    if not col:
        return
    principale = espaces_secondaires()[espace].get("collection_key")
    reg = registre(espace)
    a_creer, maj = [], {}
    for cle, e in reg.items():
        if cles and cle not in cles:
            continue
        connus = e.get("zotero") or []
        items = VR.items_par_doi(e.get("doi"), connus)
        for it in items:
            cols, d = list(it["data"].get("collections", [])), {}
            cree = it["key"] in (e.get("zotero_cree") or [])
            if e["statut"] == "en_veille":
                if it["data"].get("deleted") and cree:
                    d["deleted"] = 0
                if col not in cols:
                    d["collections"] = cols + [col]
            elif e["statut"] == "integre":
                nouv = [c for c in cols if c != col] + ([principale] if principale and principale not in cols else [])
                if nouv != cols:
                    d["collections"] = nouv
            elif e["statut"] == "ecarte" and not it["data"].get("deleted"):
                d = {"deleted": 1} if cree and cols == [col] else ({"collections": [c for c in cols if c != col]} if col in cols else {})
            if d:
                VR._patch(it, d)
        maj[cle] = {"zotero": [it["key"] for it in items] or connus}
        if not items and e["statut"] == "en_veille":
            a_creer.append(cle)
    for k in range(0, len(a_creer), 50):
        lot = a_creer[k:k + 50]
        r = VR._api("POST", "/items", json=[{**VR._nouvel_item(reg[c], col),
                                             "tags": [{"tag": f"Veille {reg[c]['ajoute_le']}"}, {"tag": "Veille de l'espace"}]} for c in lot])
        for i, v in (r.json().get("successful") or {}).items():
            maj[lot[int(i)]] = {"zotero": [v["key"]], "zotero_cree": [v["key"]]}
    with VERROU:
        reg = registre(espace)
        for cle, m in maj.items():
            if cle in reg:
                reg[cle].update(m)
        _ecrire(f_registre(espace), reg)


def _en_fond(fn, *a):
    def tache():
        try:
            fn(*a)
        except Exception as ex:
            print("Zotero (veille de l'espace) :", ex)
    threading.Thread(target=tache, daemon=True).start()


def registre(espace):
    return _lire(f_registre(espace), {})


def _deja_dans_bibliotheque():
    dois = set()
    for nom in ("pdf_index.json", "suivi_fiches.json", "a_ajouter.json", "classement_refs.json"):
        dois |= {nettoyer_doi(k) for k in _lire(DATA / nom, {}) if str(k).startswith("10.")}
    return dois


def _resume(inv):
    if not inv:
        return ""
    pos = sorted((p, mot) for mot, ps in inv.items() for p in ps)
    return " ".join(m for _, m in pos)[:2000]


def lancer(espace, forcer=False):
    """Fait une veille pour l'espace si elle est due (ou tout de suite avec forcer). Renvoie le nombre d'ajouts."""
    c = reglages(espace)
    if not c["mots_cles"] or (not forcer and (not c["actif"] or (c["prochaine"] and c["prochaine"] > dt.date.today().isoformat()))):
        return 0
    depuis = c["derniere"][:10] if c["derniere"] else (dt.date.today() - dt.timedelta(days=int(c["premiere_periode_jours"]))).isoformat()
    filtres = [f"from_publication_date:{depuis}", "type:" + "|".join(c["types"])]
    if c["annee_min"]:
        filtres.append(f"publication_year:>{int(c['annee_min']) - 1}")
    trouves = {}
    for mot in c["mots_cles"]:
        try:
            r = get_json(f"{OPENALEX}/works", {"search": mot, "filter": ",".join(filtres), "per-page": 50,
                                                "select": "id,doi,title,publication_year,authorships,primary_location,"
                                                          "cited_by_count,relevance_score,abstract_inverted_index,best_oa_location,type"})
        except Exception:
            continue
        for w in (r or {}).get("results", []):
            doi = nettoyer_doi(w.get("doi") or "")
            if not doi or not w.get("title"):
                continue
            x = trouves.setdefault(doi, {"w": w, "mots": [], "score": 0.0})
            x["mots"].append(mot)
            x["score"] += float(w.get("relevance_score") or 0)
    exclus = [m.lower() for m in c["exclure"]]
    with VERROU:
        reg = registre(espace)
        deja = _deja_dans_bibliotheque() | set(reg)
        cands = [(d, x) for d, x in trouves.items() if d not in deja
                 and not any(m in (x["w"]["title"] or "").lower() for m in exclus)]
        cands.sort(key=lambda dx: (len(dx[1]["mots"]), dx[1]["score"] + 10 * math.log1p(dx[1]["w"].get("cited_by_count") or 0)), reverse=True)
        auj = dt.date.today().isoformat()
        for doi, x in cands[:int(c["max_articles"])]:
            w = x["w"]
            aut = [a.get("author", {}).get("display_name", "") for a in w.get("authorships") or []]
            src = ((w.get("primary_location") or {}).get("source") or {})
            reg[doi] = {"cle": doi, "doi": doi, "lien": f"https://doi.org/{doi}", "titre": w["title"],
                        "auteurs": ", ".join(aut[:3]) + (" et al." if len(aut) > 3 else ""), "auteurs_complets": aut,
                        "annee": str(w.get("publication_year") or ""), "revue": src.get("display_name") or "",
                        "provenance": "veille de l'espace", "tri": "À garder",
                        "pourquoi": "Trouvé par : " + ", ".join(x["mots"]),
                        "pertinence_estimee": min(5, 2 + len(x["mots"])), "veilles": [auj], "ajoute_le": auj,
                        "statut": "en_veille", "decision_le": "", "resume": _resume(w.get("abstract_inverted_index")),
                        "pdf_libre": (w.get("best_oa_location") or {}).get("pdf_url") or "", "pdf": "",
                        "type": w.get("type") or "article", "espace": espace}
        _ecrire(f_registre(espace), reg)
        conf = _lire(F_CONF, {})
        conf.setdefault(espace, {**DEFAUT})["derniere"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        _ecrire(F_CONF, conf)
    _en_fond(aligner_zotero, espace)
    return min(len(cands), int(c["max_articles"]))


def decider(espace, cle, statut):
    if statut not in ("a_integrer", "ecarte", "en_veille"):
        raise ValueError("statut")
    with VERROU:
        reg = registre(espace)
        e = reg[cle]
        e["statut"], e["decision_le"] = statut, dt.date.today().isoformat()
        _ecrire(f_registre(espace), reg)
    if statut != "a_integrer":
        _en_fond(aligner_zotero, espace, [cle])
    else:  # même chemin qu'un article ajouté à la main dans l'espace
        import ajout_article as A
        A.ajouter({"doi": e["doi"], "titre": e["titre"], "auteurs": e.get("auteurs_complets") or [e["auteurs"]],
                   "annee": int(e["annee"]) if str(e["annee"]).isdigit() else None, "revue": e.get("revue", ""),
                   "pdf_libre": e.get("pdf_libre", ""), "resume": e.get("resume", ""), "espace": espace}, None)
        with VERROU:
            reg = registre(espace)
            reg[cle]["statut"] = "integre"
            _ecrire(f_registre(espace), reg)
            e = reg[cle]
        if e.get("zotero"):  # déjà dans Zotero (collection Veille) : on relie, on ne recrée pas
            A.maj(e["doi"], zotero_key=e["zotero"][0])
        _en_fond(aligner_zotero, espace, [cle])
    return e


def veilles_dues():
    """Lancé par le serveur toutes les heures : chaque espace dont la veille est due."""
    for esp in espaces_secondaires():
        try:
            lancer(esp)
        except Exception as ex:
            print("Veille de l'espace", esp, ":", ex)


if __name__ == "__main__":
    for esp in ([a for a in sys.argv[1:] if not a.startswith("--")] or espaces_secondaires()):
        print(esp, ":", lancer(esp, forcer="--forcer" in sys.argv), "article(s) ajouté(s)")
