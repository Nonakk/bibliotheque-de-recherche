"""Liste des textes intégraux à récupérer avec l'accès de votre établissement (c'est le chercheur qui se connecte, jamais l'outil).

Source : data/suivi_fiches.json (références classées sans texte : « payant », « echec », « incomplet »),
plus les corrections d'articles à lire (sorties/verifications/retractions.md) et les textes que les synthèses
signalent comme manquants (sorties/syntheses/*.md, lignes « à télécharger »).
Pour chacun : lien direct (DOI), recherche dans le catalogue de l'université, et pistes si l'accès échoue
(prêt entre bibliothèques, demande à l'auteur : un brouillon peut être préparé par le redacteur-de-mails).
Résultat : « A telecharger (acces universite).md » à la racine du dossier.
Usage : py scripts/liste_a_telecharger.py
"""
import json
import re
import sys
import urllib.parse

from commun import DATA, RACINE, SORTIES, oa_par_dois

sys.stdout.reconfigure(encoding="utf-8")
suivi = json.loads((DATA / "suivi_fiches.json").read_text(encoding="utf-8"))
classes = json.loads((DATA / "classement_refs.json").read_text(encoding="utf-8"))
ETATS = {"payant": "payant", "echec": "téléchargement échoué", "incomplet": "PDF incomplet"}

items = []
for doi, s in suivi.items():
    if s.get("texte") in ETATS and not s.get("fiche"):
        c = classes.get(doi, {})
        items.append({"doi": doi, "titre": s.get("titre") or c.get("titre") or "", "etoiles": s.get("etoiles") or c.get("pertinence_projet") or 0,
                      "etat": ETATS[s["texte"]], "pourquoi": c.get("pourquoi", "")})
# Titres complets (le suivi les tronque) : OpenAlex
meta = oa_par_dois([it["doi"] for it in items], "doi,title,publication_year,authorships") or {}
par_doi = {(w.get("doi") or "").replace("https://doi.org/", "").lower(): w for w in meta.values()}
for it in items:
    w = par_doi.get(it["doi"].lower())
    if w and w.get("title"):
        it["titre"] = w["title"]
        aut = [a["author"]["display_name"].split()[-1] for a in (w.get("authorships") or [])[:3] if a.get("author")]
        it["ref"] = f"{', '.join(aut)}{' et al.' if len(w.get('authorships') or []) > 3 else ''} ({w.get('publication_year') or 's.d.'})"
items.sort(key=lambda x: (-int(x["etoiles"] or 0), x["titre"]))

# Corrections publiées à lire (rapport de retractions.py)
corrections = []
f_r = SORTIES / "verifications" / "retractions.md"
if f_r.exists():
    for l in f_r.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|[^|]*\|\s*(correction|erratum|rétractation|retraction)[^|]*\|\s*(10\.\S+)\s*\|\s*(https://doi\.org/\S+)", l, re.I)
        if m:
            corrections.append((m.group(2), m.group(3)))


def liens(doi, titre):
    q = urllib.parse.quote(titre[:150] or doi)
    return (f"[article](https://doi.org/{doi}) · "
            f"[Google Scholar (versions)](https://scholar.google.com/scholar?q={q})")


md = ["# Textes à récupérer avec ton accès université", "",
      "Pour chaque article : ouvre le lien « article » (connecté à l'université) ou cherche le titre dans le catalogue de la BU. C'est toi qui te connectes (je ne saisis jamais d'identifiant). Une fois le PDF téléchargé, dépose-le dans "
      "`articles/_nouveaux/` et dis « j'ai ajouté des articles » : la fiche sera faite.", "",
      "**Si l'accès échoue** : 1) le lien Google Scholar « Toutes les versions » trouve souvent une version auteur ; "
      "2) demande en prêt entre bibliothèques (PEB) à la BU ; 3) écris à l'auteur (je peux préparer le brouillon du mail).", "",
      ]
# En tête : les articles de la veille que le chercheur a choisi d'ajouter à sa bibliothèque et dont le PDF n'est pas libre
try:
    reg = json.loads((DATA / "veille_registre.json").read_text(encoding="utf-8"))
except Exception:
    reg = {}
veille = [e for e in reg.values() if e.get("statut") == "a_integrer" and not str(e.get("pdf", "")).startswith("articles/")]
if veille:
    md += [f"## ⭐ Ajoutés depuis la veille : à télécharger en premier ({len(veille)})", ""]
    for e in veille:
        md.append(f"- **{e['titre']}** — {e.get('auteurs', '')} ({e.get('annee', '')}), *{e.get('revue', '')}*  ")
        md.append(f"  {liens(e['doi'], e['titre']) if e.get('doi') else e.get('lien', '')}")
    md.append("")
md += [f"## Articles classés sans texte intégral ({len(items)}), du plus pertinent au moins pertinent", ""]
for it in items:
    md.append(f"- {'★' * int(it['etoiles'] or 0)}{'☆' * (5 - int(it['etoiles'] or 0))} {it.get('ref', '')} **{it['titre'] or it['doi']}** — {it['etat']}  ")
    md.append(f"  {liens(it['doi'], it['titre'])}" + (f"  \n  *Pourquoi : {it['pourquoi']}*" if it["pourquoi"] else ""))
if corrections:
    md += ["", "## Corrections publiées à lire (pour vérifier les chiffres des fiches)", ""]
    md += [f"- Article {d} : [lire la correction]({u})" for d, u in corrections]
manques = []
for f in sorted((SORTIES / "syntheses").glob("*.md")) if (SORTIES / "syntheses").exists() else []:
    for l in f.read_text(encoding="utf-8").splitlines():
        if re.search(r"à télécharger|texte intégral manquant|sans fiche", l, re.I) and len(l) < 400:
            manques.append(f"- {l.strip('- ').strip()} *(source : {f.name})*")
if manques:
    md += ["", "## Textes signalés comme manquants dans les synthèses", ""] + manques[:40]
(RACINE / "A telecharger (acces universite).md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(f"{len(items)} articles, {len(corrections)} corrections, {len(manques)} manques -> A telecharger (acces universite).md")
