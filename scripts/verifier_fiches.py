"""Contrôle de fiabilité des fiches : chaque nombre écrit dans les sections Résumé → Résultats
doit figurer dans le texte intégral de l'article.
Tolère les écritures équivalentes : « .42 » / « 0.42 », « 0,42 », signe moins perdu dans le PDF
(« −.52 » retrouvé comme « .52 » ou « 2.52 »), espaces dans les milliers (« 2 260 » / « 2,260 »).
Les nombres absents sont listés : soit une erreur, soit un calcul de l'agent (à justifier dans la fiche).
Usage : py scripts/verifier_fiches.py            (toutes les fiches)
        py scripts/verifier_fiches.py <fiche.md>  (une fiche)
Sortie : sorties/verifications/fiabilite_fiches.md
"""
import json
import sys as _s
try:
    _s.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
import pathlib
import re
import sys

from commun import DATA, RACINE, SORTIES, nettoyer_doi
from commun import lire_json  # noqa: E402

FICHES = SORTIES / "fiches"
TEXTES = [DATA / "textes", DATA / "textes_refs"]
IGNORER = re.compile(r"^(19|20)\d\d$")  # années

# DOI -> fichier texte
textes = {}
for dossier in TEXTES:
    for t in dossier.glob("*.txt"):
        tete = t.read_text(encoding="utf-8", errors="ignore")[:8000].lower()
        for m in re.finditer(r"10\.\d{4,9}/[^\s\"<>,;]+", tete):
            textes.setdefault(nettoyer_doi(m.group(0)), t)
        textes.setdefault("fichier:" + t.stem.lower(), t)
corpus = lire_json("corpus.json")
for w in corpus.values():  # articles du corpus : texte nommé d'après le fichier PDF
    t = DATA / "textes" / (w["fichier"] + ".txt")
    if t.exists():
        textes[nettoyer_doi(w.get("doi") or "")] = t


def formes(n):
    """Écritures possibles d'un nombre dans un PDF."""
    v = n.replace("−", "-").replace("–", "-").lstrip("-+")
    if re.fullmatch(r"\d+,\d+", v):  # décimale à la française « 0,30 » -> « 0.30 »
        v = v.replace(",", ".")
    v_sans_espace = v.replace(" ", "").replace(" ", "")
    f = {v, v_sans_espace, v.replace(".", ","), v_sans_espace.replace(" ", ",")}
    if re.fullmatch(r"\d{1,3}( \d{3})+(\.\d+)?", v):  # « 1 261.399 » -> « 1261.399 » / « 1,261.399 »
        f |= {v.replace(" ", ""), v.replace(" ", ",")}
    if v.startswith("0."):
        f.add(v[1:])
    if v.startswith("."):
        f.add("0" + v)
    if re.fullmatch(r"\d{1,3}( \d{3})+", v):
        f.add(v.replace(" ", ","))
        f.add(v.replace(" ", ""))
    if v.startswith("."):
        f.add("2" + v)  # « −.52 » extrait comme « 2.52 » (signe moins mal encodé)
    return f


# fiche -> texte, d'après le suivi (prépublications dont le DOI diffère, DOI absent de la 1re page…)
par_fiche = {}
suivi = lire_json("suivi_fiches.json")
for d, v in suivi.items():
    if v.get("fiche") and v.get("fichier_pdf"):
        stem = pathlib.Path(v["fichier_pdf"]).stem
        for dossier in TEXTES:
            if (dossier / (stem + ".txt")).exists():
                par_fiche[pathlib.Path(v["fiche"]).stem] = dossier / (stem + ".txt")
for dossier in TEXTES:  # sinon : fichier texte dont le nom contient le DOI de la fiche
    for t in dossier.glob("*.txt"):
        textes.setdefault("nom:" + t.stem.lower(), t)


def source_de(fiche):
    """Fichier texte intégral d'une fiche (et son DOI)."""
    t = fiche.read_text(encoding="utf-8")
    m = re.search(r"https://doi\.org/(10\.\S+?)(?:[\s)*]|$)", t)
    doi = nettoyer_doi(m.group(1)) if m else None
    src = par_fiche.get(fiche.stem) or textes.get(doi)
    if not src and doi:
        cle = doi.replace("/", "_").replace(":", "_").lower()
        src = next((v for k, v in textes.items() if k.startswith("nom:") and cle in k), None)
    return src, doi


def verifier(fiche):
    t = fiche.read_text(encoding="utf-8")
    src, doi = source_de(fiche)
    if not src:
        return None, [], 0
    texte = src.read_text(encoding="utf-8", errors="ignore")
    texte_plat = re.sub(r"\s+", " ", texte)
    deb = t.find("## Résumé")
    fin = t.find("## Apport pour")  # « Apport pour le projet » (modèle de fiche)
    corps = t[deb:fin if fin > 0 else None]
    corps = re.sub(r"\(\s*\d+\s*[,;]\s*\d+\s*\)", "", corps)  # degrés de liberté F(5, 294), χ²(3, …)
    corps = re.sub(r"(?:plus de|près de|environ|autour de|quelque|~)\s*\d[\d  ]*", "", corps)  # arrondis annoncés
    texte_plat = texte_plat.replace(". ", ".")  # « 166. 46 » coupé dans le PDF
    nombres = set(re.findall(r"(?<![\w.,])[−-]?\d+(?:[  ]\d{3})*(?:[.,]\d+)?|(?<![\w\d])[−-]?\.\d+", corps))
    absents = []
    for n in sorted(nombres):
        brut = n.strip()
        if IGNORER.match(brut) or (brut.isdigit() and int(brut) <= 12):
            continue  # années, petits entiers (numéros d'étude, d'axe…)
        if not any(f in texte_plat for f in formes(brut)):
            # arrondi d'une valeur plus précise du texte ? (ex. 1.18 pour 1.175)
            v = brut.replace("−", "").replace("-", "").replace(",", ".")
            precis = []
            if re.fullmatch(r"\d*\.\d+", v):
                nd = len(v.split(".")[1])
                for x in set(re.findall(r"\d*\.\d{%d,}" % (nd + 1), texte_plat)):
                    try:
                        if round(float(x), nd) == float(v):
                            precis.append(x)
                    except ValueError:
                        pass
            absents.append(f"{brut} (arrondi de {precis[0]})" if precis else brut)
    return src.name, absents, len(nombres)



def main():
    cibles = [pathlib.Path(a) for a in sys.argv[1:]] or sorted(FICHES.glob("*.md"))
    lignes = ["# Contrôle de fiabilité des fiches", "",
              "Chaque nombre des sections Résumé → Résultats est cherché dans le texte intégral de l'article.", "",
              "| Fiche | Texte source | Nombres contrôlés | Absents du texte |", "|---|---|---|---|"]
    alerte = 0
    for f in cibles:
        src, absents, n = verifier(f)
        if src is None:
            lignes.append(f"| {f.stem} | **texte introuvable** | — | — |")
            continue
        if absents:
            alerte += 1
        lignes.append(f"| {f.stem} | {src} | {n} | {', '.join(absents) if absents else 'aucun ✅'} |")
    lignes += ["", f"**{alerte} fiche(s) à revoir sur {len(cibles)}.** Un nombre absent n'est pas forcément faux "
               "(calcul, conversion, arrondi fait par l'agent), mais il doit alors être expliqué dans la fiche."]
    if not sys.argv[1:]:  # le rapport global n'est réécrit que lors du contrôle de TOUTES les fiches
        dest = SORTIES / "verifications"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "fiabilite_fiches.md").write_text("\n".join(lignes), encoding="utf-8")
    print("\n".join(lignes[-12:]) if len(cibles) > 1 else "\n".join(lignes[6:]))


if __name__ == "__main__":
    main()
