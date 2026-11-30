"""Telecharge le texte integral en ACCES LIBRE des references classees (data/classement_refs.json),
via les liens legaux recenses par OpenAlex (editeur en open access, depots d'archives ouvertes...).
PDF ranges dans articles_references/ (nom : Auteur_Annee_DOI.pdf). Un PDF deja present n'est pas retelecharge.
Resultat dans data/telechargements.json (ok / echec + raison).

Usage : py scripts/telecharger_oa.py
"""
import json
import re

from commun import DATA, RACINE, SESSION, oa_par_dois
from commun import lire_json  # noqa: E402

DOSSIER = RACINE / "articles" / "_nouveaux"
DOSSIER.mkdir(exist_ok=True)
cl = lire_json("classement_refs.json")
f_etat = DATA / "telechargements.json"
etat = json.loads(f_etat.read_text(encoding="utf-8")) if f_etat.exists() else {}

dois = [k for k in cl if k.startswith("10.")]
meta = oa_par_dois(dois, "doi,authorships,publication_year,open_access,best_oa_location,locations")


def nom_fichier(w, doi):
    a = (w.get("authorships") or [{}])[0].get("author", {}).get("display_name", "inconnu").split()[-1]
    return re.sub(r"[^\w\-.]", "_", f"{a}_{w.get('publication_year')}_{doi.replace('/', '_')}")[:90] + ".pdf"


f_idx = DATA / "pdf_index.json"
deja = json.loads(f_idx.read_text(encoding="utf-8")) if f_idx.exists() else {}

for doi in sorted(dois, key=lambda d: -cl[d].get("pertinence_projet", 0)):
    if doi in deja and (RACINE / deja[doi]["chemin"]).exists():
        etat[doi] = {"statut": "ok", "fichier": deja[doi]["chemin"]}  # déjà rangé par thème
        continue
    w = meta.get(doi)
    if not w or not (w.get("open_access") or {}).get("is_oa"):
        etat[doi] = {"statut": "payant", "fichier": None}
        continue
    cible = DOSSIER / nom_fichier(w, doi)
    if cible.exists():
        etat[doi] = {"statut": "ok", "fichier": cible.name}
        continue
    urls = [loc.get("pdf_url") for loc in [w.get("best_oa_location") or {}] + (w.get("locations") or [])]
    urls = list(dict.fromkeys(u for u in urls if u))
    raison = "aucun lien PDF"
    for u in urls:
        try:
            r = SESSION.get(u, timeout=60, allow_redirects=True,
                            headers={"Accept": "application/pdf,*/*", "User-Agent": "Mozilla/5.0"})
            if r.ok and r.content[:5] == b"%PDF-":
                cible.write_bytes(r.content)
                etat[doi] = {"statut": "ok", "fichier": cible.name, "source": u}
                break
            raison = f"pas un PDF ({r.status_code}) : {u}"
        except Exception as e:
            raison = f"erreur : {e}"[:200]
    else:
        etat[doi] = {"statut": "echec", "fichier": None, "raison": raison,
                     "page": (w.get("best_oa_location") or {}).get("landing_page_url")}
    print(f"[{etat[doi]['statut']:>6}] {doi}")

f_etat.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
from collections import Counter
print(Counter(v["statut"] for v in etat.values()))
