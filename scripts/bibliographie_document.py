"""Bibliographie d'un document en un clic (chapitre, diaporama, note…).

1. Repère les citations du texte (« Auteur, année », « Auteur et al. (année) », « Auteur & Auteur, année »).
2. Retrouve chaque référence : d'abord dans les fiches (ligne « Référence APA » déjà vérifiée), sinon dans Zotero
   ou dans les bibliographies de la bibliothèque, par le DOI ; la référence APA est alors demandée à Crossref
   (doi.org, style APA).
3. Écrit, dans sorties/bibliographies/ :
   - <nom>_references.md : la liste APA triée, prête à coller, + les citations non retrouvées ou ambiguës ;
   - <nom>.ris et <nom>.bib : les mêmes références, à importer dans Zotero ou dans un logiciel de rédaction.
Rien n'est inventé : une citation non retrouvée est signalée, jamais complétée au hasard.
Usage : py scripts/bibliographie_document.py "chemin/vers/document.docx|.md|.txt"
"""
import json
import pathlib
import re
import sys
import unicodedata

from commun import DATA, SESSION, SORTIES, _requete_zotero
from commun import lire_json  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
if len(sys.argv) < 2:
    sys.exit(__doc__)
src = pathlib.Path(sys.argv[1])
if src.suffix.lower() == ".docx":
    import docx
    texte = "\n".join(p.text for p in docx.Document(src).paragraphs)
else:
    texte = src.read_text(encoding="utf-8")


def sa(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


# Le texte avant une éventuelle bibliographie existante
m = re.search(r"\n\s*(Bibliographie|Références|References|Références bibliographiques)\s*\n", texte, re.I)
corps = texte[:m.start()] if m else texte
NOM = r"[A-ZÀ-ÝŁ][\w'’\-]+(?:\s(?:de|van|von|da|du|Le|La)\s[A-ZÀ-Ý][\w'’\-]+)?"
pat = re.compile(rf"({NOM})((?:\s(?:et al\.|&|et|and)\s?(?:{NOM})?)?)\s*,?\s*\(?((?:19|20)\d{{2}}[a-z]?(?:\s*,\s*(?:19|20)\d{{2}}[a-z]?)*)")
MOTS = {"en", "le", "la", "les", "dans", "depuis", "avant", "après", "the", "in", "figure", "axe", "étude", "hypothèse",
        "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre", "convention", "de", "table", "tableau", "since", "until", "jusqu"}
citations = {}
for mm in pat.finditer(corps):
    auteur = mm.group(1)
    if sa(auteur) in MOTS:
        continue
    second = re.sub(r"^\s(?:&|et|and)\s?", "", mm.group(2) or "").strip()
    etal = "et al" in (mm.group(2) or "")
    for annee in re.findall(r"(?:19|20)\d{2}[a-z]?", mm.group(3)):
        citations.setdefault((auteur, annee), {"texte": mm.group(0).strip(), "second": second, "etal": etal})

# --- Sources ----------------------------------------------------------------------------
fiches = {}
for f in (SORTIES / "fiches").glob("*.md"):
    t = f.read_text(encoding="utf-8")
    apa = next((l.split(":", 1)[1].strip() for l in t.splitlines() if l.startswith("**Référence APA**")), "")
    doi = re.search(r"https://doi\.org/(10\.\S+)", apa)
    fiches[f.stem] = {"apa": apa, "titre": t.split("\n")[0], "doi": doi.group(1).rstrip(".").lower() if doi else ""}
zot = _requete_zotero("""SELECT i.itemID,
    (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='date'),
    (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='DOI'),
    (SELECT group_concat(c.lastName, ';') FROM itemCreators ic JOIN creators c USING(creatorID) WHERE ic.itemID=i.itemID ORDER BY ic.orderIndex),
    (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID) WHERE d.itemID=i.itemID AND f.fieldName='title')
    FROM items i WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)""")
try:
    refs = lire_json("references_vues.json")["refs"]
except Exception:
    refs = {}


def candidats(auteur, annee, second):
    a, an = sa(auteur), annee[:4]
    def premier(titre):  # premier auteur de la fiche (« # Dupont, Martin… (2024) — … »)
        return sa(re.match(r"#\s*([^,&(]+)", titre).group(1)).strip() if re.match(r"#\s*([^,&(]+)", titre) else ""
    fs = [n for n, f in fiches.items() if premier(f["titre"]).split()[-1:] == a.split()[-1:] and f"({an}" in f["titre"]]
    if len(fs) > 1 and annee[4:]:  # « 2016a / 2016b » : ordre alphabétique des titres, comme en APA
        tri = sorted(fs, key=lambda n: sa(fiches[n]["titre"].split("—", 1)[-1]))
        k = ord(annee[4]) - ord("a")
        fs = [tri[k]] if k < len(tri) else fs
    if len(fs) > 1 and second:
        fs = [n for n in fs if sa(second) in sa(fiches[n]["titre"])] or fs
    if fs:
        return [("fiche", n, fiches[n]["doi"]) for n in fs]
    sortie = {}
    for _, date, doi, noms, titre in zot:
        if doi and noms and date and an in date and sa(noms.split(";")[0]) == a:
            if not second or sa(second) in sa(noms):
                sortie[doi.lower()] = ("zotero", titre, doi.lower())
    for r in refs.values():
        if r.get("doi") and str(r.get("annee")) == an and r.get("aut") and sa(r["aut"][0]).split()[-1:] == a.split()[-1:]:
            sortie.setdefault(r["doi"], ("bibliographies", r.get("titre"), r["doi"]))
    return list(sortie.values())


def doi_org(doi, accept):
    try:
        r = SESSION.get(f"https://doi.org/{doi}", headers={"Accept": accept}, timeout=30)
        if r.status_code == 200:
            r.encoding = "utf-8"
            return r.text.strip()
    except Exception:
        pass
    return ""


trouvees, manquantes, ambigues = [], [], []
for (auteur, annee), c in sorted(citations.items()):
    cs = candidats(auteur, annee, c["second"])
    if not cs:
        manquantes.append(c["texte"])
        continue
    if len(cs) > 1:
        ambigues.append(f"{c['texte']} → " + " | ".join(f"{x[1]}" for x in cs[:4]))
        continue
    origine, nom, doi = cs[0]
    apa = fiches[nom]["apa"] if origine == "fiche" else doi_org(doi, "text/x-bibliography; style=apa; locale=fr-FR")
    if not apa:
        manquantes.append(f"{c['texte']} (DOI {doi} : Crossref n'a pas répondu)")
        continue
    trouvees.append({"apa": apa, "doi": doi, "origine": origine, "cite": c["texte"]})

# Une même référence citée de plusieurs façons : une seule fois
vu, uniques = set(), []
for t in trouvees:
    cle = t["doi"] or t["apa"]
    if cle not in vu:
        vu.add(cle)
        uniques.append(t)
uniques.sort(key=lambda t: sa(re.sub(r"[*_]", "", t["apa"])))

out = SORTIES / "bibliographies"
out.mkdir(parents=True, exist_ok=True)
base = out / src.stem
md = [f"# Références de « {src.name} »", "",
      f"{len(citations)} citations repérées → **{len(uniques)} références retrouvées**, "
      f"{len(ambigues)} ambiguës, {len(manquantes)} non retrouvées.", "",
      "Sources : ligne APA des fiches (vérifiée) ; sinon Crossref à partir du DOI trouvé dans Zotero ou dans les "
      "bibliographies de la bibliothèque (à relire : Crossref met parfois les titres en majuscules).", "",
      "## Références (APA 7)", ""]
md += [t["apa"] + ("" if t["origine"] == "fiche" else "  ") for t in uniques]
if ambigues:
    md += ["", "## Citations ambiguës (plusieurs références possibles : choisir à la main)", ""] + [f"- {a}" for a in ambigues]
if manquantes:
    md += ["", "## Citations non retrouvées (pas de fiche, ni dans Zotero, ni dans les bibliographies)", ""] + [f"- {a}" for a in manquantes]
(base.parent / f"{src.stem}_references.md").write_text("\n\n".join(md).replace("\n\n\n\n", "\n\n"), encoding="utf-8")

ris, bib = [], []
for t in uniques:
    if t["doi"]:
        ris.append(doi_org(t["doi"], "application/x-research-info-systems"))
        bib.append(doi_org(t["doi"], "application/x-bibtex"))
(base.with_suffix(".ris")).write_text("\n\n".join(x for x in ris if x) + "\n", encoding="utf-8")
(base.with_suffix(".bib")).write_text("\n\n".join(x for x in bib if x) + "\n", encoding="utf-8")
print(f"{len(uniques)} références, {len(ambigues)} ambiguës, {len(manquantes)} non retrouvées -> {out}")
