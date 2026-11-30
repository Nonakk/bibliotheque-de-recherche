"""Bibliographies des articles de la bibliothèque (pour les vues « Références », « Carte » et « Explorer »).

Pour chaque article de la bibliothèque (PDF rangés + fiches) :
- la liste complète des références telle que déposée par l'éditeur (Crossref), dans l'ordre de la bibliographie ;
- complétée par OpenAlex (références reconnues, titres, auteurs, année, revue, nombre de citations).
Chaque référence est marquée : dans ta bibliothèque / dans Zotero / citée par combien de tes articles.

Résultat : data/references_bibliotheque.json (mis en cache : seuls les nouveaux articles sont interrogés ;
`--tout` pour tout recharger). Puis relancer py scripts/construire_recherche.py.
Usage : py scripts/construire_references.py [--tout]
"""
import json
import re
import sys
from collections import Counter

from commun import DATA, SORTIES, auteurs_courts, dois_zotero, titres_zotero_existants, get_json, nettoyer_doi, oa_id, oa_par_dois, oa_par_ids, revue
from commun import lire_json  # noqa: E402

DEST = DATA / "references_bibliotheque.json"
CHAMPS = "id,doi,title,publication_year,authorships,primary_location,cited_by_count,referenced_works,type"


def norm_titre(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())[:60]


def meta(w):
    return {"titre": w.get("title") or "", "auteurs": auteurs_courts(w), "annee": w.get("publication_year"),
            "revue": revue(w)[0], "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
            "oa": oa_id(w.get("id")), "cites": w.get("cited_by_count") or 0, "type": w.get("type") or "",
            "aut": [x["author"]["display_name"] for x in (w.get("authorships") or []) if x.get("author")][:25]}


# --- 1. Les articles de la bibliothèque --------------------------------------------------------
index_pdf = lire_json("pdf_index.json")
biblio = {nettoyer_doi(d) for d in index_pdf if d.startswith("10.")}
for f in (SORTIES / "fiches").glob("*.md"):
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", f.read_text(encoding="utf-8"))
    if m:
        biblio.add(nettoyer_doi(m.group(1)))

cache = json.loads(DEST.read_text(encoding="utf-8")) if DEST.exists() and "--tout" not in sys.argv else {}
articles = cache.get("articles", {})
refs_meta = cache.get("refs", {})
a_faire = sorted(d for d in biblio if d not in articles)
print(f"{len(biblio)} articles dans la bibliothèque, {len(a_faire)} à interroger")

# --- 2. OpenAlex pour les articles eux-mêmes ---------------------------------------------------
oa_biblio = oa_par_dois(a_faire, CHAMPS) if a_faire else {}

# --- 3. Crossref : la bibliographie complète, dans l'ordre -------------------------------------
for n, doi in enumerate(a_faire, 1):
    js = get_json(f"https://api.crossref.org/works/{doi}")
    msg = (js or {}).get("message") or {}
    w = oa_biblio.get(doi) or {}
    liste = []
    for r in msg.get("reference", []) or []:
        rd = nettoyer_doi(r["DOI"]) if r.get("DOI") else ""
        texte = r.get("unstructured") or " ".join(str(r.get(c, "")) for c in
                                                   ("author", "year", "article-title", "volume-title", "journal-title") if r.get(c))
        liste.append({"doi": rd, "texte": re.sub(r"\s+", " ", texte).strip(), "titre": r.get("article-title") or r.get("volume-title") or "",
                      "annee": r.get("year") or "", "auteur": r.get("author") or ""})
    source = "crossref" if liste else ""
    # Complément OpenAlex : références reconnues absentes de la liste Crossref (ou liste Crossref vide)
    oa_refs = [oa_id(x) for x in (w.get("referenced_works") or [])]
    articles[doi] = {"titre": w.get("title") or (msg.get("title") or [""])[0], "annee": w.get("publication_year"),
                     "auteurs": auteurs_courts(w) if w else "", "revue": revue(w)[0] if w else "",
                     "oa": oa_id(w.get("id")) if w else "", "cites": (w or {}).get("cited_by_count") or 0,
                     "aut": [x["author"]["display_name"] for x in ((w or {}).get("authorships") or []) if x.get("author")][:25],
                     "refs": liste, "oa_refs": oa_refs, "source": source or ("openalex" if oa_refs else "aucune")}
    print(f"[{n}/{len(a_faire)}] {doi} : {len(liste)} réf. Crossref, {len(oa_refs)} OpenAlex")

# --- 4. Métadonnées de toutes les références (OpenAlex) ----------------------------------------
tous_dois = {r["doi"] for a in articles.values() for r in a["refs"] if r["doi"]}
manque_dois = sorted(d for d in tous_dois if d not in refs_meta)
print(f"{len(tous_dois)} références avec DOI, {len(manque_dois)} à décrire")
for d, w in oa_par_dois(manque_dois, CHAMPS.replace(",referenced_works", "")).items():
    refs_meta[d] = meta(w)
deja_oa = {m["oa"] for m in refs_meta.values()}
manque_ids = sorted({i for a in articles.values() for i in a["oa_refs"]} - deja_oa)
print(f"{len(manque_ids)} références OpenAlex sans DOI Crossref à décrire")
for i, w in oa_par_ids(manque_ids, CHAMPS.replace(",referenced_works", "")).items():
    m = meta(w)
    refs_meta[m["doi"] or "W:" + i] = m

# --- 5. Assemblage : une liste par article, clés communes, compteurs ---------------------------
cle_par_oa = {m["oa"]: k for k, m in refs_meta.items() if m.get("oa")}
# Doublons (même ouvrage sous plusieurs fiches OpenAlex : livre, chapitre, réédition) : une seule clé par titre
groupes = {}
for k, m in refs_meta.items():
    t = norm_titre(m.get("titre"))
    if len(t) > 20:
        groupes.setdefault(t, []).append(k)
canon = {}
for ks in groupes.values():
    best = max(ks, key=lambda k: (bool(refs_meta[k].get("doi")), refs_meta[k].get("cites") or 0))
    for k in ks:
        canon[k] = best
cle_par_titre = {norm_titre(m["titre"]): k for k, m in refs_meta.items() if len(norm_titre(m["titre"])) > 15}
zot = dois_zotero()
zot_titres = {norm_titre(t) for t in titres_zotero_existants() if len(norm_titre(t)) > 15}
bibl_titres = {norm_titre(a["titre"]): d for d, a in articles.items() if len(norm_titre(a["titre"])) > 15}

sortie_articles, compte = {}, Counter()
for doi, a in articles.items():
    vus, lignes = set(), []
    for r in a["refs"]:
        k = r["doi"] if r["doi"] in refs_meta else cle_par_titre.get(norm_titre(r["titre"])) if r["titre"] else None
        if not k and r["doi"]:
            k = r["doi"]
            refs_meta.setdefault(k, {"titre": r["titre"], "auteurs": r["auteur"], "annee": r["annee"], "revue": "",
                                     "doi": r["doi"], "oa": "", "cites": 0, "type": ""})
        k = canon.get(k, k) if k else k
        if k:
            if k in vus:
                continue
            vus.add(k)
            lignes.append({"k": k})
        else:
            lignes.append({"t": r["texte"]})
    for i in a["oa_refs"]:
        k = cle_par_oa.get(i)
        k = canon.get(k, k) if k else k
        if k and k not in vus:
            vus.add(k)
            lignes.append({"k": k, "oa_seul": True})
    compte.update(vus)
    sortie_articles[doi] = {**{c: a.get(c) for c in ("titre", "annee", "auteurs", "revue", "cites", "source", "aut")}, "liste": lignes}

refs_sortie = {}
for k, m in refs_meta.items():
    if k not in compte:
        continue
    d = m.get("doi") or ""
    dans_bib = d in biblio or (len(norm_titre(m["titre"])) > 15 and norm_titre(m["titre"]) in bibl_titres)
    refs_sortie[k] = {**m, "nb": compte[k], "bib": bool(dans_bib), "zot": bool((d and d in zot) or (len(norm_titre(m["titre"])) > 15 and norm_titre(m["titre"]) in zot_titres))}

DEST.write_text(json.dumps({"articles": articles, "refs": refs_meta}, ensure_ascii=False), encoding="utf-8")
(DATA / "references_vues.json").write_text(json.dumps({"articles": sortie_articles, "refs": refs_sortie},
                                                      ensure_ascii=False), encoding="utf-8")
sans = [d for d, a in sortie_articles.items() if not a["liste"]]
print(f"-> {len(sortie_articles)} articles, {len(refs_sortie)} références distinctes "
      f"({sum(1 for r in refs_sortie.values() if r['nb'] >= 2)} citées par au moins 2 de tes articles). "
      f"Sans bibliographie disponible : {len(sans)}")
