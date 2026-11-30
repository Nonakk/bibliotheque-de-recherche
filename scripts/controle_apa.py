"""Contrôle APA complet de la ligne « Référence APA » de chaque fiche, comparée à Crossref (via le DOI).

Vérifie : nombre et noms des auteurs (accents compris), année, titre, revue, volume, numéro, pages ou
numéro d'article (« Article eXXXX »). Ne corrige RIEN : il écrit un rapport avec la valeur trouvée dans Crossref,
à reporter à la main si elle est juste (Crossref est parfois incomplet : un écart n'est pas toujours une erreur).
Résultat : sorties/verifications/controle_apa.md
Usage : py scripts/controle_apa.py [fiche.md ...]   (toutes les fiches par défaut)
"""
import html
import pathlib
import re
import sys
import unicodedata

from commun import SORTIES, get_json

sys.stdout.reconfigure(encoding="utf-8")
FICHES = SORTIES / "fiches"


def sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", sans_accent(s).lower()).strip()


def analyser(ligne):
    """Découpe une référence APA d'article. Renvoie un dict (les champs absents valent None)."""
    m = re.match(r"(?P<auteurs>.+?)\s\((?P<annee>\d{4})[a-z]?(?:, [^)]*)?\)\.\s(?P<reste>.+)", ligne)
    if not m:
        return None
    r = {"auteurs": m["auteurs"], "annee": m["annee"]}
    reste = m["reste"]
    j = re.search(r"\*(?P<revue>[^*]+?),\s*(?P<vol>\d+)\*(?:\((?P<num>[^)]+)\))?(?:,\s*(?P<pages>[^.]+?))?\.\s", reste + " ")
    r["titre"] = reste[:j.start()].strip().rstrip(".") if j else reste.split(". ")[0]
    r.update({k: (j[k] if j else None) for k in ("revue", "vol", "num", "pages")})
    # noms de famille : « Nom, I. I., » ; le dernier après « & »
    r["noms"] = [n.strip() for n in re.findall(r"(?:^|,\s|&\s)([^,&]+?),\s(?:[A-ZÀ-Ý][a-zà-ÿ]?\.[\s-]?)+", r["auteurs"])]
    r["etal"] = "..." in r["auteurs"] or "…" in r["auteurs"]
    return r


def pages_crossref(m):
    if m.get("article-number"):
        return "Article " + m["article-number"]
    p = (m.get("page") or "").replace("-", "–")
    if re.fullmatch(r"e\d+|\d{5,}", p):  # numéro d'article rangé dans « page » par l'éditeur
        return "Article " + p
    return p


def controler(fiche):
    t = fiche.read_text(encoding="utf-8")
    ligne = next((l for l in t.splitlines() if l.startswith("**Référence APA**")), "")
    ligne = ligne.split(":", 1)[1].strip() if ligne else ""
    md = re.search(r"https://doi\.org/(10\.[^\s)]+?)\.?$", ligne) or re.search(r"https://doi\.org/(10\.\S+)", ligne)
    if not md:
        return "—", ["pas de DOI : contrôle impossible"]
    doi = md.group(1).rstrip(".")
    js = get_json(f"https://api.crossref.org/works/{doi}")
    if not js:
        return doi, ["DOI introuvable dans Crossref"]
    m = js["message"]
    for cle in ("container-title", "title"):  # Crossref renvoie parfois « &amp; » au lieu de « & »
        m[cle] = [html.unescape(x) for x in m.get(cle) or []]
    a = analyser(ligne)
    if not a:
        return doi, ["référence non reconnue (format inhabituel) : à vérifier à la main"]
    pb = []
    cr_aut = [x for x in m.get("author", []) if x.get("family")]
    cr_noms = [x["family"] for x in cr_aut]
    if cr_noms and not a["etal"]:
        if len(a["noms"]) != len(cr_noms):
            pb.append(f"nombre d'auteurs : fiche {len(a['noms'])}, Crossref {len(cr_noms)} ({', '.join(cr_noms)})")
        for i, (f, c) in enumerate(zip(a["noms"], cr_noms)):
            if norm(f) != norm(c) and norm(f).split()[-1:] != norm(c).split()[-1:]:
                pb.append(f"auteur {i + 1} : fiche « {f} », Crossref « {c} »")
            elif f != c and norm(f) == norm(c) and sans_accent(c) != c:
                pb.append(f"auteur {i + 1} : accent manquant ? fiche « {f} », Crossref « {c} »")
    annee = None
    for cle in ("published-print", "published-online", "issued"):
        dp = (m.get(cle) or {}).get("date-parts") or [[None]]
        if dp[0][0]:
            annee = str(dp[0][0])
            break
    if annee and a["annee"] != annee and str((m.get("issued") or {}).get("date-parts", [[None]])[0][0]) != a["annee"]:
        pb.append(f"année : fiche {a['annee']}, Crossref {annee}")
    titre_cr = (m.get("title") or [""])[0]
    court = min(len(norm(titre_cr)), len(norm(a["titre"])), 40)
    if titre_cr and norm(titre_cr)[:court] != norm(a["titre"])[:court]:
        pb.append(f"titre : Crossref « {titre_cr} »")
    if m.get("type") == "journal-article" and not m.get("volume"):
        pb_avance = "parution en ligne avant numéro : APA sans volume ni pages, à mettre à jour quand le numéro paraît"
        if a["vol"]:
            pb.append(pb_avance)
    elif m.get("type") == "journal-article":
        m["volume"] = re.sub(r"^vol\.?\s*", "", m["volume"], flags=re.I)
        revue_cr = (m.get("container-title") or [""])[0]
        if revue_cr and a["revue"] and norm(revue_cr).replace("the ", "") != norm(a["revue"]).replace("the ", ""):
            pb.append(f"revue : fiche « {a['revue']} », Crossref « {revue_cr} »")
        if m.get("volume") and a["vol"] != m["volume"]:
            pb.append(f"volume : fiche {a['vol']}, Crossref {m['volume']}")
        if m.get("issue") and norm(a["num"] or "") != norm(m["issue"]):
            pb.append(f"numéro : fiche {a['num'] or '(absent)'}, Crossref ({m['issue']})")
        pc = pages_crossref(m)
        p_fiche = a["pages"] or ""
        if pc and "–" not in pc and not pc.startswith("Article") and p_fiche.startswith(pc):
            pc = ""  # Crossref n'a que la première page : rien à redire
        if pc and norm(p_fiche) != norm(pc):
            pb.append(f"pages : fiche « {a['pages'] or '(absentes)'} », Crossref « {pc} »")
    return doi, pb


def main():
    fiches = [pathlib.Path(x) for x in sys.argv[1:]] or sorted(FICHES.glob("*.md"))
    lignes, n_ok = [], 0
    for f in fiches:
        doi, pb = controler(f)
        if pb:
            lignes.append(f"| {f.stem} | {doi} | " + "<br>".join(p.replace("|", "/") for p in pb) + " |")
        else:
            n_ok += 1
        print(("✅ " if not pb else "❌ ") + f.stem + ("" if not pb else " : " + " ; ".join(pb)))
    out = SORTIES / "verifications" / "controle_apa.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join([
        "# Contrôle APA des références des fiches (comparées à Crossref)", "",
        f"{len(fiches)} fiches contrôlées : **{n_ok} sans écart**, {len(lignes)} à regarder.", "",
        "Rien n'a été corrigé automatiquement : Crossref est parfois incomplet ou mal saisi par l'éditeur.",
        "Pour un nom d'auteur, l'APA demande l'orthographe de la publication (accents compris).", "",
        "| Fiche | DOI | Écarts (valeur de Crossref) |", "|---|---|---|", *lignes]) + "\n", encoding="utf-8")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
