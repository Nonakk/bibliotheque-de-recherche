"""Synchronisation dans les deux sens entre Zotero et la bibliothèque (data/mes_lectures.json) :
- marqueur « Lu » <-> bouton « Marquer lu » ; marqueur « Wishlist » <-> bouton « ☆ Wishlist » ;
- « Mes 3 lignes » <-> bloc « Mes 3 lignes (perso) » de la note « fiche de lecture » dans Zotero (et dans la fiche).

Règle : on compare chaque côté à l'état de la synchronisation précédente (data/lectures_sync_etat.json) :
- marqué « Lu » dans Zotero depuis la dernière fois → coché « lu » dans la bibliothèque ;
- marqueur « Lu » retiré dans Zotero → décoché dans la bibliothèque ;
- coché « lu » dans la bibliothèque → marqueur « Lu » ajouté dans Zotero (sur tous les exemplaires de ce DOI) ;
- décoché dans la bibliothèque → marqueur « Lu » retiré dans Zotero.
Seul le marqueur « Lu » est touché dans Zotero ; rien d'autre n'est modifié. Les articles sans DOI ne sont pas suivis.
Zotero est lu par son API web (à jour même avant la synchronisation de Zotero sur le PC) ; la clé est dans le coffre du système (scripts/cles.py).

Usage : py scripts/sync_lectures.py           (synchronise)
        py scripts/sync_lectures.py --test    (montre ce qui serait fait, sans rien changer)
Lancé aussi automatiquement par la bibliothèque (à l'ouverture et à chaque clic « Marquer lu »).
"""
import datetime as dt
import json
import pathlib
import sys
import threading
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from commun import CONFIG, DATA, ZOTERO_ACTIF, _requete_zotero, nettoyer_doi  # noqa: E402

MARQUEUR = "Lu"
F_LECT = DATA / "mes_lectures.json"
F_ETAT = DATA / "lectures_sync_etat.json"
BASE = f"https://api.zotero.org/users/{CONFIG.get('zotero_user_id')}"
VERROU = threading.Lock()


def _h(extra=None):
    return {"Zotero-API-Key": CONFIG.get("zotero_api_key", ""), "Zotero-API-Version": "3", **(extra or {})}


def _api(methode, chemin, **kw):
    for essai in range(4):
        r = requests.request(methode, BASE + chemin, headers=_h(kw.pop("headers", None)), timeout=30, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(int(r.headers.get("Retry-After", 2 + 3 * essai)))
            continue
        return r
    return r


def _lire(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return defaut


def _ecrire(f, donnees):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


# Marqueurs Zotero reliés à la bibliothèque : nom du marqueur -> champ dans mes_lectures.json
MARQUEURS = {"Lu": "lu", "Wishlist": "wishlist"}


def zotero_marques(tag=MARQUEUR):
    """DOI -> titre des documents portant ce marqueur dans Zotero (API web)."""
    sortie, debut = {}, 0
    while True:
        r = _api("GET", "/items", params={"tag": tag, "format": "json", "limit": 100, "start": debut})
        if r.status_code != 200:
            raise RuntimeError(f"Zotero injoignable ({r.status_code})")
        lot = r.json()
        for it in lot:
            d = it.get("data", {})
            doi = nettoyer_doi(d.get("DOI") or "")
            if doi and not d.get("deleted"):
                sortie[doi] = d.get("title", "")
        if len(lot) < 100:
            return sortie
        debut += 100


zotero_lus = zotero_marques  # ancien nom


def cles_par_doi(doi):
    """Clés Zotero des documents (non supprimés) qui portent ce DOI."""
    lignes = _requete_zotero(f"""SELECT i.key FROM items i JOIN itemData d USING(itemID) JOIN fields f USING(fieldID)
        JOIN itemDataValues v USING(valueID) WHERE f.fieldName='DOI' AND lower(v.value) LIKE '%{doi.replace("'", "")}'
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems)""")
    return [l[0] for l in lignes]


def marquer_zotero(doi, ajouter, tag=MARQUEUR):
    n = 0
    for cle in cles_par_doi(doi):
        r = _api("GET", f"/items/{cle}")
        if r.status_code != 200:
            continue
        it = r.json()
        tags = [t for t in it["data"].get("tags", []) if t.get("tag") != tag]
        if ajouter:
            tags.append({"tag": tag})
        if sorted(t["tag"] for t in tags) == sorted(t["tag"] for t in it["data"].get("tags", [])):
            continue
        p = _api("PATCH", f"/items/{cle}", json={"tags": tags},
                 headers={"If-Unmodified-Since-Version": str(it["version"])})
        n += p.status_code == 204
    return n


COULEURS = {"Lu": "#5FB236", "Wishlist": "#FF8C19"}  # touches 1 et 2 dans Zotero


def assurer_couleurs():
    """Remet les marqueurs colorés « Lu » et « Wishlist » s'ils ont disparu (sans toucher aux autres couleurs)."""
    r = _api("GET", "/settings/tagColors")
    actuel = r.json().get("value", []) if r.status_code == 200 else []
    noms = {c["name"] for c in actuel}
    manque = [{"name": n, "color": c} for n, c in COULEURS.items() if n not in noms]
    if manque:
        v = r.headers.get("Last-Modified-Version") if r.status_code == 200 else "0"
        _api("PUT", "/settings/tagColors", json={"value": manque + actuel},
             headers={"If-Unmodified-Since-Version": str(r.json().get("version", v) if r.status_code == 200 else 0)})


def synchroniser(test=False):
    if not ZOTERO_ACTIF:  # sans Zotero, « Lu », « Wishlist » et « Mes 3 lignes » vivent dans la bibliothèque seule
        return {"zotero_vers_biblio": [], "biblio_vers_zotero": [], "retires_biblio": [], "retires_zotero": [],
                "notes_vers_zotero": [], "notes_vers_biblio": [], "blocs_ajoutes": 0}
    if not test:
        try:
            assurer_couleurs()
        except Exception:
            pass
    with VERROU:
        lect = _lire(F_LECT, {})
        etat_complet = _lire(F_ETAT, {})
        maintenant = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        bilan = {"zotero_vers_biblio": [], "biblio_vers_zotero": [], "retires_biblio": [], "retires_zotero": []}
        nouvel_etat = {}
        for tag, champ in MARQUEURS.items():
            cle_etat = "lus" if champ == "lu" else champ
            etat = set(etat_complet.get(cle_etat, []))
            z = zotero_marques(tag)
            Z = set(z)
            F = {d for d, e in lect.items() if e.get(champ)}
            for d in Z - etat - F:  # posé dans Zotero
                bilan["zotero_vers_biblio"].append((tag, d))
                if not test:
                    e = lect.setdefault(d, {})
                    e.update({champ: True, "titre": e.get("titre") or z[d], "maj": maintenant})
                    if champ == "lu":
                        e["date"] = e.get("date") or dt.date.today().isoformat()
            for d in (etat - Z) & F:  # retiré dans Zotero
                bilan["retires_biblio"].append((tag, d))
                if not test:
                    lect[d].update({champ: False, "maj": maintenant})
                    if champ == "lu":
                        lect[d]["date"] = ""
            for d in F - etat - Z:  # coché dans la bibliothèque
                bilan["biblio_vers_zotero"].append((tag, d))
                if not test:
                    marquer_zotero(d, True, tag)
            for d in (etat - F) & Z:  # décoché dans la bibliothèque
                bilan["retires_zotero"].append((tag, d))
                if not test:
                    marquer_zotero(d, False, tag)
            nouvel_etat[cle_etat] = sorted(d for d, e in lect.items() if e.get(champ)) if not test else sorted(etat)
        notes_etat = etat_complet.get("notes", {})
        versions = etat_complet.get("versions_notes", {})
        bilan.update(synchroniser_notes(lect, notes_etat, versions, maintenant, test))
        if not test:
            _ecrire(F_LECT, lect)
            _ecrire(F_ETAT, {**nouvel_etat, "notes": notes_etat, "versions_notes": versions,
                             "derniere_synchro": maintenant})
        return bilan


# ---------- « Mes 3 lignes » <-> note « fiche de lecture » dans Zotero ----------------------------
# Dans la note Zotero de la fiche, un bloc « Mes 3 lignes (perso) » (avant « Version de la fiche »).
# le chercheur peut écrire dans la bibliothèque OU dans ce bloc de la note Zotero : l'autre côté suit.
# Le texte est aussi recopié dans la fiche (section « ## Mes 3 lignes (perso) »), pour qu'il ne se perde
# jamais quand la note de la fiche est régénérée par zotero_api.py.
import html as _html  # noqa: E402
import re as _re  # noqa: E402

TITRE_BLOC = "Mes 3 lignes (perso)"
SECTION_MD = f"## {TITRE_BLOC}"
FICHES = DATA.parent / "sorties" / "fiches"
_RE_BLOC = _re.compile(r"<h2>\s*" + _re.escape(TITRE_BLOC) + r"\s*</h2>(.*?)(?=<h[12][ >]|<p>\s*<(?:i|em)>\s*Version de la fiche|</div>\s*$|$)", _re.S)


def fiches_par_doi():
    sortie = {}
    for f in FICHES.glob("*.md"):
        m = _re.search(r"https://doi\.org/(10\.\S+?)[\s)*]", f.read_text(encoding="utf-8")[:3000] + " ")
        if m:
            sortie[m.group(1).rstrip(".").lower()] = f
    return sortie


def bloc_vers_texte(contenu):
    t = _re.sub(r"<br\s*/?>", "\n", contenu)
    t = _re.sub(r"</p>\s*", "\n", t)
    t = _html.unescape(_re.sub(r"<[^>]+>", "", t))
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())


def texte_vers_bloc(texte):
    lignes = [l for l in texte.splitlines() if l.strip()] or [""]
    return f"<h2>{TITRE_BLOC}</h2>" + "".join(f"<p>{_html.escape(l)}</p>" for l in lignes)


def notes_fiches_zotero():
    """DOI -> (clé, version locale, html) de la note « fiche de lecture » (base Zotero du PC)."""
    lignes = _requete_zotero("""SELECT i.key, i.version, n.note,
        (SELECT lower(v.value) FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
         WHERE d.itemID=n.parentItemID AND f.fieldName='DOI')
        FROM itemNotes n JOIN items i USING(itemID)
        WHERE n.note LIKE '%Version de la fiche%' AND n.note LIKE '%Question(s) de recherche%'
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems) ORDER BY i.dateAdded DESC""")
    sortie = {}
    for cle, version, note, doi in lignes:
        doi = nettoyer_doi(doi or "")
        if doi and doi not in sortie:
            sortie[doi] = (cle, version, note or "")
    return sortie


def ecrire_note_zotero(cle, texte):
    r = _api("GET", f"/items/{cle}")
    if r.status_code != 200:
        return None
    it = r.json()
    h = it["data"]["note"]
    nouveau = texte_vers_bloc(texte)
    if _RE_BLOC.search(h):
        h = _RE_BLOC.sub(lambda m: nouveau, h, count=1)
    elif _re.search(r"<p>\s*<(?:i|em)>\s*Version de la fiche", h):
        h = _re.sub(r"(<p>\s*<(?:i|em)>\s*Version de la fiche)", lambda m: nouveau + m.group(1), h, count=1)
    else:
        h = h + nouveau
    p = _api("PATCH", f"/items/{cle}", json={"note": h}, headers={"If-Unmodified-Since-Version": str(it["version"])})
    return int(p.headers.get("Last-Modified-Version", 0)) if p.status_code == 204 else None


def ecrire_section_fiche(f, texte):
    t = f.read_text(encoding="utf-8")
    bloc = f"{SECTION_MD}\n\n{texte.strip()}\n" if texte.strip() else ""
    motif = _re.compile(rf"{_re.escape(SECTION_MD)}\n.*?(?=\n## |\Z)", _re.S)
    if motif.search(t):
        t = motif.sub(lambda m: bloc.rstrip("\n"), t, count=1)
    elif bloc:
        if "## Mes notes (annotations Zotero)" in t:
            t = t.replace("## Mes notes (annotations Zotero)", bloc + "\n## Mes notes (annotations Zotero)", 1)
        else:
            t = t.rstrip("\n") + "\n\n" + bloc
    f.write_text(_re.sub(r"\n{3,}", "\n\n", t), encoding="utf-8")


def synchroniser_notes(lect, notes_etat, versions, maintenant, test=False):
    bilan = {"notes_vers_zotero": [], "notes_vers_biblio": [], "blocs_ajoutes": 0}
    fiches = fiches_par_doi()
    zot = notes_fiches_zotero()
    for doi, (cle, version, note) in zot.items():
        if doi not in fiches:
            continue
        m = _RE_BLOC.search(note)
        z_txt = bloc_vers_texte(m.group(1)) if m else None
        f_txt = ((lect.get(doi) or {}).get("notes") or "").strip()
        e_txt = notes_etat.get(doi, "")
        # Zotero pas encore à jour sur le PC après notre dernier envoi : on ne lit pas ce côté
        zotero_en_retard = version < versions.get(cle, 0)
        if not zotero_en_retard and z_txt is not None and z_txt != e_txt and f_txt == e_txt:
            bilan["notes_vers_biblio"].append(doi)  # le chercheur a écrit dans Zotero
            if not test:
                e = lect.setdefault(doi, {})
                e.update(notes=z_txt, maj=maintenant, titre=e.get("titre") or fiches[doi].stem)
                ecrire_section_fiche(fiches[doi], z_txt)
                notes_etat[doi] = z_txt
        elif f_txt != e_txt or (z_txt is None and not zotero_en_retard):
            if f_txt != e_txt:
                bilan["notes_vers_zotero"].append(doi)  # le chercheur a écrit dans la bibliothèque
            else:
                bilan["blocs_ajoutes"] += 1  # bloc vide à créer pour pouvoir écrire dans Zotero
            if not test:
                v = ecrire_note_zotero(cle, f_txt)
                if v:
                    versions[cle] = v
                if f_txt != e_txt:
                    ecrire_section_fiche(fiches[doi], f_txt)
                notes_etat[doi] = f_txt
    return bilan


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    b = synchroniser(test="--test" in sys.argv)
    print(("ESSAI : rien n'a été changé\n" if "--test" in sys.argv else "") +
          f"Zotero → bibliothèque : {len(b['zotero_vers_biblio'])} coché(s), {len(b['retires_biblio'])} décoché(s), "
          f"{len(b['notes_vers_biblio'])} « Mes 3 lignes » repris\n"
          f"Bibliothèque → Zotero : {len(b['biblio_vers_zotero'])} marqueur(s) « Lu » ajouté(s), "
          f"{len(b['retires_zotero'])} retiré(s), {len(b['notes_vers_zotero'])} « Mes 3 lignes » envoyés, "
          f"{b['blocs_ajoutes']} bloc(s) « Mes 3 lignes » ajouté(s) aux notes")
