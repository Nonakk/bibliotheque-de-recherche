"""Second essai pour les acces libres en echec : Semantic Scholar (openAccessPdf), Europe PMC, puis
lien PDF trouve dans la page d'accueil de l'article (meta citation_pdf_url).
Usage : py scripts/telecharger_oa_secours.py
"""
import json
import re

from commun import DATA, RACINE, SESSION, get_json

DOSSIER = RACINE / "articles" / "_nouveaux"
f_etat = DATA / "telechargements.json"
etat = json.loads(f_etat.read_text(encoding="utf-8"))
NAV = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/124.0 Safari/537.36", "Accept": "application/pdf,text/html,*/*"}


def essayer(url):
    try:
        r = SESSION.get(url, timeout=60, headers=NAV, allow_redirects=True)
    except Exception:
        return None, None
    if r.ok and r.content[:5] == b"%PDF-":
        return r.content, None
    if r.ok and "html" in r.headers.get("content-type", ""):
        m = re.search(r'name="citation_pdf_url"\s+content="([^"]+)"', r.text) or \
            re.search(r'content="([^"]+)"\s+name="citation_pdf_url"', r.text)
        return None, m.group(1) if m else None
    return None, None


for doi, e in etat.items():
    if e["statut"] != "echec":
        continue
    candidats = []
    s2 = get_json(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}", {"fields": "openAccessPdf"})
    if s2 and (s2.get("openAccessPdf") or {}).get("url"):
        candidats.append(s2["openAccessPdf"]["url"])
    epmc = get_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                    {"query": f'DOI:"{doi}"', "format": "json", "resultType": "core"})
    for res in ((epmc or {}).get("resultList") or {}).get("result", []):
        for u in ((res.get("fullTextUrlList") or {}).get("fullTextUrl") or []):
            if u.get("documentStyle") == "pdf" and u.get("availability") in ("Open access", "Free"):
                candidats.append(u["url"])
    if e.get("page"):
        candidats.append(e["page"])
    candidats.append(f"https://doi.org/{doi}")
    for u in dict.fromkeys(candidats):
        pdf, lien = essayer(u)
        if not pdf and lien:
            pdf, _ = essayer(lien)
        if pdf:
            nom = re.sub(r"[^\w\-.]", "_", f"{doi.replace('/', '_')}")[:90] + ".pdf"
            (DOSSIER / nom).write_bytes(pdf)
            etat[doi] = {"statut": "ok", "fichier": nom, "source": u}
            break
    print(f"[{etat[doi]['statut']:>6}] {doi}")

f_etat.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
from collections import Counter
print(Counter(v["statut"] for v in etat.values()))
