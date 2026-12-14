"""Contrôle anti-invention des textes clairs de la synthèse des preuves (data/synthese_preuves.json).

Pour chaque résultat qui a un « titre_clair », une « interpretation », des « precisions » ou un « extrait » :
  1. l'extrait doit se trouver MOT POUR MOT dans le texte intégral de l'article (data/textes, data/textes_refs) ;
     un extrait coupé s'écrit avec « … » : chaque morceau doit s'y trouver, dans l'ordre ;
  2. chaque nombre du titre clair, de l'interprétation et des précisions doit figurer dans le texte intégral
     (mêmes tolérances que verifier_fiches.py : .42 / 0.42 / 0,42, signe moins perdu, milliers…) ;
  3. avec --pages : la page de l'extrait est cherchée dans le PDF (champ « extrait_page »), pour l'ouvrir au bon endroit.
Usage : py scripts/verifier_preuves.py [--pages] [Fiche1 Fiche2 …]
        py scripts/verifier_preuves.py --fichier brouillon.json   (contrôle un brouillon : liste d'objets avec « source »)
Sortie : sorties/verifications/fiabilite_preuves.md ; code de sortie 1 s'il reste un problème.
"""
import json
import pathlib
import re
import sys
import unicodedata

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import verifier_fiches as vf
from commun import DATA, RACINE, SORTIES

CHAMPS_NOMBRES = ("titre_clair", "interpretation", "precisions")


def norm(s):
    """Texte comparable : accents gardés, casse, tirets, guillemets, coupures de ligne et espaces unifiés."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = s.replace("­", "")
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)  # mot coupé en fin de ligne
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("«", '"'), ("»", '"'), ("–", "-"), ("—", "-"),
                 ("−", "-"), ("ﬁ", "fi"), ("ﬂ", "fl"), ("…", "...")):
        s = s.replace(a, b)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def morceaux(extrait):
    return [m.strip(" .") for m in re.split(r"\s*(?:\.\.\.|…|\[\.\.\.\])\s*", str(extrait)) if len(m.strip(" .")) >= 8]


def extrait_present(extrait, texte_n):
    pos = 0
    for m in morceaux(extrait):
        i = texte_n.find(norm(m), pos)
        if i < 0:
            j = texte_n.replace("-", "").find(norm(m).replace("-", ""))  # tiret de coupure resté dans le PDF
            if j < 0:
                return False, m
            continue
        pos = i + len(m)
    return True, ""


def nombres_absents(txt, texte_plat):
    txt = re.sub(r"\(\s*\d+\s*[,;]\s*\d+\s*\)", "", str(txt or ""))
    txt = re.sub(r"(?:plus de|près de|environ|autour de|quelque|~)\s*\d[\d  ]*", "", txt)
    absents = []
    for n in sorted(set(re.findall(r"(?<![\w.,])[−-]?\d+(?:[  ]\d{3})*(?:[.,]\d+)?|(?<![\w\d])[−-]?\.\d+", txt))):
        b = n.strip()
        if vf.IGNORER.match(b) or (b.isdigit() and int(b) <= 12):
            continue
        if not any(f in texte_plat for f in vf.formes(b)):
            absents.append(b)
    return absents


def pdf_de(doi, source):
    idx = json.loads((DATA / "pdf_index.json").read_text(encoding="utf-8"))
    e = idx.get((doi or "").lower())
    if not e:  # article sans DOI : « Auteur + année » du nom de la fiche
        cle = re.sub(r"[^a-z0-9]", "", source.split("_")[0].lower())
        e = next((v for k, v in idx.items() if re.sub(r"[^a-z0-9]", "", f"{v.get('auteur','')}{v.get('annee','')}".lower()) == cle), None)
    return (RACINE / e["chemin"]) if e and e.get("chemin") else None


def page_de(pdf, extrait):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    m = morceaux(extrait)
    if not m or not pdf or not pdf.exists():
        return ""
    cible = norm(m[0])[:80]
    with pymupdf.open(pdf) as d:
        for i, p in enumerate(d):
            pn = norm(p.get_text())
            if cible in pn or cible.replace("-", "") in pn.replace("-", ""):
                return i + 1
    return ""


def main():
    argv = sys.argv[1:]
    brouillon = None
    if "--fichier" in argv:
        i = argv.index("--fichier"); brouillon = pathlib.Path(argv[i + 1]); del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    pages = "--pages" in argv
    f_json = brouillon or (DATA / "synthese_preuves.json")
    preuves = json.loads(f_json.read_text(encoding="utf-8"))
    cache, lignes, pb, vus = {}, [], 0, 0
    for p in preuves:
        if args and p["source"] not in args:
            continue
        if not any(p.get(k) for k in CHAMPS_NOMBRES + ("extrait",)):
            continue
        vus += 1
        fiche = vf.FICHES / (p["source"] + ".md")
        if p["source"] not in cache:
            src, doi = vf.source_de(fiche) if fiche.exists() else (None, None)
            brut = src.read_text(encoding="utf-8", errors="ignore") if src else ""
            cache[p["source"]] = (src, doi, norm(brut), re.sub(r"\s+", " ", brut).replace(". ", "."))
        src, doi, texte_n, texte_plat = cache[p["source"]]
        soucis = []
        if not src:
            soucis.append("texte intégral introuvable")
        else:
            if p.get("extrait"):
                ok, m = extrait_present(p["extrait"], texte_n)
                if not ok:
                    soucis.append(f"extrait introuvable mot pour mot : « {m[:70]}… »")
                elif pages and not p.get("extrait_page"):
                    pg = page_de(pdf_de(doi, p["source"]), p["extrait"])
                    if pg:
                        p["extrait_page"] = pg
            for k in CHAMPS_NOMBRES:
                ab = nombres_absents(p.get(k), texte_plat)
                if ab:
                    soucis.append(f"{k} : nombre(s) absent(s) du texte : {', '.join(ab)}")
        if soucis:
            pb += 1
            lignes.append(f"| {p['source']} | {p.get('titre_clair') or p['predicteur'][:60]} | {' ; '.join(soucis)} |")
    if pages and not brouillon:
        tmp = f_json.with_suffix(".tmp")
        tmp.write_text(json.dumps(preuves, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f_json)
    rapport = ["# Contrôle des textes clairs de la synthèse des preuves", "",
               "Chaque extrait est cherché mot pour mot dans le texte intégral, et chaque nombre des titres, "
               "interprétations et précisions doit y figurer.", "",
               f"**{pb} résultat(s) à revoir sur {vus} contrôlé(s).**", ""]
    if lignes:
        rapport += ["| Fiche | Résultat | Problème |", "|---|---|---|"] + lignes
    if not args and not brouillon:
        d = SORTIES / "verifications"
        d.mkdir(parents=True, exist_ok=True)
        (d / "fiabilite_preuves.md").write_text("\n".join(rapport), encoding="utf-8")
    print("\n".join(rapport))
    sys.exit(1 if pb else 0)


if __name__ == "__main__":
    main()
