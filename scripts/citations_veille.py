"""Nombre de citations dans le monde des articles de la veille (bibliothèque annexe), pour la vue « 📡 Veille ».

Pour chaque article du registre de la veille qui a un DOI : nombre de citations (OpenAlex), année, et les articles
de ta bibliothèque qu'il cite (d'après ses références OpenAlex). Mis en cache dans data/veille_citations.json ;
un article n'est réinterrogé que si son relevé a plus de 7 jours (`--tout` pour tout recharger).
Lancé automatiquement par construire_recherche.py (sans réseau, il garde simplement le cache).
Usage : py scripts/citations_veille.py [--tout]
"""
import datetime as dt
import json
import sys

from commun import DATA, oa_id, oa_par_dois

DEST = DATA / "veille_citations.json"
DUREE = dt.timedelta(days=7)
CHAMPS = "id,doi,publication_year,cited_by_count,referenced_works"


def lire_json(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def mettre_a_jour(tout=False):
    registre = lire_json(DATA / "veille_registre.json", {})
    cache = lire_json(DEST, {})
    maintenant = dt.datetime.now()
    dois = sorted({(e.get("doi") or "").lower().strip() for e in registre.values()} - {""})
    a_faire = [d for d in dois if tout or d not in cache
               or maintenant - dt.datetime.fromisoformat(cache[d].get("releve", "2000-01-01")) > DUREE]
    if a_faire:
        trouves = oa_par_dois(a_faire, CHAMPS)
        jour = maintenant.isoformat(timespec="seconds")
        for d in a_faire:
            w = trouves.get(d)
            if w:
                cache[d] = {"cites": w.get("cited_by_count") or 0, "annee": w.get("publication_year"),
                            "refs": [oa_id(r) for r in (w.get("referenced_works") or [])], "releve": jour}
            elif d not in cache:
                cache[d] = {"cites": None, "refs": [], "releve": jour}  # inconnu d'OpenAlex : on réessaiera dans 7 jours
        tmp = DEST.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(DEST)
    return cache, len(a_faire)


def pour_la_page(cache):
    """Ce que la page affiche : citations, date du relevé, et les articles de la bibliothèque que l'article cite."""
    biblio = lire_json(DATA / "references_bibliotheque.json", {}).get("articles", {})
    doi_par_oa = {a["oa"]: d for d, a in biblio.items() if a.get("oa")}
    return {d: {"cites": c["cites"], "annee": c.get("annee"), "releve": c.get("releve", "")[:10],
                "cite_bib": sorted({doi_par_oa[r] for r in c.get("refs", []) if r in doi_par_oa})}
            for d, c in cache.items() if c.get("cites") is not None}


if __name__ == "__main__":
    cache, n = mettre_a_jour("--tout" in sys.argv)
    page = pour_la_page(cache)
    print(f"Veille : {n} article(s) interrogé(s) dans OpenAlex ; {len(page)} avec un nombre de citations "
          f"({sum(1 for x in page.values() if x['cite_bib'])} citent au moins un article de ta bibliothèque).")
