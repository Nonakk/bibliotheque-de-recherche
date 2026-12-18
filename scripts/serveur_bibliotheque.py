"""Petit serveur local pour « Recherche dans ma bibliothèque.html ».

Il permet à la page d'ouvrir les PDF dans sa liseuse intégrée (et donc de les traduire d'un clic droit).
- N'écoute que sur cet ordinateur (127.0.0.1) : personne d'autre ne peut s'y connecter.
- Ne sert QUE la page, les bibliothèques de scripts/vendor et les PDF du dossier articles/
  (jamais config.json, les clés ou les données).
- Seules écritures possibles, et seulement depuis la page elle-même (les autres sites sont refusés) :
  le suivi de lecture (« Lu », « Mes 3 lignes ») dans data/mes_lectures.json, et les décisions sur les
  articles de la veille (« Ajouter à ma bibliothèque », « Écarter ») dans data/veille_registre.json, et les
  surlignages et notes de la liseuse (data/annotations_liseuse.json, puis Zotero par son API s'il est relié).
- S'il ne peut pas démarrer (port déjà pris par autre chose, erreur), il affiche un message à l'écran.
- S'arrête tout seul après 3 heures sans utilisation.
Lancement : double-clic sur « Ouvrir ma bibliothèque.bat » (ou py scripts/serveur_bibliotheque.py).
"""
import datetime as dt
import http.server
import json
import pathlib
import socket
import sys
import threading
import time
import urllib.parse
import webbrowser

RACINE = pathlib.Path(__file__).resolve().parent.parent
PAGE = "Recherche dans ma bibliothèque.html"
PORT = 8777
INACTIVITE_MAX = 3 * 3600
URL = f"http://127.0.0.1:{PORT}/" + urllib.parse.quote(PAGE)
dernier = [time.time()]
LECTURES = RACINE / "data" / "mes_lectures.json"
try:  # synchronisation avec le marqueur « Lu » de Zotero (scripts/sync_lectures.py)
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import sync_lectures as SYNC
    VERROU = SYNC.VERROU  # un seul verrou pour la page et la synchronisation
except Exception:
    SYNC = None
    VERROU = threading.Lock()
try:  # veille propre à chaque espace secondaire, réglée depuis la page (scripts/veille_espace.py)
    import veille_espace as VE
except Exception:
    VE = None
try:  # bibliothèque annexe de la veille (scripts/veille_registre.py)
    import veille_registre as VEILLE
except Exception:
    VEILLE = None

try:  # ajout d'un article depuis la page (scripts/ajout_article.py)
    import ajout_article as AJOUT
except Exception:
    AJOUT = None
try:  # surlignages et notes de la liseuse, reliés à Zotero (scripts/annotations_liseuse.py)
    import annotations_liseuse as ANNOT
except Exception:
    ANNOT = None
try:
    import notes_lecture as NL  # « Mes notes de lecture » et surlignages des fiches, reliés à Zotero
except Exception:
    NL = None
NL_DERNIERE = [0.0]

def autorise(chemin: pathlib.Path) -> bool:
    try:
        rel = chemin.resolve().relative_to(RACINE)
    except ValueError:
        return False
    parties = rel.parts
    if rel.as_posix() == PAGE:
        return True
    if parties[:2] == ("scripts", "vendor") and rel.suffix == ".js":
        return True
    if len(parties) == 2 and parties[0] == "Tableaux de synthèse" and rel.suffix.lower() == ".xlsx":
        return True  # le classeur de synthèse (bouton « Ouvrir dans Excel » de l'onglet Tableaux)
    return bool(parties) and parties[0] == "articles" and rel.suffix.lower() == ".pdf"


def _instant(m):
    """Heure « maj » -> secondes (avec ou sans fuseau : sans fuseau = heure de l'ordinateur)."""
    try:
        d = dt.datetime.fromisoformat(str(m).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.astimezone()).timestamp()
    except Exception:
        return 0.0


class Gestionnaire(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(RACINE), **k)

    # --- Suivi de lecture : seul fichier que la page peut écrire (data/mes_lectures.json) ---
    def _origine_ok(self):
        # Refuse toute demande venant d'un autre site (seule la page servie ici peut écrire)
        o = self.headers.get("Origin")
        return o in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")

    def _hote_ok(self):
        # Contre le « DNS rebinding » : seule l'adresse de cet ordinateur est acceptée
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def _json(self, code, corps):
        b = corps.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if not self._hote_ok():
            return self.send_error(403)
        if self.path.split("?")[0] == "/api/veille_config":
            dernier[0] = time.time()
            return self._json(200, json.dumps(VE.reglages() if VE else {}, ensure_ascii=False))
        esp_q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("espace", [""])[0]
        if self.path.split("?")[0] == "/api/veille" and VE and esp_q in VE.espaces_secondaires():
            dernier[0] = time.time()
            return self._json(200, json.dumps(VE.registre(esp_q), ensure_ascii=False))
        if self.path.split("?")[0] == "/api/veille":
            dernier[0] = time.time()
            f = RACINE / "data" / "veille_registre.json"
            return self._json(200, f.read_text(encoding="utf-8") if f.exists() else "{}")
        if self.path.split("?")[0] in ("/api/annotations", "/api/notes"):
            dernier[0] = time.time()
            if not ANNOT:
                return self.send_error(503)
            if self.path.startswith("/api/notes"):
                return self._json(200, json.dumps(ANNOT.notes_bibliotheque(), ensure_ascii=False))
            rel = self._pdf(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("pdf", [""])[0])
            if not rel:
                return self.send_error(400)
            threading.Thread(target=ANNOT.renvoyer_en_attente, daemon=True).start()
            return self._json(200, json.dumps(ANNOT.pour_la_page(rel), ensure_ascii=False))
        if self.path.split("?")[0] == "/api/notes_lecture":
            dernier[0] = time.time()
            if not NL:
                return self.send_error(503)
            doi = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("doi", [""])[0].lower()
            if doi:  # à l'ouverture d'une fiche : on relit d'abord la note de Zotero
                try:
                    NL.synchroniser([doi])
                except Exception:
                    pass
                return self._json(200, json.dumps(NL.tout().get(doi) or {}, ensure_ascii=False))
            if time.time() - NL_DERNIERE[0] > 120:
                NL_DERNIERE[0] = time.time()
                threading.Thread(target=lambda: NL.synchroniser(), daemon=True).start()
            return self._json(200, json.dumps(NL.tout(), ensure_ascii=False))
        if self.path.split("?")[0] == "/api/ajout":
            dernier[0] = time.time()
            if not AJOUT:
                return self.send_error(503)
            return self._json(200, json.dumps(AJOUT.etat(), ensure_ascii=False))
        if self.path.split("?")[0] == "/api/lectures":
            dernier[0] = time.time()
            if SYNC:  # récupère d'abord les articles marqués « Lu » dans Zotero
                try:
                    SYNC.synchroniser()
                except Exception:
                    pass  # Zotero injoignable : on sert ce qu'on a
            return self._json(200, LECTURES.read_text(encoding="utf-8") if LECTURES.exists() else "{}")
        return super().do_GET()

    def do_POST(self):
        dernier[0] = time.time()
        if self.path not in ("/api/lectures", "/api/veille", "/api/veille_config", "/api/annotations", "/api/notes", "/api/ajout",
                             "/api/notes_lecture") \
                or not self._origine_ok() or not self._hote_ok():
            return self.send_error(403)
        if self.path == "/api/veille":
            return self._veille()
        if self.path == "/api/veille_config":
            return self._veille_config()
        if self.path == "/api/ajout":
            return self._ajout()
        if self.path == "/api/notes_lecture":
            return self._notes_lecture()
        if self.path in ("/api/annotations", "/api/notes"):
            return self._annotations()
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.send_error(400)
        if not 0 < n < 2_000_000:
            return self.send_error(413)
        try:
            donnees = json.loads(self.rfile.read(n).decode("utf-8"))
            assert isinstance(donnees, dict)
        except Exception:
            return self.send_error(400)
        with VERROU:
            # Fusion article par article (la plus récente l'emporte) : la page ne peut pas effacer
            # ce que Zotero a ajouté pendant qu'elle était ouverte
            try:
                actuel = json.loads(LECTURES.read_text(encoding="utf-8")) if LECTURES.exists() else {}
            except Exception:
                actuel = {}
            for cle, e in donnees.items():
                if not isinstance(e, dict):
                    continue
                a = actuel.get(cle)
                if a is None or _instant(e.get("maj")) >= _instant(a.get("maj")):
                    if a and a.get("notes") and "notes" not in e:
                        e = {**e, "notes": a["notes"]}  # « Mes 3 lignes » ne se perdent jamais
                    actuel[cle] = e
                elif e.get("notes") and e.get("notes") != a.get("notes") and not a.get("notes"):
                    actuel[cle] = {**a, "notes": e["notes"]}
            tmp = LECTURES.with_suffix(".tmp")
            tmp.write_text(json.dumps(actuel, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(LECTURES)
        if SYNC:  # puis pose ou retire le marqueur « Lu » dans Zotero, en arrière-plan
            threading.Thread(target=lambda: SYNC.synchroniser(), daemon=True).start()
        return self._json(200, '{"ok": true}')

    def _pdf(self, brut):
        """Chemin relatif d'un PDF de articles/ envoyé par la page (sinon None)."""
        brut = urllib.parse.unquote(str(brut)).lstrip("/")
        chemin = (RACINE / brut)
        if not brut or not autorise(chemin) or not brut.lower().startswith("articles/"):
            return None
        return chemin.resolve().relative_to(RACINE).as_posix()

    def _annotations(self):
        """Surlignage créé, modifié ou supprimé dans la liseuse ({pdf, action, annotation}), ou note ({pdf, html})."""
        if not ANNOT:
            return self.send_error(503)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            assert 0 < n < 2_000_000
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            rel = self._pdf(d["pdf"])
            assert rel
            if self.path == "/api/notes":
                res = ANNOT.creer_note(rel, str(d["html"]))
            else:
                assert d["action"] in ("creer", "modifier", "supprimer") and isinstance(d["annotation"], dict)
                res = ANNOT.ecrire(rel, d["action"], d["annotation"])
        except (KeyError, ValueError, AssertionError, json.JSONDecodeError, TypeError):
            return self.send_error(400)
        return self._json(200, json.dumps(res, ensure_ascii=False))

    def _notes_lecture(self):
        """« Mes notes de lecture » d'un article ({doi, entree}) : enregistrées, puis recopiées dans Zotero."""
        if not NL:
            return self.send_error(503)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            assert 0 < n < 2_000_000
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            assert isinstance(d.get("entree"), dict)
            doi, e = NL.enregistrer(str(d["doi"]), d["entree"])
        except (KeyError, ValueError, AssertionError, json.JSONDecodeError, TypeError):
            return self.send_error(400)
        threading.Thread(target=lambda: NL.synchroniser([doi]), daemon=True).start()
        return self._json(200, json.dumps({"ok": True, "entree": e}, ensure_ascii=False))

    def _ajout(self):
        """Ajout d'un article : {action: chercher, q} | {action: pdf, pdf (base64)} | {action: ajouter, notice, pdf?}."""
        if not AJOUT:
            return self.send_error(503)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            assert 0 < n < 90_000_000  # un PDF déposé (en base64) peut être gros
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            a = d["action"]
            if a == "chercher":
                return self._json(200, json.dumps(AJOUT.chercher(str(d["q"])[:500]), ensure_ascii=False))
            if a == "pdf":
                import base64
                return self._json(200, json.dumps(AJOUT.notice_du_pdf(base64.b64decode(d["pdf"])), ensure_ascii=False))
            if a == "ajouter":
                no = d["notice"]
                assert isinstance(no, dict) and (AJOUT.DOI_RE.fullmatch(str(no.get("doi", "")))
                                                  or (not no.get("doi") and str(no.get("titre", "")).strip() and d.get("pdf")))
                return self._json(200, json.dumps(AJOUT.ajouter(no, d.get("pdf")), ensure_ascii=False))
            raise ValueError(a)
        except (KeyError, ValueError, AssertionError, json.JSONDecodeError, TypeError):
            return self.send_error(400)

    def _veille(self):
        """Décision du chercheur sur un article de la veille : {cle, statut} (à intégrer, écarté, en veille)."""
        if not VEILLE:
            return self.send_error(503)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            assert 0 < n < 10_000
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            if VE and d.get("espace") in VE.espaces_secondaires():  # veille d'un autre espace : fichiers à part
                return self._json(200, json.dumps(VE.decider(d["espace"], str(d["cle"]), str(d["statut"])), ensure_ascii=False))
            e = VEILLE.decider(str(d["cle"]), str(d["statut"]))
        except (KeyError, ValueError, AssertionError, json.JSONDecodeError):
            return self.send_error(400)
        threading.Thread(target=VEILLE.apres_decision, args=(e["cle"],), daemon=True).start()
        return self._json(200, json.dumps(e, ensure_ascii=False))

    def _veille_config(self):
        """Réglages de la veille d'un espace : {espace, reglages} pour enregistrer, {espace, lancer: true} pour lancer."""
        if not VE:
            return self.send_error(503)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            assert 0 < n < 20_000
            d = json.loads(self.rfile.read(n).decode("utf-8"))
            esp = str(d["espace"])
            if d.get("reglages"):
                VE.enregistrer_reglages(esp, d["reglages"])
            if d.get("lancer"):
                nb = VE.lancer(esp, forcer=True)
                return self._json(200, json.dumps({"ajoutes": nb, "reglages": VE.reglages(esp)}, ensure_ascii=False))
            return self._json(200, json.dumps(VE.reglages(esp), ensure_ascii=False))
        except (KeyError, ValueError, AssertionError, json.JSONDecodeError):
            return self.send_error(400)

    def send_head(self):
        dernier[0] = time.time()
        if not self._hote_ok():
            self.send_error(403)
            return None
        chemin = pathlib.Path(self.translate_path(self.path))
        if self.path in ("/", "") or not autorise(chemin):
            if self.path in ("/", ""):
                self.send_response(302)
                self.send_header("Location", URL)
                self.end_headers()
                return None
            self.send_error(404, "Fichier non disponible")
            return None
        return super().send_head()

    def end_headers(self):
        # Jamais de copie en cache : après chaque mise à jour de la page, le navigateur prend la nouvelle version
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def log_message(self, *a):
        pass


def deja_lance() -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def surveiller(serveur):
    if "--permanent" in sys.argv:  # lancé au démarrage de la session : reste disponible
        return
    while True:
        time.sleep(60)
        if time.time() - dernier[0] > INACTIVITE_MAX:
            serveur.shutdown()
            return


if __name__ == "__main__":
    if deja_lance():
        webbrowser.open(URL)
        sys.exit(0)
    try:
        serveur = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Gestionnaire)
    except OSError as e:  # lancé par pyw (sans fenêtre) : on prévient le chercheur par une boîte de message
        msg = (f"La bibliothèque n'a pas pu démarrer (port {PORT} : {e}).\n\n"
               "Redémarrez l'ordinateur puis réessayez. Si le problème continue, montrez ce message à Claude.")
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "Ma bibliothèque", 0x10)
        except Exception:
            print(msg)
        sys.exit(1)
    threading.Thread(target=surveiller, args=(serveur,), daemon=True).start()

    def synchro_zotero():  # ajouts reliés à Zotero dans les deux sens (scripts/sync_ajouts_zotero.py), toutes les 10 min
        while True:
            try:
                import sync_ajouts_zotero
                sync_ajouts_zotero.synchroniser()
            except Exception:
                pass
            time.sleep(600)
    threading.Thread(target=synchro_zotero, daemon=True).start()

    def veilles_espaces():  # veille de chaque espace secondaire, quand elle est due (vérifié toutes les heures)
        while True:
            time.sleep(120)
            if VE:
                VE.veilles_dues()
            time.sleep(3480)
    threading.Thread(target=veilles_espaces, daemon=True).start()
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(URL)).start()
    serveur.serve_forever()
