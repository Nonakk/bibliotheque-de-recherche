"""Vérification MÉCANIQUE des citations d'un document Word (.docx) ou texte (.md/.txt).
1. Repère les citations dans le texte (Auteur, année ; Auteur et al., année ; Auteur & Auteur, année).
2. Repère la bibliographie (section « Bibliographie » / « Références »).
3. Contrôle : chaque citation a-t-elle sa référence ? chaque référence est-elle citée ?
   chaque DOI existe-t-il (Crossref) et correspond-il aux auteurs, à l'année et au titre ?
   la source est-elle disponible pour vérifier le fond (fiche, texte intégral, Zotero) ?
Produit : sorties/verifications/verif_<nom>.md (le contrôle de FOND est fait ensuite par l'agent).
Usage : py scripts/verifier_citations.py "chemin/vers/document.docx"
"""
import json
import pathlib
import re
import sys
import unicodedata

import requests

from commun import DATA, SORTIES, _requete_zotero

src = pathlib.Path(sys.argv[1])
if src.suffix.lower() == ".docx":
    import docx
    texte = "\n".join(p.text for p in docx.Document(src).paragraphs)
else:
    texte = src.read_text(encoding="utf-8")


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


# --- 1. Bibliographie ------------------------------------------------------------------
m = re.search(r"\n\s*(Bibliographie|Références|References|Références bibliographiques)\s*\n", texte, re.I)
corps, biblio = (texte[:m.start()], texte[m.end():]) if m else (texte, "")
refs = []
annexe = re.search(r"\n\s*(Annexe|Annex)", biblio, re.I)
if annexe:  # les annexes placees apres la bibliographie contiennent aussi des citations
    corps, biblio = corps + "\n" + biblio[annexe.start():], biblio[:annexe.start()]
corps = re.sub(r"\bOMS\b", "Organisation", corps)  # sigle -> auteur institutionnel
for ligne in [l.strip() for l in biblio.split("\n") if l.strip()]:
    if re.match(r"(Annexe|Annex)", ligne, re.I):
        break
    an = re.search(r"\((\d{4})[a-z]?\)", ligne)
    prem = re.match(r"([^,(]+?),", ligne)
    doi = re.search(r"10\.\d{4,9}/[^\s]+", ligne)
    refs.append({"texte": ligne, "annee": an.group(1) if an else None,
                 "auteur": prem.group(1).strip() if prem else ligne[:30],
                 "doi": doi.group(0).rstrip(".") if doi else None})

# --- 2. Citations dans le texte ---------------------------------------------------------
NOM = r"[A-ZÀ-Ý][\w'’\-]+(?:\s(?:de|van|von|da|du|Le|La)\s[A-ZÀ-Ý][\w'’\-]+)?"
pat = re.compile(rf"({NOM}(?:\s(?:et al\.|&|et)\s?(?:{NOM})?)?)\s*,?\s*\(?((?:19|20)\d{{2}}[a-z]?(?:\s*,\s*(?:19|20)\d{{2}}[a-z]?)*)")
citations = {}
for mm in pat.finditer(corps):
    auteur = mm.group(1).split()[0].strip(",")
    if auteur.lower() in {"en", "le", "la", "les", "dans", "depuis", "avant", "après", "the", "in", "figure", "axe",
                          "étude", "hypothèse", "décembre", "novembre", "janvier", "convention", "de"}:
        continue
    for annee in re.findall(r"(?:19|20)\d{2}", mm.group(2)):   # « Jetten et al., 2012, 2014, 2017 »
        citations.setdefault((auteur, annee), mm.group(0))
# « De Jong Gierveld et Kamphuis (1985) »
for mm in re.finditer(r"De Jong Gierveld[^()]{0,30}\((\d{4})", corps):
    citations.setdefault(("Gierveld", mm.group(1)), mm.group(0))
citations = {k: v for k, v in citations.items() if not (k[0] == "Gierveld" and k[1] == "1985" and "Gierveld et" in v)} | \
    {k: v for k, v in citations.items() if k[0] == "Gierveld"}

# --- 3. Sources disponibles pour vérifier le fond ----------------------------------------
fiches = {f.stem: f.read_text(encoding="utf-8") for f in (SORTIES / "fiches").glob("*.md")}
zotero = _requete_zotero("""SELECT i.itemID,
    (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
       WHERE d.itemID=i.itemID AND f.fieldName='title'),
    (SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
       WHERE d.itemID=i.itemID AND f.fieldName='date'),
    (SELECT group_concat(c.lastName, ';') FROM itemCreators ic JOIN creators c USING(creatorID) WHERE ic.itemID=i.itemID)
    FROM items i WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)""")


def sources_pour(auteur, annee):
    a = sans_accent(auteur)
    fs = [n for n, t in fiches.items() if a in sans_accent(t.split("\n")[0]) and annee in t.split("\n")[0]]
    zs = [r[1] for r in zotero if r[3] and a in sans_accent(r[3]) and r[2] and annee in r[2]]
    return fs, zs


def crossref(doi):
    try:
        r = requests.get(f"https://api.crossref.org/works/{doi}", timeout=25)
        if r.status_code != 200:
            return None
        it = r.json()["message"]
        return {"titre": (it.get("title") or [""])[0], "annee": str((it.get("issued", {}).get("date-parts") or [[None]])[0][0]),
                "auteurs": [x.get("family", "") for x in it.get("author", [])]}
    except Exception:
        return None


# --- 4. Rapport -------------------------------------------------------------------------
lignes = [f"# Vérification mécanique des citations — {src.name}", "",
          f"{len(citations)} citations distinctes repérées dans le texte ; {len(refs)} références en bibliographie.", ""]
lignes += ["## 1. Citations du texte", "", "| Citation | Dans la bibliographie | Fiche (texte lu) | Zotero | Statut provisoire |",
           "|---|---|---|---|---|"]
for (auteur, annee), brut in sorted(citations.items()):
    dans_biblio = [r for r in refs if sans_accent(auteur) in sans_accent(r["auteur"]) and r["annee"] == annee]
    fs, zs = sources_pour(auteur, annee)
    statut = ("À VÉRIFIER SUR LE FOND (fiche disponible)" if fs else
              "Source dans Zotero, sans fiche : lire avant de valider" if zs else
              "SOURCE NON DISPONIBLE : impossible de vérifier le fond")
    if not dans_biblio:
        statut = "ABSENTE DE LA BIBLIOGRAPHIE — " + statut
    lignes.append(f"| {brut} | {'oui' if dans_biblio else '**NON**'} | {', '.join(fs) or '—'} | "
                  f"{'oui' if zs else 'non'} | {statut} |")

lignes += ["", "## 2. Références de la bibliographie", "",
           "| Référence | Citée dans le texte | DOI | Contrôle Crossref |", "|---|---|---|---|"]
for r in refs:
    cite = any(sans_accent(a) in sans_accent(r["auteur"]) and y == r["annee"] for a, y in citations)
    ctrl = "pas de DOI"
    if r["doi"]:
        c = crossref(r["doi"])
        if not c:
            ctrl = "**DOI INTROUVABLE**"
        else:
            pbs = []
            if r["annee"] and c["annee"] != r["annee"]:
                pbs.append(f"année Crossref {c['annee']} (souvent l'année de mise en ligne : APA = année du numéro, à vérifier)")
            if c["auteurs"] and sans_accent(c["auteurs"][0]) not in sans_accent(r["auteur"]):
                pbs.append(f"1er auteur Crossref : {c['auteurs'][0]}")
            mots = set(re.findall(r"\w{5,}", sans_accent(c["titre"])))
            if mots and len(mots & set(re.findall(r"\w{5,}", sans_accent(r["texte"])))) < len(mots) * 0.6:
                pbs.append(f"titre Crossref : « {c['titre'][:80]} »")
            ctrl = "**" + " ; ".join(pbs) + "**" if pbs else "conforme"
    lignes.append(f"| {r['texte'][:110]}… | {'oui' if cite else '**NON CITÉE**'} | {r['doi'] or '—'} | {ctrl} |")

dest = SORTIES / "verifications"
dest.mkdir(parents=True, exist_ok=True)
sortie = dest / f"verif_{src.stem}.md"
sortie.write_text("\n".join(lignes), encoding="utf-8")
print(f"-> {sortie}")
