"""Clés secrètes (OpenAlex, Zotero) rangées dans le coffre du système, jamais en clair dans config.json.

- Windows : Gestionnaire d'identification (advapi32, fourni avec Windows, rien à installer).
- macOS / Linux : trousseau du système via le module « keyring » s'il est installé ; sinon un fichier
  ~/.config/bibliotheque-de-recherche/cles.json lisible par l'utilisateur seul (droits 600).

C'est le CHERCHEUR qui colle ses clés, jamais Claude :
    py scripts/cles.py enregistrer openalex_api_key     (Windows)
    python3 scripts/cles.py enregistrer zotero_api_key  (macOS / Linux)
La clé est demandée sans s'afficher à l'écran. Pour vérifier : py scripts/cles.py etat
"""
import getpass
import json
import os
import pathlib
import sys

PREFIXE = "Bibliotheque-recherche/"
CLES = ("openalex_api_key", "zotero_api_key")
_FICHIER = pathlib.Path.home() / ".config" / "bibliotheque-de-recherche" / "cles.json"

if sys.platform == "win32":
    import ctypes
    import ctypes.wintypes as wt

    class CREDENTIAL(ctypes.Structure):
        _fields_ = [("Flags", wt.DWORD), ("Type", wt.DWORD), ("TargetName", wt.LPWSTR),
                    ("Comment", wt.LPWSTR), ("LastWritten", wt.FILETIME),
                    ("CredentialBlobSize", wt.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wt.DWORD), ("AttributeCount", wt.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wt.LPWSTR), ("UserName", wt.LPWSTR)]

    _a = ctypes.WinDLL("advapi32", use_last_error=True)
    _a.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
    _a.CredReadW.restype = wt.BOOL
    _a.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wt.DWORD]
    _a.CredWriteW.restype = wt.BOOL
    _a.CredFree.argtypes = [ctypes.c_void_p]

    def _lire(nom):
        p = ctypes.POINTER(CREDENTIAL)()
        if not _a.CredReadW(PREFIXE + nom, 1, 0, ctypes.byref(p)):
            return ""
        try:
            c = p.contents
            return ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize).decode("utf-8")
        finally:
            _a.CredFree(p)

    def _ecrire(nom, valeur):
        octets = valeur.encode("utf-8")
        tampon = (ctypes.c_ubyte * len(octets)).from_buffer_copy(octets)
        c = CREDENTIAL(Type=1, TargetName=PREFIXE + nom, CredentialBlobSize=len(octets),
                       CredentialBlob=ctypes.cast(tampon, ctypes.POINTER(ctypes.c_ubyte)), Persist=2,
                       UserName="bibliotheque")
        if not _a.CredWriteW(ctypes.byref(c), 0):
            raise ctypes.WinError(ctypes.get_last_error())
else:
    try:
        import keyring

        def _lire(nom):
            return keyring.get_password("bibliotheque-de-recherche", nom) or ""

        def _ecrire(nom, valeur):
            keyring.set_password("bibliotheque-de-recherche", nom, valeur)
    except ImportError:
        def _lire(nom):
            try:
                return json.loads(_FICHIER.read_text(encoding="utf-8")).get(nom, "")
            except Exception:
                return ""

        def _ecrire(nom, valeur):
            _FICHIER.parent.mkdir(parents=True, exist_ok=True)
            d = {}
            if _FICHIER.exists():
                d = json.loads(_FICHIER.read_text(encoding="utf-8"))
            d[nom] = valeur
            _FICHIER.write_text(json.dumps(d), encoding="utf-8")
            os.chmod(_FICHIER, 0o600)


def lire(nom: str) -> str:
    try:
        return _lire(nom)
    except Exception:
        return ""


def ecrire(nom: str, valeur: str) -> None:
    _ecrire(nom, valeur)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["enregistrer"] and len(a) == 2 and a[1] in CLES:
        v = getpass.getpass(f"Collez votre {a[1]} puis Entrée (rien ne s'affiche, c'est normal) : ").strip()
        if not v:
            sys.exit("Rien n'a été collé : clé non enregistrée.")
        ecrire(a[1], v)
        print("Clé enregistrée dans le coffre du système." if lire(a[1]) == v else "ÉCHEC : la clé n'a pas pu être relue.")
    elif a[:1] == ["etat"]:
        for n in CLES:
            print(f"{n} : {'présente' if lire(n) else 'absente'}")
    else:
        print(__doc__)
