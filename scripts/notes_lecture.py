"""« Mes notes de lecture » et surlignages des fiches, reliés à Zotero dans les deux sens.

Dans la bibliothèque, le chercheur peut :
- surligner un passage d'une fiche de lecture (8 couleurs de Zotero) et y ajouter une note ;
- remplir, pour chaque article, « Ce qui me marque » et « À vérifier en lisant ».
Tout est enregistré dans data/notes_lecture.json (clé = DOI en minuscules) et recopié dans Zotero, dans UNE note
enfant de l'article intitulée « Mes notes de lecture (perso) » : les surlignages y apparaissent en couleur, avec la
note en dessous. Ce que le chercheur change dans cette note de Zotero (texte des rubriques, note d'un surlignage, couleur,
surlignage effacé) revient dans la bibliothèque.

Règle des deux sens (comme sync_lectures.py) : on compare chaque côté à l'état de la dernière synchronisation
(data/notes_lecture_etat.json). Seul ce qui a changé d'un côté est recopié de l'autre ; si les deux ont changé,
la bibliothèque l'emporte. Rien n'est jamais supprimé dans Zotero : s'il supprime la note dans Zotero, elle
est recréée seulement à son prochain changement dans la bibliothèque.
Écriture par l'API web de Zotero (clé dans le coffre Windows), lecture de la note par l'API (toujours à jour).
Sans Zotero relié (zotero_actif), tout reste dans la bibliothèque seule.
Ne jamais écrire dans ce fichier ni dans cette note à la place du chercheur.

Usage : py scripts/notes_lecture.py          (synchronise tout)
        py scripts/notes_lecture.py --test   (montre ce qui serait fait)
"""
import datetime as dt
import html as _html
import json
import pathlib
import re
import sys
import threading
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from commun import DATA, ZOTERO_ACTIF, _requete_zotero, nettoyer_doi  # noqa: E402

F_NOTES = DATA / "notes_lecture.json"
F_ETAT = DATA / "notes_lecture_etat.json"
VERROU = threading.Lock()
TITRE = "Mes notes de lecture (perso)"
RUBRIQUES = (("marque", "Ce qui me marque"), ("verifier", "À vérifier en lisant"))
TITRE_SURL = "Mes surlignages dans la fiche"
COULEURS = {"#ffd400", "#ff6666", "#5fb236", "#2ea8e5", "#a28ae5", "#e56eee", "#f19837", "#aaaaaa"}
# Mots qui feraient prendre cette note pour une note de l'agent (zotero_api.py la mettrait à la corbeille)
PROTEGES = ("Référence APA", "Pourquoi le lire", "Version de la fiche", "Question(s) de recherche")


def _maintenant():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _t(m):
    try:
        return dt.datetime.fromisoformat(str(m).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _lire(f, defaut):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return defaut


def _ecrire(f, d):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def _api(*a, **k):
    import sync_lectures
    return sync_lectures._api(*a, **k)


# ---------- Validation de ce qu'envoie la page --------------------------------------------------------
def _txt(v, n):
    return str(v or "").replace("\r\n", "\n")[:n]


def valider(e):
    sortie = {c: _txt(e.get(c), 20000).strip() for c, _ in RUBRIQUES}
    surl = []
    for s in (e.get("surlignages") or [])[:500]:
        if not isinstance(s, dict) or not str(s.get("texte") or "").strip():
            continue
        coul = str(s.get("couleur") or "").lower()
        surl.append({"id": re.sub(r"[^\w-]", "", str(s.get("id") or ""))[:24] or "s" + uuid.uuid4().hex[:10],
                     "texte": re.sub(r"\s+", " ", _txt(s.get("texte"), 5000)).strip(), "avant": _txt(s.get("avant"), 80),
                     "apres": _txt(s.get("apres"), 80), "couleur": coul if coul in COULEURS else "#ffd400",
                     "commentaire": _txt(s.get("commentaire"), 20000).strip(), "rang": int(s.get("rang") or 0)})
    sortie["surlignages"] = surl
    sortie["titre"] = _txt(e.get("titre"), 400)
    sortie["maj"] = _txt(e.get("maj"), 40) or _maintenant()
    return sortie


def _lignes(s):
    return "\n".join(l.strip() for l in str(s or "").replace("\xa0", " ").splitlines() if l.strip())


def _un(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\xa0", " ")).strip()


def contenu(e):
    """Ce qui est comparé entre les deux côtés (sans les identifiants ni le contexte)."""
    e = e or {}
    return {"marque": _lignes(e.get("marque")), "verifier": _lignes(e.get("verifier")),
            "surlignages": [[_un(s.get("texte")), s.get("couleur") or "#ffd400", _lignes(s.get("commentaire"))]
                            for s in e.get("surlignages", [])]}


def vide(c):
    return not (c["marque"] or c["verifier"] or c["surlignages"])


# ---------- Note Zotero : écrire et relire ---------------------------------------------------------------
def _proteger(s):
    h = _html.escape(s, quote=False)
    for m in PROTEGES:
        h = h.replace(_html.escape(m, quote=False), _html.escape(m, quote=False).replace(" ", "&nbsp;"))
    return h


def _paras(texte):
    lignes = [l for l in texte.splitlines() if l.strip()]
    return "".join(f"<p>{_proteger(l)}</p>" for l in lignes) or "<p></p>"


def vers_html(e):
    h = [f"<h1>{TITRE}</h1>",
         "<p><em>Relié à ma bibliothèque de thèse : je peux écrire ici ou dans la bibliothèque.</em></p>"]
    for cle, titre in RUBRIQUES:
        h.append(f"<h2>{titre}</h2>" + _paras(e.get(cle) or ""))
    h.append(f"<h2>{TITRE_SURL}</h2>")
    for s in e.get("surlignages", []):
        h.append(f'<blockquote><p><span style="background-color: {s["couleur"]}80">{_proteger(s["texte"])}</span></p>'
                 "</blockquote>")
        if s.get("commentaire"):
            h.append("".join(f"<p>✎ {_proteger(l)}</p>" if i == 0 else f"<p>{_proteger(l)}</p>"
                             for i, l in enumerate(l for l in s["commentaire"].splitlines() if l.strip())))
    return '<div data-schema-version="9">' + "".join(h) + "</div>"


def _texte(fragment):
    t = re.sub(r"<br\s*/?>", "\n", fragment)
    t = re.sub(r"</(p|div|li|h\d)>\s*", "\n", t)
    t = _html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ")
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())


def _couleur(fragment):
    m = re.search(r"background-color:\s*(#[0-9a-fA-F]{6})", fragment)
    if m:
        return m.group(1).lower()
    m = re.search(r"background-color:\s*rgba?\((\d+),\s*(\d+),\s*(\d+)", fragment)
    if m:
        return "#" + "".join(f"{int(x):02x}" for x in m.groups())
    return "#ffd400"


def depuis_html(h):
    """Relit la note de Zotero (éventuellement retouchée dans l'éditeur de Zotero)."""
    parts = re.split(r"<h2[^>]*>(.*?)</h2>", h or "", flags=re.S)
    sortie = {"marque": "", "verifier": "", "surlignages": []}
    noms = {titre: cle for cle, titre in RUBRIQUES}
    for i in range(1, len(parts) - 1, 2):
        nom = _texte(parts[i]).strip()
        corps = parts[i + 1]
        if nom in noms:
            sortie[noms[nom]] = _texte(corps)
        elif nom == TITRE_SURL:
            for m in re.finditer(r"<blockquote[^>]*>(.*?)</blockquote>((?:(?!<blockquote).)*)", corps, re.S):
                texte = _texte(m.group(1)).replace("\n", " ").strip()
                if not texte:
                    continue
                comm = _texte(m.group(2))
                comm = re.sub(r"^\s*✎\s*", "", comm)
                sortie["surlignages"].append([texte, _couleur(m.group(1)), comm.strip()])
    return sortie


def note_zotero_par_doi():
    """DOI -> clé de la note « Mes notes de lecture (perso) » trouvée dans la base Zotero du PC."""
    lignes = _requete_zotero(f"""SELECT i.key, (SELECT lower(v.value) FROM itemData d JOIN fields f USING(fieldID)
        JOIN itemDataValues v USING(valueID) WHERE d.itemID=n.parentItemID AND f.fieldName='DOI')
        FROM itemNotes n JOIN items i USING(itemID) WHERE n.title='{TITRE}'
        AND i.itemID NOT IN (SELECT itemID FROM deletedItems) ORDER BY i.dateAdded""")
    sortie = {}
    for cle, doi in lignes:
        d = nettoyer_doi(doi or "")
        if d and d not in sortie:
            sortie[d] = cle
    return sortie


def parent_zotero(doi):
    """L'article où accrocher la note : de préférence celui qui porte la fiche de lecture."""
    d = doi.replace("'", "")
    lignes = _requete_zotero(f"""SELECT i.key, (SELECT count(*) FROM itemNotes n WHERE n.parentItemID=i.itemID
        AND n.note LIKE '%Version de la fiche%') AS fiche FROM items i JOIN itemData dd USING(itemID)
        JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
        WHERE f.fieldName='DOI' AND lower(v.value) LIKE '%{d}' AND i.itemID NOT IN (SELECT itemID FROM deletedItems)
        ORDER BY fiche DESC, i.dateAdded""")
    return lignes[0][0] if lignes else None


def _lire_note(cle):
    r = _api("GET", f"/items/{cle}")
    if r.status_code == 200 and not r.json()["data"].get("deleted"):
        return r.json()
    return None if r.status_code in (200, 404) else False  # False : Zotero injoignable


def _ecrire_note(cle, e, doi):
    """Écrit la note (la crée si besoin). Renvoie la clé, ou None si l'envoi a échoué."""
    h = vers_html(e)
    if cle:
        it = _lire_note(cle)
        if it:
            p = _api("PATCH", f"/items/{cle}", json={"note": h},
                     headers={"If-Unmodified-Since-Version": str(it["version"])})
            return cle if p.status_code == 204 else None
        if it is False:
            return None
    parent = parent_zotero(doi)
    if not parent:
        return None
    r = _api("POST", "/items", json=[{"itemType": "note", "parentItem": parent, "note": h, "tags": []}])
    ok = (r.json().get("successful") or {}).get("0") if r.status_code == 200 else None
    return ok["key"] if ok else None


# ---------- Synchronisation ------------------------------------------------------------------------------
def _reprendre(local, z, maintenant):
    """Applique à l'entrée locale ce qui a été changé dans Zotero (garde les identifiants et le contexte)."""
    anciens = list(local.get("surlignages", []))
    surl = []
    for i, (texte, coul, comm) in enumerate(z["surlignages"]):
        m = next((s for s in anciens if s["texte"].strip() == texte), None) or \
            next((s for s in anciens if re.sub(r"\s+", " ", s["texte"]).strip() == re.sub(r"\s+", " ", texte)), None)
        if m:
            anciens.remove(m)
            surl.append({**m, "couleur": coul, "commentaire": comm})
        else:
            surl.append({"id": "s" + uuid.uuid4().hex[:10], "texte": texte, "avant": "", "apres": "",
                         "couleur": coul, "commentaire": comm, "rang": 0})
    return {**local, "marque": z["marque"], "verifier": z["verifier"], "surlignages": surl, "maj": maintenant}


def synchroniser(dois=None, test=False):
    bilan = {"vers_zotero": [], "vers_biblio": [], "echecs": []}
    if not ZOTERO_ACTIF:  # Zotero non relié : les notes restent dans la bibliothèque
        return bilan
    with VERROU:
        notes = _lire(F_NOTES, {})
        etat = _lire(F_ETAT, {})
    trouvees = note_zotero_par_doi()
    tous = set(notes) | set(etat) | set(trouvees)
    for doi in sorted(tous if dois is None else set(dois) & tous):
        if not doi.startswith("10."):
            continue  # fiche sans DOI : gardée seulement dans la bibliothèque
        loc = contenu(notes.get(doi))
        et = etat.get(doi) or {}
        cle = et.get("cle") or trouvees.get(doi)
        ancien = et.get("contenu") or contenu(None)
        z = None
        supprimee = bool(et.get("supprimee"))
        if cle:
            it = _lire_note(cle)
            if it is False:
                bilan["echecs"].append(doi)
                continue
            if it:
                z = depuis_html(it["data"]["note"])
            elif cle == et.get("cle"):
                cle, supprimee = None, True  # supprimée dans Zotero : recréée seulement au prochain changement
        if z is not None and z != ancien and loc == ancien:
            bilan["vers_biblio"].append(doi)
            if not test:
                with VERROU:
                    frais = _lire(F_NOTES, {})
                    if contenu(frais.get(doi)) == loc:
                        frais[doi] = _reprendre(frais.get(doi) or {"titre": ""}, z, _maintenant())
                        _ecrire(F_NOTES, frais)
                    etat[doi] = {"cle": cle, "contenu": z}
            continue
        if loc != ancien or (z is not None and z != loc) or (z is None and cle is None and not vide(loc)
                                                             and not supprimee):
            if vide(loc) and cle is None:
                etat[doi] = {"cle": None, "contenu": loc}
                continue
            bilan["vers_zotero"].append(doi)
            if not test:
                k = _ecrire_note(cle, notes.get(doi) or {}, doi)
                if k:
                    etat[doi] = {"cle": k, "contenu": loc}
                else:
                    bilan["echecs"].append(doi)
        elif z is not None:
            etat[doi] = {"cle": cle, "contenu": z}
        elif supprimee:
            etat[doi] = {"cle": None, "contenu": loc, "supprimee": True}
    if not test:
        with VERROU:
            ancien_etat = _lire(F_ETAT, {})
            ancien_etat.update(etat)
            _ecrire(F_ETAT, ancien_etat)
    return bilan


# ---------- Pour le serveur ------------------------------------------------------------------------------
def tout():
    return _lire(F_NOTES, {})


def enregistrer(doi, entree):
    """Enregistre l'entrée d'un article envoyée par la page (la plus récente l'emporte)."""
    brut = str(doi or "").strip().lower()
    doi = ("fiche:" + re.sub(r"[^\w.-]", "", brut[6:])[:120]) if brut.startswith("fiche:") else (nettoyer_doi(brut) or "")
    if not doi or doi == "fiche:":
        raise ValueError("DOI manquant")
    e = valider(entree)
    with VERROU:
        notes = _lire(F_NOTES, {})
        a = notes.get(doi)
        if a is None or _t(e["maj"]) >= _t(a.get("maj")):
            notes[doi] = e
            _ecrire(F_NOTES, notes)
        return doi, notes[doi]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    b = synchroniser(test="--test" in sys.argv)
    print(("ESSAI : rien n'a été changé\n" if "--test" in sys.argv else "") +
          f"Bibliothèque → Zotero : {len(b['vers_zotero'])} note(s) ; Zotero → bibliothèque : {len(b['vers_biblio'])} ; "
          f"échecs : {len(b['echecs'])}")
