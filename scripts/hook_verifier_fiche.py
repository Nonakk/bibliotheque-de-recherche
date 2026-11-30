"""Contrôle automatique (hook Claude Code) : chaque fois que Claude écrit ou modifie une fiche de
sorties/fiches/, verifier_fiches.py est lancé sur cette fiche. Si un nombre de la fiche est absent du texte
intégral, Claude en est averti tout de suite (code de sortie 2) et doit corriger ou expliquer.
Réglé dans .claude/settings.json (PostToolUse, Write|Edit). Ne bloque rien d'autre.
"""
import json
import pathlib
import subprocess
import sys

RACINE = pathlib.Path(__file__).resolve().parent.parent
sys.stderr.reconfigure(encoding="utf-8")
try:
    entree = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
except Exception:
    sys.exit(0)
chemin = (entree.get("tool_input") or {}).get("file_path") or ""
p = pathlib.Path(chemin)
try:
    rel = p.resolve().relative_to(RACINE)
except (ValueError, OSError):
    sys.exit(0)
if rel.parts[:2] != ("sorties", "fiches") or p.suffix != ".md" or not p.exists():
    sys.exit(0)
r = subprocess.run([sys.executable, str(RACINE / "scripts" / "verifier_fiches.py"), str(p)], cwd=RACINE,
                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                   env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
sortie = r.stdout.strip()
if "**0 fiche(s) à revoir" in sortie:
    sys.exit(0)
ligne = next((l for l in sortie.splitlines() if l.startswith(f"| {p.stem} |")), sortie[:400])
sys.stderr.write(
    f"Contrôle de fiabilité de {p.name} : des nombres sont absents du texte intégral.\n{ligne}\n"
    "Règle du projet : reprendre la valeur exacte du texte, ou écrire dans la fiche pourquoi elle diffère "
    "(arrondi volontaire, coquille des auteurs, signe moins perdu dans le PDF). "
    "Si c'est déjà expliqué dans la fiche, ignorer ce message.\n")
sys.exit(2)
