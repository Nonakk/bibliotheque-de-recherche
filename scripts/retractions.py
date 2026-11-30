"""Veille des rétractations, corrections et errata pour TOUS les articles du projet
(corpus, références classées, fiches, PDF rangés). Source : Crossref, qui intègre la base Retraction Watch.
Signale toute notice qui « met à jour » un article : retraction, correction, erratum, expression of concern…
Produit : sorties/verifications/retractions.md (et liste les nouveautés depuis le dernier passage).
Usage : py scripts/retractions.py
"""
import json
import re

import requests

from commun import DATA, SORTIES, nettoyer_doi

dois = set()
for w in json.loads((DATA / "corpus.json").read_text(encoding="utf-8")).values():
    dois.add(nettoyer_doi(w.get("doi") or ""))
dois |= set(json.loads((DATA / "classement_refs.json").read_text(encoding="utf-8")))
idx = DATA / "pdf_index.json"
if idx.exists():
    dois |= {d for d in json.loads(idx.read_text(encoding="utf-8")) if d.startswith("10.")}
for f in (SORTIES / "fiches").glob("*.md"):
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", f.read_text(encoding="utf-8"))
    if m:
        dois.add(nettoyer_doi(m.group(1)))
dois = sorted(d for d in dois if d.startswith("10."))

S = requests.Session()
S.headers["User-Agent"] = "agent-revue-litterature/1.0"
alertes = []
for d in dois:
    try:
        r = S.get("https://api.crossref.org/works", params={"filter": f"updates:{d}", "rows": 20}, timeout=30)
        items = r.json()["message"]["items"] if r.ok else []
    except Exception:
        continue
    for it in items:
        for u in it.get("update-to", []):
            if nettoyer_doi(u.get("DOI", "")) == d:
                date = "-".join(str(x) for x in (u.get("updated", {}).get("date-parts") or [[None]])[0] if x)
                alertes.append({"doi": d, "type": u.get("type", "?"), "notice": it.get("DOI"),
                                "date": date, "titre": (it.get("title") or [""])[0][:120]})

f_etat = DATA / "retractions_vues.json"
vues = set(json.loads(f_etat.read_text(encoding="utf-8"))) if f_etat.exists() else set()
nouvelles = [a for a in alertes if a["notice"] not in vues]
f_etat.write_text(json.dumps(sorted({a["notice"] for a in alertes} | vues)), encoding="utf-8")

GRAVE = {"retraction", "removal", "withdrawal", "expression_of_concern"}
lignes = ["# Veille des rétractations et corrections", "", f"{len(dois)} articles contrôlés dans Crossref.", ""]
if not alertes:
    lignes.append("Aucune rétraction, correction ni erratum signalé.")
else:
    lignes += ["| Gravité | Type | Article (DOI) | Notice | Date | Nouveau ? |", "|---|---|---|---|---|---|"]
    for a in sorted(alertes, key=lambda a: a["type"] not in GRAVE):
        g = "🔴 GRAVE" if a["type"] in GRAVE else "🟡 à lire"
        lignes.append(f"| {g} | {a['type']} | {a['doi']} | https://doi.org/{a['notice']} | {a['date']} | "
                      f"{'oui' if a in nouvelles else 'non'} |")
    lignes += ["", "🔴 = l'article ne doit plus être cité tel quel. 🟡 = correction ou erratum : vérifier si un chiffre "
               "de la fiche est concerné."]
dest = SORTIES / "verifications"
dest.mkdir(parents=True, exist_ok=True)
(dest / "retractions.md").write_text("\n".join(lignes), encoding="utf-8")
print(f"{len(dois)} articles contrôlés ; {len(alertes)} notice(s), dont {len(nouvelles)} nouvelle(s).")
for a in alertes:
    print(f"  [{a['type']}] {a['doi']} -> {a['notice']} ({a['date']})")
