"""Réglages imposés à Zotero : pas de marqueurs automatiques (mots-clés des revues).

Les revues joignent des centaines de mots-clés (Well-being, Mental health…) que Zotero ajoute comme marqueurs
« automatiques » : ils noient les marqueurs utiles (Lu, Wishlist, Thème, Design, étoiles). Ce script :
- empêche Zotero d'en ajouter aux nouveaux documents ;
- les masque dans la liste des marqueurs.
Rien n'est supprimé : les mots-clés restent consultables par la recherche.

Il écrit ces deux réglages dans le fichier user.js du profil Zotero, que Zotero relit à chaque démarrage
(les réglages s'appliquent donc toujours, même si on les change à la main). Redémarrer Zotero ensuite.
Lancement : py scripts/zotero_reglages.py (aussi lancé par l'installation).
"""
import os
import pathlib
import sys

REGLAGES = {
    "extensions.zotero.automaticTags": "false",
    "extensions.zotero.tagSelector.displayAutomatic": "false",
}


def profils():
    maison = pathlib.Path.home()
    if sys.platform.startswith("win"):
        base = pathlib.Path(os.environ.get("APPDATA", maison / "AppData" / "Roaming")) / "Zotero" / "Zotero"
    elif sys.platform == "darwin":
        base = maison / "Library" / "Application Support" / "Zotero"
    else:
        base = maison / ".zotero" / "zotero"
    return sorted(p for p in (base / "Profiles").glob("*") if p.is_dir()) if (base / "Profiles").exists() else []


def appliquer(profil: pathlib.Path):
    f = profil / "user.js"
    lignes = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    lignes = [l for l in lignes if not any(f'"{k}"' in l for k in REGLAGES)]
    lignes += [f'user_pref("{k}", {v});' for k, v in REGLAGES.items()]
    f.write_text("\n".join(lignes) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ps = profils()
    if not ps:
        print("Profil Zotero introuvable : Zotero est-il installé et a-t-il été ouvert une fois ?")
        sys.exit(0)
    for p in ps:
        appliquer(p)
        print(f"✓ Marqueurs automatiques désactivés et masqués ({p.name}). Redémarrez Zotero.")
