"""Sources de veille en plus d'OpenAlex (toutes gratuites, sans clé) :
- theses.fr (ABES) : thèses françaises soutenues ou en cours ;
- HAL (archive ouverte française) : articles, rapports, mémoires, chapitres en français ;
- ClinicalTrials.gov (API v2) : essais et protocoles d'intervention enregistrés avant publication (utile surtout en santé et en psychologie).
Chaque fonction renvoie des dictionnaires au même format :
{id, source, titre, auteurs, date, lieu, resume, doi, lien, raison}
La littérature grise des associations (Fondation de France, Petits Frères des Pauvres, DREES, Crédoc,
Secours Catholique) n'a pas d'API : elle est regardée chaque mois par Claude dans la veille mensuelle.
"""
import datetime as dt
import re

from commun import CONFIG, SESSION


def _get(url, params):
    try:
        r = SESSION.get(url, params=params, timeout=30)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def _date_fr(s):
    """'15/10/2026' -> '2026-10-15'."""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else (s or "")


def theses_fr(requete, depuis, n=40):
    js = _get("https://theses.fr/api/v1/theses/recherche/", {"q": requete, "debut": 0, "nombre": n, "tri": "dateDesc"})
    sortie = []
    for t in (js or {}).get("theses", []):
        date = _date_fr(t.get("dateSoutenance")) or _date_fr(t.get("datePremiereInscriptionDoctorat"))
        if not date or date < depuis:
            continue
        aut = ", ".join(f"{a.get('prenom') or ''} {a.get('nom') or ''}".strip() for a in t.get("auteurs") or [])
        dirs = ", ".join(f"{a.get('prenom') or ''} {a.get('nom') or ''}".strip() for a in t.get("directeurs") or [])
        etat = "soutenue" if t.get("status") == "soutenue" else "en cours"
        sortie.append({"id": "these:" + t["id"], "source": "theses.fr", "titre": t.get("titrePrincipal") or "",
                       "auteurs": aut + (f" (dir. {dirs})" if dirs else ""), "date": date,
                       "lieu": f"Thèse {etat} — {t.get('discipline') or ''}, {t.get('etabSoutenanceN') or ''}",
                       "resume": "", "doi": "", "lien": f"https://theses.fr/{t.get('nnt') or t['id']}",
                       "raison": f"theses.fr : {requete}"})
    return sortie


def hal(requete, depuis, n=40):
    js = _get("https://api.archives-ouvertes.fr/search/", {
        "q": requete, "fq": f"producedDate_tdate:[{depuis}T00:00:00Z TO NOW]", "rows": n, "wt": "json",
        "sort": "producedDate_tdate desc",
        "fl": "halId_s,title_s,authFullName_s,producedDate_s,doiId_s,uri_s,journalTitle_s,docType_s,abstract_s,language_s"})
    types = {"ART": "Article", "COMM": "Communication", "OUV": "Livre", "COUV": "Chapitre", "THESE": "Thèse",
             "MEM": "Mémoire", "REPORT": "Rapport", "OTHER": "Autre", "UNDEFINED": "Prépublication"}
    sortie = []
    for d in ((js or {}).get("response") or {}).get("docs", []):
        titre = (d.get("title_s") or [""])[0]
        sortie.append({"id": "hal:" + d.get("halId_s", d.get("uri_s", "")), "source": "HAL", "titre": titre,
                       "auteurs": ", ".join((d.get("authFullName_s") or [])[:4]) + (" et al." if len(d.get("authFullName_s") or []) > 4 else ""),
                       "date": d.get("producedDate_s") or "",
                       "lieu": f"{types.get(d.get('docType_s'), d.get('docType_s') or '')} — {d.get('journalTitle_s') or ''}".strip(" —"),
                       "resume": (d.get("abstract_s") or [""])[0][:3000], "doi": (d.get("doiId_s") or "").lower(),
                       "lien": d.get("uri_s") or "", "raison": f"HAL : {requete}"})
    return sortie


def essais(requete, depuis, n=30):
    js = _get("https://clinicaltrials.gov/api/v2/studies", {
        "query.term": requete, "filter.advanced": f"AREA[StudyFirstPostDate]RANGE[{depuis},MAX]", "pageSize": n,
        "fields": "NCTId,BriefTitle,StudyFirstPostDate,OverallStatus,BriefSummary,LeadSponsorName,LocationCountry,EnrollmentCount,DesignAllocation"})
    sortie = []
    for s in (js or {}).get("studies", []):
        p = s.get("protocolSection") or {}
        ident = p.get("identificationModule") or {}
        statut = p.get("statusModule") or {}
        nct = ident.get("nctId", "")
        pays = sorted({l.get("country") for l in (p.get("contactsLocationsModule") or {}).get("locations", []) if l.get("country")})
        sortie.append({"id": "nct:" + nct, "source": "ClinicalTrials.gov", "titre": ident.get("briefTitle") or "",
                       "auteurs": ((p.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name", ""),
                       "date": (statut.get("studyFirstPostDateStruct") or {}).get("date", ""),
                       "lieu": f"Essai {statut.get('overallStatus', '').lower().replace('_', ' ')}"
                               + (f" — {', '.join(pays[:3])}" if pays else ""),
                       "resume": ((p.get("descriptionModule") or {}).get("briefSummary") or "")[:3000], "doi": "",
                       "lien": f"https://clinicaltrials.gov/study/{nct}", "raison": f"essais : {requete}"})
    return sortie


# Ces sources cherchent large : on ne garde que ce qui touche vraiment au sujet du projet
def _motif_sujet():
    mots = CONFIG.get("mots_projet", []) + CONFIG.get("mots_projet_fr", [])
    return re.compile("|".join(re.escape(m.lower()) for m in mots if m.strip()) or ".", re.I)


SUJET = _motif_sujet()  # mots du sujet du chercheur (config.json « mots_projet », « mots_projet_fr »)


def tout(cfg, depuis):
    """Interroge les trois sources avec les mots-clés de config.json ; dédoublonne par id."""
    vus, sortie = set(), []
    for fn, cle in ((theses_fr, "mots_cles_fr"), (hal, "mots_cles_fr"), (essais, "mots_cles_essais")):
        for req in cfg.get(cle, []):
            for d in fn(req, depuis):
                if not SUJET.search(d["titre"] + " " + d["resume"][:600]):
                    continue
                if d["id"] not in vus and d["titre"]:
                    vus.add(d["id"])
                    sortie.append(d)
                elif d["id"] in vus:
                    e = next(x for x in sortie if x["id"] == d["id"])
                    if d["raison"] not in e["raison"]:
                        e["raison"] += " | " + d["raison"]
    return sortie


if __name__ == "__main__":
    import sys
    from commun import CONFIG
    sys.stdout.reconfigure(encoding="utf-8")
    dep = (dt.date.today() - dt.timedelta(days=int(sys.argv[1]) if len(sys.argv) > 1 else 31)).isoformat()
    r = tout(CONFIG, dep)
    for d in r[:60]:
        print(f"[{d['source']}] {d['date']} {d['titre'][:90]} — {d['lieu'][:50]}")
    print(len(r), "résultats")
