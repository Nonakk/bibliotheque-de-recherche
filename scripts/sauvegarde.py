"""Sauvegarde automatique du dossier vers un dossier synchronisé dans le cloud (Google Drive, OneDrive, Dropbox,
Nextcloud…) ou un disque externe, au choix du chercheur (config.json « sauvegarde_dossier »).

Chaque jour (tâche planifiée créée à l'installation, lancée aussi au réveil de l'ordinateur s'il était éteint) :
1. copie miroir de tout le dossier vers « <dossier de sauvegarde>/Sauvegarde bibliotheque/<nom du dossier> »
   (Google Drive garde 30 jours dans sa corbeille ce qui disparaîtrait par erreur) ;
2. une fois par semaine, une archive datée (.zip) du travail irremplaçable (data, fiches, sorties, tableaux,
   scripts, CLAUDE.md…) dans « <dossier de sauvegarde>/Sauvegarde bibliotheque/Historique » ; on garde les 12 dernières.
Les clés secrètes ne sont pas dans le dossier (coffre Windows, scripts/cles.py) : rien de secret ne part sur Drive.
Si Google Drive n'est pas ouvert sur le PC, rien n'est copié et le problème est écrit dans
sorties/verifications/sauvegarde.md (et signalé par la veille mensuelle et par « fais le point »).

Usage : py scripts/sauvegarde.py          (sauvegarde)
        py scripts/sauvegarde.py --etat   (affiche seulement où en est la sauvegarde)
"""
import datetime as dt
import json
import pathlib
import subprocess
import sys
import zipfile

if sys.stdout:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

RACINE = pathlib.Path(__file__).resolve().parent.parent
ETAT_MD = RACINE / "sorties" / "verifications" / "sauvegarde.md"
ETAT_JSON = RACINE / "data" / "sauvegarde_etat.json"
NOM = CONFIG_NOM = "Sauvegarde bibliotheque"
GARDER_ZIP = 12
A_ARCHIVER = ["data", "sorties", "Tableaux de synthèse", "scripts", ".claude", "CLAUDE.md", "GUIDE.md",
              "config.json", "Mettre_a_jour.bat", "Ouvrir ma bibliothèque.bat", "Reparer l'installation.bat",
              "requirements.txt"]
EXCLURE_DOSSIERS = ["__pycache__", ".pytest_cache", ".git"]
EXCLURE_FICHIERS = ["*.tmp", "~$*", "*.pyc", "~WRL*"]


def mon_drive():
    """Le dossier de sauvegarde choisi par le chercheur (config.json « sauvegarde_dossier ») : un dossier synchronisé
    (Google Drive, OneDrive, Dropbox, Nextcloud…) ou un disque externe. Aucun dossier n'est deviné automatiquement."""
    try:
        cfg = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
        perso = cfg.get("sauvegarde_dossier")
        if perso and pathlib.Path(perso).exists():
            return pathlib.Path(perso)
    except Exception:
        pass
    return None


def charger_etat():
    try:
        return json.loads(ETAT_JSON.read_text(encoding="utf-8"))
    except Exception:
        return {}


def ecrire_etat(etat, message, ok):
    etat["dernier_essai"] = dt.datetime.now().isoformat(timespec="minutes")
    etat["dernier_resultat"] = "réussie" if ok else "ÉCHEC"
    etat["message"] = message
    if ok:
        etat["derniere_reussite"] = etat["dernier_essai"]
    ETAT_JSON.write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")
    ETAT_MD.parent.mkdir(parents=True, exist_ok=True)
    ETAT_MD.write_text(
        "# État de la sauvegarde Google Drive\n\n"
        f"- Dernier essai : {etat['dernier_essai']} — **{etat['dernier_resultat']}**\n"
        f"- Dernière sauvegarde réussie : {etat.get('derniere_reussite', 'jamais')}\n"
        f"- Dernière archive hebdomadaire : {etat.get('derniere_archive', 'aucune')}\n"
        f"- Détail : {message}\n", encoding="utf-8")


def archive(dest_hist, etat):
    der = etat.get("derniere_archive")
    if der and (dt.datetime.now() - dt.datetime.fromisoformat(der)).days < 7:
        return None
    dest_hist.mkdir(parents=True, exist_ok=True)
    nom = dest_hist / f"bibliotheque_{dt.date.today().isoformat()}.zip"
    tmp = nom.with_suffix(".partiel")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for el in A_ARCHIVER:
            p = RACINE / el
            fichiers = [p] if p.is_file() else (sorted(p.rglob("*")) if p.is_dir() else [])
            for f in fichiers:
                if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                    z.write(f, f.relative_to(RACINE).as_posix())
    tmp.replace(nom)
    for vieux in sorted(dest_hist.glob("bibliotheque_*.zip"))[:-GARDER_ZIP]:
        vieux.unlink()
    etat["derniere_archive"] = dt.datetime.now().isoformat(timespec="minutes")
    return nom


def main():
    etat = charger_etat()
    if "--etat" in sys.argv:
        print(ETAT_MD.read_text(encoding="utf-8") if ETAT_MD.exists() else "Aucune sauvegarde encore.")
        return 0
    try:  # d'abord, reprendre les « Lu » posés dans Zotero (pour qu'ils soient aussi sauvegardés)
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        import sync_lectures
        sync_lectures.synchroniser()
    except Exception:
        pass
    drive = mon_drive()
    if not drive:
        ecrire_etat(etat, "Dossier de sauvegarde introuvable (config.json « sauvegarde_dossier ») : le service de "
                          "synchronisation (Google Drive, OneDrive…) est peut-être fermé, ou le disque débranché.", False)
        print("ÉCHEC : dossier de sauvegarde introuvable.")
        return 1
    # Garde-fou : si le dossier source semble vidé par erreur, on ne recopie pas ce vide sur Drive
    # (config.json absent, ou dossier data/ vidé alors qu'une sauvegarde précédente existait)
    vide = not (RACINE / "config.json").exists() or not any((RACINE / "data").glob("*.json"))
    if vide or (etat.get("derniere_reussite") and not (RACINE / "data" / "pdf_index.json").exists()):
        ecrire_etat(etat, "Dossier source incomplet (config.json ou fiches manquants) : copie miroir annulée par sécurité.", False)
        print("ÉCHEC : dossier source incomplet, rien n'a été copié.")
        return 1
    try:  # un dossier de sauvegarde DANS le dossier sauvegardé se recopierait sans fin
        drive.resolve().relative_to(RACINE.resolve())
        ecrire_etat(etat, "Le dossier de sauvegarde est à l'intérieur de la bibliothèque : choisissez un dossier ailleurs.", False)
        print("ÉCHEC : dossier de sauvegarde à l'intérieur de la bibliothèque.")
        return 1
    except ValueError:
        pass
    base = drive / NOM
    dest = base / RACINE.name
    dest.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        cmd = ["robocopy", str(RACINE), str(dest), "/MIR", "/R:2", "/W:5", "/NP", "/NFL", "/NDL", "/NJH", "/XJ",
               "/XD", *EXCLURE_DOSSIERS, "/XF", *EXCLURE_FICHIERS]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="cp850", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        echec = r.returncode >= 8  # robocopy : 0 à 7 = réussite
    else:  # macOS / Linux : rsync (miroir), exclusions identiques
        cmd = ["rsync", "-a", "--delete", *[f"--exclude={x}" for x in EXCLURE_DOSSIERS + EXCLURE_FICHIERS],
               str(RACINE) + "/", str(dest) + "/"]
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        echec = r.returncode != 0
    if echec:
        ecrire_etat(etat, f"La copie vers {dest} a échoué (code {r.returncode}). "
                          + (r.stdout or "")[-400:].replace("\n", " "), False)
        print("ÉCHEC de la copie", r.returncode)
        return 1
    try:
        z = archive(base / "Historique", etat)
    except Exception as e:  # la copie miroir a réussi : on le dit, mais on signale l'archive
        ecrire_etat(etat, f"Copie faite dans {dest}, mais l'archive hebdomadaire a échoué : {e}", False)
        return 1
    ecrire_etat(etat, f"Copie miroir dans {dest}" + (f" ; archive {z.name}" if z else ""), True)
    print("Sauvegarde réussie :", dest, ("+ " + z.name) if z else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
