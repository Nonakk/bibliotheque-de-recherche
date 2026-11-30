"""Etape 2 - Identifie chaque article du corpus, recupere ses references et classe :
references les plus citees, auteurs, revues, poids global. Produit :
  sorties/Revue_litterature.xlsx   (tableau de bord Excel)
  sorties/graphe_citations.html    (carte des liens entre articles)
  data/corpus.json                 (donnees brutes)

Usage : py scripts/analyser_corpus.py
"""
import collections
import json
import math

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from commun import (CONFIG, DATA, DOI_RE, SORTIES, auteurs_courts, dois_zotero, get_json, nettoyer_doi,
                    oa_id, oa_par_dois, oa_par_ids, OPENALEX, references_crossref, revue, sources_par_ids)

SORTIES.mkdir(exist_ok=True)
CHAMPS = ("id,doi,title,publication_year,authorships,primary_location,cited_by_count,"
          "referenced_works,fwci,type,primary_topic")

# --- 1. Identifier les articles du corpus -------------------------------------------------
manuels = {}
f_man = DATA / "doi_manuels.json"   # {"nom_du_fichier": "10.xxxx/yyyy"} pour les PDF sans DOI lisible
if f_man.exists():
    manuels = json.loads(f_man.read_text(encoding="utf-8"))

corpus = {}
for txt in sorted((DATA / "textes").glob("*.txt")):
    doi = manuels.get(txt.stem)
    if not doi:
        m = DOI_RE.search(txt.read_text(encoding="utf-8")[:8000])
        doi = nettoyer_doi(m.group(0)) if m else None
    if not doi:
        print(f"[?] Pas de DOI trouve pour {txt.stem} -> ajoutez-le dans data/doi_manuels.json")
        continue
    w = get_json(f"{OPENALEX}/works/doi:{doi}", {"select": CHAMPS})
    if not w:
        print(f"[?] {txt.stem} : DOI {doi} inconnu d'OpenAlex")
        continue
    refs = [oa_id(r) for r in w.get("referenced_works", [])]
    source_refs = "OpenAlex"
    if len(refs) < 5:  # liste vide ou tronquee -> Crossref
        dois_refs = references_crossref(doi)
        trouves = oa_par_dois(dois_refs, "id,doi")
        refs = sorted(set(refs) | {oa_id(x["id"]) for x in trouves.values()})
        source_refs = "Crossref"
    w["fichier"] = txt.stem
    w["refs"] = refs
    w["source_refs"] = source_refs
    corpus[oa_id(w["id"])] = w
    print(f"[OK] {txt.stem} -> {w['title'][:70]} ({len(refs)} references, via {source_refs})")

# --- 2. Agreger les references -------------------------------------------------------------
cite_par = collections.defaultdict(set)   # ref -> articles du corpus qui la citent
for cid, w in corpus.items():
    for r in w["refs"]:
        cite_par[r].add(cid)

refs_meta = oa_par_ids(list(cite_par), CHAMPS.replace(",referenced_works", ""))
refs_meta.update(corpus)
sources = sources_par_ids([revue(w)[1] for w in refs_meta.values()])
en_zotero = dois_zotero()


REVUES_REF = {r.lower() for r in CONFIG["revues_reference"]}
MEGA = {r.lower() for r in CONFIG["megarevues"]}
METHODO_REVUES = ("statistic", "biometri", "psychological methods", "behavior research methods",
                  "research synthesis", "structural equation", "multivariate", "statistical software")
METHODO_MOTS = ("meta-analy", "r package", "mixed-effects", "regression", "normality", "heterogeneity",
                "publication bias", "power analysis", "missing data", "confidence interval", "bayes factor",
                "multilevel", "statistical", "fit indexes", "methods of", "file drawer")


def prestige(h, nom):
    n = (nom or "").lower()
    if n in REVUES_REF:
        return "Revue de reference du domaine"
    if n in MEGA:
        return "Megarevue (acces ouvert)"
    if h is None:
        return ""
    return ("Tres prestigieuse" if h >= 200 else "Prestigieuse" if h >= 100
            else "Reconnue" if h >= 50 else "Peu indexee")


def est_methodo(titre, nom_revue):
    t, r = (titre or "").lower(), (nom_revue or "").lower()
    return any(m in r for m in METHODO_REVUES) or any(m in t for m in METHODO_MOTS)


n_corpus = max(len(corpus), 1)
max_cit = max([w.get("cited_by_count", 0) for w in refs_meta.values()] + [1])
lignes = []
for rid, w in refs_meta.items():
    nom_revue, sid = revue(w)
    st = (sources.get(sid) or {}).get("summary_stats") or {}
    h = st.get("h_index")
    freq = len(cite_par.get(rid, ()))
    cit = w.get("cited_by_count", 0) or 0
    pr = prestige(h, nom_revue)
    note_revue = (1.0 if pr.startswith("Revue de reference") else 0.5 if pr.startswith("Megarevue")
                  else min(h or 0, 300) / 300)
    # Score de poids (0-100) : 60 % presence dans le corpus, 25 % citations mondiales, 15 % revue
    score = (60 * freq / n_corpus
             + 25 * math.log1p(cit) / math.log1p(max_cit)
             + 15 * note_revue)
    doi = (w.get("doi") or "").replace("https://doi.org/", "").lower()
    lignes.append({
        "id": rid, "dans_corpus": rid in corpus, "freq": freq,
        "cite_par": "; ".join(sorted(corpus[c]["fichier"] for c in cite_par.get(rid, ()))),
        "titre": w.get("title") or "", "auteurs": auteurs_courts(w), "annee": w.get("publication_year"),
        "revue": nom_revue, "h_revue": h, "prestige": pr,
        "methodo": est_methodo(w.get("title"), nom_revue),
        "impact_2ans": round(st.get("2yr_mean_citedness") or 0, 2),
        "citations": cit, "fwci": round(w.get("fwci") or 0, 2),
        "theme_openalex": ((w.get("primary_topic") or {}).get("display_name") or ""),
        "doi": doi, "zotero": "oui" if doi and doi in en_zotero else "non",
        "score": round(score, 1), "authorships": w.get("authorships", []),
    })
lignes.sort(key=lambda x: (-x["score"], -x["citations"]))

# Auteurs : nombre d'articles du corpus qui les citent + nombre d'oeuvres citees
auteurs = collections.defaultdict(lambda: {"oeuvres": set(), "citant": set(), "citations": 0, "inst": ""})
for l in lignes:
    for a in l["authorships"]:
        if not a.get("author"):
            continue
        A = auteurs[a["author"]["display_name"]]
        A["oeuvres"].add(l["id"])
        A["citant"].update(cite_par.get(l["id"], ()))
        A["citations"] += l["citations"]
        if a.get("institutions") and not A["inst"]:
            A["inst"] = a["institutions"][0].get("display_name", "")

revues = collections.defaultdict(lambda: {"n": 0, "citant": set(), "h": None, "impact": 0, "prestige": ""})
for l in lignes:
    if not l["revue"]:
        continue
    R = revues[l["revue"]]
    R["n"] += 1
    R["citant"].update(cite_par.get(l["id"], ()))
    R["h"], R["impact"], R["prestige"] = l["h_revue"], l["impact_2ans"], l["prestige"]

# Classement thematique produit par l'agent (fiches de lecture)
classement = {}
f_cl = DATA / "classement.json"
if f_cl.exists():
    classement = json.loads(f_cl.read_text(encoding="utf-8"))

# --- 3. Excel ------------------------------------------------------------------------------
wb = Workbook()
ENTETE = PatternFill("solid", fgColor="1F4E79")


def feuille(titre, colonnes, rangees, largeurs):
    ws = wb.create_sheet(titre)
    ws.append(colonnes)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = ENTETE
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for r in rangees:
        ws.append(r)
    for i, l in enumerate(largeurs, 1):
        ws.column_dimensions[get_column_letter(i)].width = l
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


wb.remove(wb.active)
art = []
for cid, w in corpus.items():
    l = next(x for x in lignes if x["id"] == cid)
    c = classement.get(w["fichier"], {})
    art.append([w["fichier"], l["auteurs"], l["annee"], l["titre"], l["revue"], l["prestige"],
                l["citations"], l["fwci"], len(w["refs"]),
                c.get("thematique", ""), c.get("sous_thematique", ""), c.get("population", ""),
                c.get("type_etude", ""), c.get("variables_independantes", ""),
                c.get("variables_dependantes", ""), c.get("mediateurs_moderateurs", ""),
                c.get("mesures", ""), c.get("pertinence_projet", ""), c.get("apport_projet", ""),
                l["doi"], l["zotero"]])
feuille("Corpus (articles lus)",
        ["Fichier", "Auteurs", "Annee", "Titre", "Revue", "Prestige revue", "Citations", "FWCI",
         "Nb refs", "Thematique", "Sous-thematique", "Population", "Type d'etude", "VI / predicteurs",
         "VD / resultats", "Mediateurs / moderateurs", "Echelles", "Pertinence (1-5)", "Apport pour le projet",
         "DOI", "Dans Zotero"],
        sorted(art, key=lambda r: (str(r[9]), str(r[11]), str(r[12]))),
        [24, 26, 7, 50, 28, 16, 10, 7, 8, 20, 22, 26, 20, 30, 30, 30, 30, 10, 45, 28, 10])

refs_ext = [l for l in lignes if not l["dans_corpus"] and not l["methodo"]]
refs_methodo = [l for l in lignes if not l["dans_corpus"] and l["methodo"]]
feuille("References cles",
        ["Score poids", "Cite par N articles du corpus", "Cite par", "Auteurs", "Annee", "Titre", "Revue",
         "Prestige revue", "h-index revue", "Citations", "FWCI", "Theme", "DOI", "Dans Zotero"],
        [[l["score"], l["freq"], l["cite_par"], l["auteurs"], l["annee"], l["titre"], l["revue"],
          l["prestige"], l["h_revue"], l["citations"], l["fwci"], l["theme_openalex"], l["doi"], l["zotero"]]
         for l in refs_ext],
        [9, 10, 40, 28, 7, 60, 28, 16, 9, 10, 7, 30, 28, 10])

feuille("Refs methodo-stats",
        ["Cite par N articles", "Auteurs", "Annee", "Titre", "Revue", "Citations", "DOI"],
        [[l["freq"], l["auteurs"], l["annee"], l["titre"], l["revue"], l["citations"], l["doi"]]
         for l in sorted(refs_methodo, key=lambda x: (-x["freq"], -x["citations"]))],
        [10, 28, 7, 60, 28, 10, 28])

feuille("A lire en priorite",
        ["Score poids", "Cite par N articles", "Auteurs", "Annee", "Titre", "Revue", "Citations", "DOI", "Lien"],
        [[l["score"], l["freq"], l["auteurs"], l["annee"], l["titre"], l["revue"], l["citations"], l["doi"],
          f"https://doi.org/{l['doi']}" if l["doi"] else ""]
         for l in refs_ext if l["freq"] >= 2 and l["zotero"] == "non"],
        [9, 10, 28, 7, 60, 28, 10, 28, 35])

feuille("Auteurs",
        ["Auteur", "Cite par N articles du corpus", "Nb d'oeuvres citees", "Citations cumulees", "Institution"],
        sorted([[k, len(v["citant"]), len(v["oeuvres"]), v["citations"], v["inst"]] for k, v in auteurs.items()],
               key=lambda r: (-r[1], -r[2], -r[3])),
        [32, 12, 12, 14, 45])

feuille("Revues",
        ["Revue", "Nb de references", "Cite par N articles", "h-index", "Citations moy. 2 ans", "Prestige"],
        sorted([[k, v["n"], len(v["citant"]), v["h"], v["impact"], v["prestige"]] for k, v in revues.items()],
               key=lambda r: (-r[1], -(r[3] or 0))),
        [45, 12, 12, 10, 12, 18])

ws = wb.create_sheet("Lisez-moi")
for ligne in [
    "Comment lire ce tableau",
    "Score poids (0-100) = 60 % part des articles du corpus qui citent la reference",
    "                    + 25 % citations mondiales (echelle log) + 15 % qualite de la revue.",
    "Prestige revue : 'Revue de reference' = liste du domaine (modifiable dans config.json) ;",
    "  sinon h-index OpenAlex >= 200 tres prestigieuse, >= 100 prestigieuse, >= 50 reconnue.",
    "  Megarevue = gros volume en acces ouvert (Frontiers, PLoS ONE...) : h-index eleve mais selection moindre.",
    "Les references purement statistiques/methodologiques sont isolees dans l'onglet 'Refs methodo-stats'.",
    "FWCI : impact normalise (1 = moyenne mondiale de la discipline et de l'annee).",
    "Dans Zotero : la reference (par son DOI) est deja dans votre bibliotheque Zotero.",
    "Onglet 'A lire en priorite' : citee par au moins 2 articles du corpus et absente de Zotero.",
    "Sources : OpenAlex (base ouverte, ~250 M de publications) et Crossref.",
]:
    ws.append([ligne])
ws.column_dimensions["A"].width = 110
wb.move_sheet("Lisez-moi", offset=-5)

xlsx = SORTIES / "Revue_litterature.xlsx"
wb.save(xlsx)

# --- 4. Donnees du graphe ------------------------------------------------------------------
noeuds, aretes = [], []
garder = {l["id"] for l in lignes if l["dans_corpus"] or l["freq"] >= 2}
for l in lignes:
    if l["id"] in garder:
        noeuds.append({"id": l["id"], "label": f"{l['auteurs'].split(',')[0]} ({l['annee']})",
                       "titre": l["titre"], "revue": l["revue"], "citations": l["citations"],
                       "freq": l["freq"], "corpus": l["dans_corpus"], "doi": l["doi"],
                       "theme": classement.get(corpus[l["id"]]["fichier"], {}).get("thematique", "")
                       if l["dans_corpus"] else ""})
for cid in corpus:
    for r in corpus[cid]["refs"]:
        if r in garder:
            aretes.append({"from": cid, "to": r})
(DATA / "graphe.json").write_text(json.dumps({"noeuds": noeuds, "aretes": aretes}, ensure_ascii=False),
                                  encoding="utf-8")

(DATA / "corpus.json").write_text(json.dumps(corpus, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n{len(corpus)} articles, {len(refs_ext)} references distinctes, "
      f"{sum(1 for l in refs_ext if l['freq'] >= 2)} citees au moins 2 fois.")
print(f"-> {xlsx}")
