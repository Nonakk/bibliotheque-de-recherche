"""Ajouter un article depuis la bibliothèque (bouton « ➕ Ajouter un article »).

1. Chercher : DOI, lien doi.org ou titre -> notice complète (Crossref, complétée par OpenAlex : auteurs, titre,
   année, revue, volume, numéro, pages, citations, PDF libre ?). Un PDF déposé : son DOI est lu sur la 1re page.
2. Ajouter : l'article entre dans la file data/a_ajouter.json, puis, en arrière-plan :
   - PDF : celui déposé par le chercheur, sinon la version en accès libre (OpenAlex) -> articles/_nouveaux/ ;
     on vérifie que c'est le bon article (mots du titre retrouvés dans les premières pages) ;
   - texte intégral extrait -> data/textes_refs/<doi>.txt ;
   - fiche : écrite par Claude en suivant TOUTES les règles du projet (CLAUDE.md) : automatiquement si une
     commande « claude » connectée est disponible (réglage `claude_cli` de config.json, ou `claude` dans le PATH),
     sinon à la prochaine conversation avec Claude (« fais les fiches en attente »). Rien n'est inventé : sans
     texte intégral, pas de fiche (« texte payant : dépose le PDF »).
États : recherche_pdf, pdf_manquant, pdf_douteux, pret_pour_fiche, fiche_en_cours, fait, erreur.
Usage : py scripts/ajout_article.py etat | chercher "<doi ou titre>" | fiches   (fiches = lance Claude sur la file)
"""
import base64
import html
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import unicodedata

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from commun import CONFIG, DATA, DOI_RE, RACINE, SESSION, get_json, nettoyer_doi, OPENALEX

FILE = DATA / "a_ajouter.json"
NOUVEAUX = RACINE / "articles" / "_nouveaux"
TEXTES = DATA / "textes_refs"
VERROU = threading.Lock()
CROSSREF = "https://api.crossref.org/works"


def charger():
    try:
        return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    except Exception:
        return {}


def enregistrer(reg):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(FILE)


def maj(cle, **champs):
    with VERROU:
        reg = charger()
        e = reg.setdefault(cle, {})
        e.update(champs)
        e["maj"] = dt.datetime.now().isoformat(timespec="seconds")
        enregistrer(reg)
        return e


def deja_la():
    """DOI déjà dans la bibliothèque (PDF rangé ou fiche faite)."""
    d = set()
    try:
        d |= {k.lower() for k in json.loads((DATA / "pdf_index.json").read_text(encoding="utf-8")) if k.startswith("10.")}
    except Exception:
        pass
    try:
        d |= {k.lower() for k, v in json.loads((DATA / "suivi_fiches.json").read_text(encoding="utf-8")).items() if v.get("fiche")}
    except Exception:
        pass
    return d


# ---------- 1. Notice -----------------------------------------------------------------------------
def _notice_crossref(m):
    aut = [" ".join(x for x in (a.get("given"), a.get("family")) if x) or a.get("name", "") for a in m.get("author") or []]
    date = (m.get("issued") or {}).get("date-parts") or [[None]]
    return {"doi": nettoyer_doi(m.get("DOI") or ""), "titre": html.unescape(re.sub(r"<[^>]+>", "", " ".join(m.get("title") or [""]))).strip(),
            "auteurs": [a for a in aut if a], "annee": date[0][0] if date and date[0] else None,
            "revue": html.unescape(" ".join(m.get("container-title") or [""])).strip(), "volume": m.get("volume") or "",
            "numero": m.get("issue") or "", "pages": m.get("page") or m.get("article-number") or "",
            "type": m.get("type") or "", "editeur": m.get("publisher") or ""}


def _completer_openalex(n):
    w = get_json(f"{OPENALEX}/works/doi:{n['doi']}") if n.get("doi") else None
    if not w:
        return n
    n["cites"] = w.get("cited_by_count") or 0
    urls = [(l or {}).get("pdf_url") for l in [w.get("best_oa_location")] + (w.get("locations") or [])]
    n["pdf_libre"] = [u for u in dict.fromkeys(urls) if u]
    if not n.get("auteurs"):
        n["auteurs"] = [a["author"]["display_name"] for a in w.get("authorships") or []]
    if not n.get("titre"):
        n["titre"] = w.get("title") or ""
    if not n.get("annee"):
        n["annee"] = w.get("publication_year")
    ab = w.get("abstract_inverted_index")
    if ab:
        mots = sorted((p, m) for m, ps in ab.items() for p in ps)
        n["resume"] = " ".join(m for _, m in mots)
    return n


def chercher(requete):
    """Liste de notices candidates (la première est la plus probable)."""
    q = (requete or "").strip()
    m = DOI_RE.search(q)
    la = deja_la()
    if m:
        doi = nettoyer_doi(m.group(0))
        r = get_json(f"{CROSSREF}/{doi}")
        notices = [_notice_crossref(r["message"])] if r and r.get("message") else [{"doi": doi}]
    else:
        r = get_json(CROSSREF, {"query.bibliographic": q, "rows": 5,
                                "select": "DOI,title,author,issued,container-title,volume,issue,page,article-number,type,publisher"})
        notices = [_notice_crossref(x) for x in ((r or {}).get("message") or {}).get("items", [])]
    sortie = []
    for n in notices[:5]:
        if not n.get("doi"):
            continue
        n = _completer_openalex(n)
        n["deja"] = n["doi"] in la
        n["en_file"] = n["doi"] in charger()
        sortie.append(n)
    return sortie


def doi_du_pdf(data):
    """DOI écrit dans les premières pages d'un PDF déposé."""
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as d:
        t = "\n".join(d[i].get_text() for i in range(min(3, d.page_count)))
    m = DOI_RE.search(t)
    return nettoyer_doi(m.group(0)) if m else "", t[:400]


def _sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


ORGA_RE = re.compile(r"\b((?:Fondation|Association|Institut|Observatoire|Collectif|F[ée]d[ée]ration|Union|Centre|Agence|Haut Conseil|Conseil|Minist[èe]re|Direction)"
                     r"(?: (?:de|des|du|d'|d’|la|le|les|pour|et|à|en|national|nationale|[A-ZÉÈÀ][\w'’\-]*)){1,7}"
                     r"|Petits Fr[èe]res des Pauvres|Secours [Cc]atholique|Secours [Pp]opulaire|Cr[ée]doc|CREDOC|DREES|INSEE|Insee|Ifop|IFOP|"
                     r"Croix-Rouge(?: fran[çc]aise)?|Emma[üu]s(?: [A-Z][\w]+)?|Restos du C[œo]eur|Unccas|UNCCAS|Monalisa|MONALISA|Fondation Abb[ée] Pierre)")
AUTEURS_RE = re.compile(r"(?im)^\s*(?:auteur(?:e|s|es)?|r[ée]dig[ée]e? par|r[ée]dacteurs?(?: et r[ée]dactrices?)?|[ée]tude r[ée]alis[ée]e par|"
                        r"coordination|sous la direction de|(?-i:Par))\s*[:\-–]?\s*((?:[A-ZÉÈ][\w'’\-.]+[ \-]?){2,}.{0,140})$")


def _propre(s, n=200):
    return re.sub(r"\s+", " ", s or "").strip(" -–:;,.")[:n]


def infos_du_pdf(data):
    """Notice d'un document sans DOI lue dans le PDF : titre (plus gros texte de la couverture), auteurs,
    organisme (fondation, association, institut…) et année. Rien n'est inventé : ce qui n'est pas trouvé reste vide."""
    import collections
    import pymupdf
    with pymupdf.open(stream=data, filetype="pdf") as d:
        meta = d.metadata or {}
        pages = [d[i].get_text() for i in range(min(4, d.page_count))]
        fin = "\n".join(d[i].get_text() for i in range(max(4, d.page_count - 3), d.page_count))  # page de crédits
        titre = ""
        for i in range(min(2, d.page_count)):  # couverture, sinon page suivante
            lignes = []
            for b in d[i].get_text("dict")["blocks"]:
                for l in b.get("lines", []):
                    txt = "".join(s["text"] for s in l["spans"]).strip()
                    if len(re.sub(r"[^A-Za-zÀ-ÿ]", "", txt)) >= 3:
                        lignes.append((round(max(s["size"] for s in l["spans"]), 1), l["bbox"][1], txt))
            if not lignes:
                continue
            grand = max(t[0] for t in lignes)
            hautes = sorted((t for t in lignes if t[0] >= grand - 0.6), key=lambda t: t[1])
            titre = _propre(" ".join(t[2] for t in hautes))
            # sous-titre éventuel : la taille juste en dessous, si elle suit directement le titre
            autres = sorted({t[0] for t in lignes if t[0] < grand - 0.6 and t[0] >= 0.6 * grand}, reverse=True)
            if autres and len(titre) < 40:
                sous = [t for t in lignes if abs(t[0] - autres[0]) < 0.6 and t[1] > hautes[-1][1] and t[1] - hautes[-1][1] < 4 * grand]
                if sous and len(" ".join(t[2] for t in sous)) < 160:
                    titre = _propre(titre + " : " + " ".join(t[2] for t in sorted(sous, key=lambda t: t[1])))
            if len(titre) >= 10:
                break
    if len(titre) < 10 and len(meta.get("title") or "") >= 10:
        titre = _propre(meta["title"])
    texte = "\n".join(pages)
    orgas = collections.Counter(_propre(m.group(1), 70) for m in ORGA_RE.finditer(texte + "\n" + fin))
    organisme = orgas.most_common(1)[0][0] if orgas else ""
    copy = re.search(r"©\s*(?:\d{4}\s*)?([^\n—–|]{3,80}?)\s*(?:[—–|-]\s*\w+\s*(\d{4})|\n|$)", fin + "\n" + texte)
    if copy and len(_propre(copy.group(1))) >= 3:  # l'éditeur du document (« © Fondation de France — Janvier 2026 »)
        organisme = _propre(copy.group(1), 80)
    auteurs = []
    m = AUTEURS_RE.search(texte) or AUTEURS_RE.search(fin)
    if m:
        bloc = m.group(1) + "".join(", " + x for x in re.findall(r"(?im)^\s*en collaboration avec\s+(.+)$", (fin + "\n" + texte)[m.start():][:600]))
        bloc = re.sub(r"\([^)]*\)|\s[–—-]\s[^,;]*", "", bloc)  # « (direction…) » et « – Laboratoire » retirés
        auteurs = list({_propre(a, 60).lower(): _propre(a, 60) for a in reversed(re.split(r",| et | and |;|/", bloc)) if len(_propre(a)) >= 4}.values())[::-1][:8]
    a_meta = _propre(meta.get("author") or "", 80)
    if not auteurs and a_meta and not re.search(r"(?i)microsoft|adobe|word|indesign|acrobat|user|admin|^\W*$", a_meta):
        auteurs = [a_meta]
    ans = collections.Counter(int(y) for y in re.findall(r"\b(20[0-3]\d|19[89]\d)\b", "\n".join(pages[:2])))
    annee = ans.most_common(1)[0][0] if ans else None
    if copy and copy.group(2):
        annee = int(copy.group(2))  # date de publication
    if not annee and re.match(r"D:(\d{4})", meta.get("creationDate") or ""):
        annee = int(meta["creationDate"][2:6])
    return {"titre": titre, "auteurs": auteurs or ([organisme] if organisme else []), "organisme": organisme,
            "editeur": organisme, "annee": annee, "type": "rapport"}


def _proche(a, b):
    ma, mb = set(re.findall(r"[a-z]{4,}", _sans_accent(a))), set(re.findall(r"[a-z]{4,}", _sans_accent(b)))
    return bool(ma and mb) and len(ma & mb) / max(len(ma), len(mb)) >= 0.8


def notice_du_pdf(data):
    """DOI du PDF ; sinon titre lu dans le PDF, puis recherche Crossref (au cas où il aurait un DOI) ;
    sinon notice « sans DOI » complète, prête à être ajoutée telle quelle."""
    doi, debut = doi_du_pdf(data)
    if doi:
        return {"doi": doi, "debut": debut, "notices": chercher(doi)}
    infos = infos_du_pdf(data)
    if infos["titre"]:
        try:
            cand = [n for n in chercher(infos["titre"]) if _proche(n.get("titre", ""), infos["titre"])]
            if cand:
                return {"doi": cand[0]["doi"], "debut": debut, "notices": cand[:1]}
        except Exception:
            pass
    return {"doi": "", "debut": debut, "notices": [], "auto": infos}

# ---------- 2. Ajout ------------------------------------------------------------------------------
def _sans_accent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def _nom(n):
    aut = (n.get("auteurs") or ["Auteur"])[0]
    aut = aut if str(n.get("doi", "")).startswith("sansdoi:") else aut.split()[-1]  # organisme gardé en entier
    titre = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", n.get("titre") or "article")
    return re.sub(r"\s+", " ", f"{aut} {n.get('annee') or ''} - {titre}")[:110].rstrip(" .") + ".pdf"


def bon_article(data, titre):
    """Vrai si au moins 60 % des mots du titre se retrouvent dans les 3 premières pages."""
    import pymupdf
    try:
        with pymupdf.open(stream=data, filetype="pdf") as d:
            t = _sans_accent(" ".join(d[i].get_text() for i in range(min(3, d.page_count))))
            pages = d.page_count
    except Exception:
        return False, 0
    mots = [w for w in re.findall(r"[a-z]{4,}", _sans_accent(titre))]
    if not mots:
        return True, pages
    return sum(1 for w in mots if w in t) / len(mots) >= 0.6, pages


def cle_sans_doi(titre):
    """Clé d'un document sans DOI (rapport, littérature grise) : sansdoi:<titre simplifié>."""
    return "sansdoi:" + re.sub(r"[^a-z0-9]+", "-", _sans_accent(titre)).strip("-")[:60]


def ajouter(notice, pdf_b64=None):
    doi = nettoyer_doi(notice["doi"]) if notice.get("doi") else cle_sans_doi(notice["titre"])
    e = maj(doi, **{k: notice.get(k) for k in ("titre", "auteurs", "annee", "revue", "volume", "numero", "pages",
                                                 "cites", "pdf_libre", "resume", "type", "editeur", "organisme", "espace")},
            doi=doi, statut="recherche_pdf", message="Je cherche le PDF…",
            ajoute_le=dt.date.today().isoformat())
    data = base64.b64decode(pdf_b64) if pdf_b64 else None
    threading.Thread(target=_traiter, args=(doi, data), daemon=True).start()
    return e


def _traiter(doi, data=None):
    try:
        e = charger()[doi]
        if not data:
            for u in e.get("pdf_libre") or []:
                try:
                    r = SESSION.get(u, timeout=60, headers={"Accept": "application/pdf,*/*", "User-Agent": "Mozilla/5.0"})
                    if r.ok and r.content[:5] == b"%PDF-":
                        data = r.content
                        break
                except Exception:
                    continue
        if not data:
            return maj(doi, statut="pdf_manquant", message="Pas de version libre : télécharge le PDF avec ton accès "
                       "université, puis dépose-le ici (bouton « Déposer le PDF »).")
        ok, pages = bon_article(data, e.get("titre", ""))
        ok = ok or doi.startswith("sansdoi:")  # PDF déposé par le chercheur lui-même, titre saisi à la main
        if not ok:
            return maj(doi, statut="pdf_douteux", message="Le PDF trouvé ne semble pas être le bon article "
                       "(titre absent des premières pages) : dépose le bon PDF.")
        NOUVEAUX.mkdir(parents=True, exist_ok=True)
        pdf = NOUVEAUX / _nom(e)
        pdf.write_bytes(data)
        import pymupdf
        with pymupdf.open(pdf) as d:
            texte = "\n".join(p.get_text() for p in d)
        if len(texte) < 3000:
            return maj(doi, statut="pdf_douteux", pdf=str(pdf.relative_to(RACINE)), message="Le PDF contient très peu "
                       "de texte (scan ?) : Claude devra le lire par reconnaissance de texte.")
        TEXTES.mkdir(parents=True, exist_ok=True)
        txt = TEXTES / (doi.replace("/", "_").replace(":", "_") + ".txt")
        txt.write_text(f"[Ajouté depuis la bibliothèque le {dt.date.today().isoformat()}, doi:{doi}]\n" + texte, encoding="utf-8")
        maj(doi, statut="pret_pour_fiche", pdf=str(pdf.relative_to(RACINE)), texte=str(txt.relative_to(RACINE)),
            pages_pdf=pages, message="PDF et texte prêts : la fiche va être rédigée par Claude.")
        try:  # tout de suite dans Zotero, avec la même notice
            import sync_ajouts_zotero
            sync_ajouts_zotero.vers_zotero()
        except Exception:
            pass
        lancer_claude(doi)
    except Exception as x:
        maj(doi, statut="erreur", message=f"Erreur : {x}")


# ---------- 3. Fiche par Claude ---------------------------------------------------------------------
def commande_claude():
    c = CONFIG.get("claude_cli")
    if c and pathlib.Path(c).exists():
        return c
    return shutil.which("claude")


CONSIGNE = """Nouvel article ajouté par le chercheur depuis sa bibliothèque : DOI {doi} — {titre}.
PDF : {pdf} ; texte intégral : {texte}.
Suis EXACTEMENT le CLAUDE.md du projet (workflow « analyser de nouveaux articles » et « Synthèse des preuves ») :
1. lis le texte intégral en entier (hors bibliographie) et vérifie que c'est le bon article, complet ;
2. écris la fiche dans sorties/fiches/ (modèle exact), puis `py scripts/verifier_fiches.py <fiche>` jusqu'à 0 nombre inexpliqué ;
3. ajoute l'article dans data/classement_refs.json (thematique, pertinence_these, design_court, pourquoi) et data/suivi_fiches.json ;
4. ajoute 1 à 4 résultats dans data/synthese_preuves.json avec titre_clair, interpretation, precisions et extrait mot pour mot,
   puis `py scripts/verifier_preuves.py <fiche sans .md>` jusqu'à 0 ; mets à jour data/hypotheses_preuves.json si besoin ;
5. `py scripts/ranger_pdf.py --appliquer`, `py scripts/synthese_excel.py`, puis `py scripts/construire_recherche.py`.
Rien d'inventé : tout ce qui est dans la fiche vient du texte. N'envoie rien vers Zotero et ne lance pas la veille.
Termine par une ligne « FICHE: <nom du fichier de la fiche> »."""


def lancer_claude(doi):
    cmd = commande_claude()
    if not cmd or not CONFIG.get("fiche_auto", True):
        return maj(doi, statut="pret_pour_fiche", message="PDF et texte prêts. La fiche sera rédigée par Claude à ta "
                   "prochaine conversation (dis-lui : « fais les fiches en attente »).")
    e = maj(doi, statut="fiche_en_cours", message="Claude rédige la fiche (quelques minutes)…")
    try:
        r = subprocess.run([cmd, "-p", CONSIGNE.format(doi=doi, titre=e.get("titre", ""), pdf=e.get("pdf", ""), texte=e.get("texte", "")),
                            "--permission-mode", "acceptEdits",
                            "--allowedTools", "Read", "Write", "Edit", "Grep", "Glob", "Bash(py scripts/*)"],
                           cwd=str(RACINE), capture_output=True, text=True, encoding="utf-8", timeout=3600)
        sortie = (r.stdout or "") + (r.stderr or "")
        if "not logged in" in sortie.lower() or "/login" in sortie:
            return maj(doi, statut="pret_pour_fiche", message="Claude n'est pas connecté sur cet ordinateur : la fiche "
                       "sera rédigée à ta prochaine conversation (« fais les fiches en attente »).")
        m = re.search(r"FICHE:\s*(\S+\.md)", sortie)
        if m and (RACINE / "sorties" / "fiches" / pathlib.Path(m.group(1)).name).exists():
            return maj(doi, statut="fait", fiche=pathlib.Path(m.group(1)).name, message="✓ Fiche rédigée et vérifiée.")
        maj(doi, statut="pret_pour_fiche", message="Claude n'a pas pu finir la fiche : elle sera reprise à ta prochaine conversation.")
    except Exception as x:
        maj(doi, statut="pret_pour_fiche", message=f"Claude n'a pas pu être lancé ({x}) : fiche à la prochaine conversation.")


def marquer_faites():
    """Passe « fait » les articles de la file dont la fiche existe (après une conversation avec Claude)."""
    try:
        suivi = json.loads((DATA / "suivi_fiches.json").read_text(encoding="utf-8"))
    except Exception:
        return
    with VERROU:
        reg = charger()
        for d, e in reg.items():
            f = (suivi.get(d) or {}).get("fiche")
            if f and e.get("statut") != "fait":
                e.update(statut="fait", fiche=f, message="✓ Fiche rédigée et vérifiée.")
        enregistrer(reg)


def etat():
    marquer_faites()
    return charger()


if __name__ == "__main__":
    a = sys.argv[1:] or ["etat"]
    if a[0] == "chercher":
        print(json.dumps(chercher(" ".join(a[1:])), ensure_ascii=False, indent=1))
    elif a[0] == "fiches":
        for d, e in etat().items():
            if e.get("statut") == "pret_pour_fiche":
                lancer_claude(d)
    else:
        for d, e in etat().items():
            print(f"{e.get('statut', '?'):16} {d}  {e.get('titre', '')[:70]}  — {e.get('message', '')}")
