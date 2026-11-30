"""Découverte mensuelle « façon Research Rabbit » à partir du réseau de citations de la bibliothèque.

Trois pistes, comme dans Research Rabbit, mais calculées sur TOUTE la bibliothèque du chercheur :
1. Articles récents (« Later work ») : publiés sur la période, ils citent plusieurs articles de la bibliothèque.
2. Classiques manquants (« Earlier work ») : cités par plusieurs articles de la bibliothèque, absents de Zotero.
3. Articles proches (« Similar work ») : les plus souvent recommandés par OpenAlex comme proches des articles 5 étoiles.
Les articles déjà proposés un mois précédent ne reviennent pas (data/decouverte_vue.json).

Résultat : sorties/veille/decouverte_<date>.md (+ .xlsx). À lancer après construire_references.py.
Usage : py scripts/decouverte_mensuelle.py [jours]   (31 par défaut)
"""
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict

import openpyxl

from commun import DATA, OPENALEX, SORTIES, auteurs_courts, dois_zotero, get_json, oa_id, oa_par_ids, revue

JOURS = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 31
AUJ = dt.date.today()
DEPUIS = (AUJ - dt.timedelta(days=JOURS)).isoformat()
CHAMPS = ("id,doi,title,publication_year,publication_date,authorships,primary_location,cited_by_count,"
          "referenced_works,type,language")
LANGUES = set(json.loads((DATA.parent / "config.json").read_text(encoding="utf-8")).get("langues", ["en", "fr", "es"]))
TYPES_OK = {"article", "review", "book-chapter", "book", "preprint", "dissertation", None}
# Manuels de statistiques et de méthode quantitative : utiles, mais du bruit dans une découverte thématique
HORS_THEME = re.compile(r"mediation, moderation|conditional process|statistical power|power analys|structural equation|"
                        r"cutoff criteria|missing data|multiple imputation|regression analysis|regression-based|"
                        r"g\*power|effect sizes?\b|psychometric theory|coefficient alpha|confirmatory factor|"
                        r"multilevel (analysis|modeling)|linear mixed|lme4|bootstrap|statistical methods", re.I)
# Préfixes de DOI d'éditeurs hors du domaine (informatique, ingénierie) : souvent un mauvais rattachement
DOI_DOUTEUX = ("10.1145/", "10.1109/")
MAX_PISTE = 15  # pas plus de 15 pistes par voie : le but est de trouver l'essentiel, pas d'accumuler

cache = json.loads((DATA / "references_bibliotheque.json").read_text(encoding="utf-8"))
vues = json.loads((DATA / "references_vues.json").read_text(encoding="utf-8"))
classement = json.loads((DATA / "classement_refs.json").read_text(encoding="utf-8"))
f_vu = DATA / "decouverte_vue.json"
deja_vu = json.loads(f_vu.read_text(encoding="utf-8")) if f_vu.exists() else {}
zot = dois_zotero()

lib = {d: a for d, a in cache["articles"].items()}
lib_oa = {a["oa"]: d for d, a in lib.items() if a.get("oa")}
lib_dois = set(lib)


def doi_de(w):
    return (w.get("doi") or "").replace("https://doi.org/", "").lower()


def propre(w):
    """Écarte les titres vides, les langues hors config, les types non scientifiques et les manuels de statistiques."""
    t = (w.get("title") or "").strip()
    return (len(t) > 8 and (w.get("language") in LANGUES or not w.get("language"))
            and w.get("type") in TYPES_OK and not HORS_THEME.search(t))


def nouveau(cle, doi):
    return cle not in deja_vu and (not doi or (doi not in zot and doi not in lib_dois))


def court(d):
    a = lib.get(d, {})
    return f"{(a.get('auteurs') or '').split(',')[0].replace(' et al.', '')} {a.get('annee') or ''}".strip()


# --- 1. Articles récents qui citent la bibliothèque ---------------------------------------------
recents = {}
ids = sorted(lib_oa)
for k in range(0, len(ids), 40):
    curseur = "*"
    while curseur:
        js = get_json(f"{OPENALEX}/works", {"filter": f"cites:{'|'.join(ids[k:k + 40])},from_publication_date:{DEPUIS}",
                                            "select": CHAMPS, "per-page": 200, "cursor": curseur})
        if not js:
            break
        for w in js.get("results", []):
            recents[oa_id(w["id"])] = w
        curseur = (js.get("meta") or {}).get("next_cursor")
        if not js.get("results"):
            break
piste1 = []
for i, w in recents.items():
    cites = [lib_oa[oa_id(r)] for r in (w.get("referenced_works") or []) if oa_id(r) in lib_oa]
    d = doi_de(w)
    if len(cites) >= 2 and propre(w) and nouveau("W:" + i, d):
        piste1.append((len(cites), w, cites))
piste1.sort(key=lambda x: (-x[0], -(x[1].get("cited_by_count") or 0)))

# --- 2. Classiques manquants (cités par au moins 3 articles de la bibliothèque) ----------------
citants = defaultdict(list)
for d, a in vues["articles"].items():
    for l in a["liste"]:
        if l.get("k"):
            citants[l["k"]].append(d)
piste2 = []
for k, r in vues["refs"].items():
    if (r["nb"] >= 3 and not r["bib"] and not r["zot"] and r.get("doi", "") not in classement
            and len((r.get("titre") or "").strip()) > 8 and not HORS_THEME.search(r.get("titre") or "")
            and nouveau("R:" + k, r.get("doi"))):
        piste2.append((r["nb"], r, citants[k]))
piste2.sort(key=lambda x: (-x[0], -(x[1].get("cites") or 0)))

# --- 3. Articles proches des articles 5 étoiles (OpenAlex related_works) -----------------------
etoiles5 = []
for f in (SORTIES / "fiches").glob("*.md"):
    t = f.read_text(encoding="utf-8")
    if "★★★★★" in t.split("## Résumé")[0]:
        m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", t)
        if m and m.group(1).lower() in lib and lib[m.group(1).lower()].get("oa"):
            etoiles5.append(lib[m.group(1).lower()]["oa"])
proches = Counter()
source_proche = defaultdict(list)
for w in oa_par_ids(etoiles5, "id,related_works").values():
    for r in w.get("related_works") or []:
        proches[oa_id(r)] += 1
        source_proche[oa_id(r)].append(lib_oa.get(oa_id(w["id"]), ""))
candidats = [i for i, n in proches.most_common(150) if n >= 2 and i not in lib_oa]
meta3 = oa_par_ids(candidats, CHAMPS.replace(",referenced_works", ""))
piste3 = []
for i in candidats:
    w = meta3.get(i)
    if w and propre(w) and nouveau("W:" + i, doi_de(w)):
        piste3.append((proches[i], w, [s for s in source_proche[i] if s]))

# --- Écriture ------------------------------------------------------------------------------
def ligne_w(n, w, src, etiquette):
    d = doi_de(w)
    return {"piste": etiquette, "score": n, "titre": w.get("title") or "", "auteurs": auteurs_courts(w),
            "annee": w.get("publication_year"), "revue": revue(w)[0], "citations": w.get("cited_by_count") or 0,
            "doi": d, "lien": f"https://doi.org/{d}" if d else w.get("id"), "a_partir_de": ", ".join(court(s) for s in src[:6]),
            "cle": "W:" + oa_id(w["id"]), "type": w.get("type")}


lignes = [ligne_w(n, w, c, "1. Récents qui citent ta bibliothèque") for n, w, c in piste1[:MAX_PISTE]]
lignes += [{"piste": "2. Classiques manquants", "score": n, "titre": r["titre"], "auteurs": r["auteurs"], "annee": r["annee"],
            "revue": r["revue"], "citations": r["cites"], "doi": r.get("doi", ""), "lien": f"https://doi.org/{r['doi']}" if r.get("doi") else "",
            "a_partir_de": ", ".join(court(s) for s in c[:6]), "cle": "R:" + k, "type": r.get("type")}
           for (n, r, c), k in zip(piste2[:MAX_PISTE], [next(k for k, v in vues["refs"].items() if v is x[1]) for x in piste2[:MAX_PISTE]])]
lignes += [ligne_w(n, w, c, "3. Proches de tes articles 5 étoiles") for n, w, c in piste3[:MAX_PISTE]]
for l in lignes:
    l["alerte"] = ""
    if l["doi"].startswith(DOI_DOUTEUX) or (l.get("type") == "conference-paper"):
        l["alerte"] = "DOI à vérifier (rattaché à un éditeur hors du domaine)"
        l["lien"] = "https://scholar.google.com/scholar?q=" + re.sub(r"\s+", "+", l["titre"])
        l["doi"] = ""

(SORTIES / "veille").mkdir(exist_ok=True)
date = AUJ.isoformat()
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Découvertes"
cols = ["piste", "score", "titre", "auteurs", "annee", "revue", "citations", "doi", "lien", "a_partir_de", "alerte"]
ws.append(["Piste", "Score (nb de tes articles liés)", "Titre", "Auteurs", "Année", "Revue", "Citations (monde)", "DOI", "Lien", "Relié à tes articles", "Alerte"])
for l in lignes:
    ws.append([l[c] for c in cols])
wb.save(SORTIES / "veille" / f"decouverte_{date}.xlsx")

md = [f"# Découvertes façon Research Rabbit — {date}", "",
      f"Calculées sur le réseau de citations de ta bibliothèque ({len(lib)} articles). Période des articles récents : depuis le {DEPUIS}.",
      "Tri sur métadonnées (titres, citations), sans lecture : à trier comme la veille.", ""]
for titre_piste, expl in [("1. Récents qui citent ta bibliothèque", "publiés récemment, ils citent au moins 2 de tes articles"),
                          ("2. Classiques manquants", "cités par au moins 3 de tes articles, mais absents de Zotero"),
                          ("3. Proches de tes articles 5 étoiles", "recommandés par OpenAlex comme proches d'au moins 2 de tes articles 5 étoiles")]:
    sel = [l for l in lignes if l["piste"] == titre_piste]
    md += [f"## {titre_piste} ({len(sel)})", f"*{expl}*", ""]
    md += [f"- **{l['titre']}** — {l['auteurs']} ({l['annee']}), *{l['revue']}* · lié à {l['score']} de tes articles ({l['a_partir_de']}) · {l['lien']}" + (f" · ⚠ {l['alerte']}" if l["alerte"] else "") for l in sel] or ["- rien de nouveau"]
    md.append("")
(SORTIES / "veille" / f"decouverte_{date}.md").write_text("\n".join(md), encoding="utf-8")

for l in lignes:
    deja_vu[l["cle"]] = date
f_vu.write_text(json.dumps(deja_vu, ensure_ascii=False, indent=0), encoding="utf-8")
print(f"-> sorties/veille/decouverte_{date}.md : {sum(1 for l in lignes if l['piste'].startswith('1'))} récents, "
      f"{sum(1 for l in lignes if l['piste'].startswith('2'))} classiques manquants, {sum(1 for l in lignes if l['piste'].startswith('3'))} proches")
