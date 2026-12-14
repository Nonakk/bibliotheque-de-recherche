"""Construit le classeur « Synthèse des preuves et échelles » (dossier « Tableaux de synthèse »).
Sources : data/synthese_preuves.json (liens testés, issus des fiches, avec leur niveau de preuve),
data/catalogue_echelles.json, data/hypotheses_preuves.json (hypothèses du projet ↔ fiches),
sorties/syntheses/hypotheses_preuves.md (manques) et les lignes « Population » des fiches (couverture des publics).
Pour mettre à jour : compléter ces deux fichiers à partir des nouvelles fiches, puis relancer.
Usage : py scripts/synthese_excel.py
"""
import collections
import json
import pathlib
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from commun import CONFIG, DATA, RACINE, SORTIES
from commun import lire_json  # noqa: E402

DEST = RACINE / "Tableaux de synthèse" / "Synthese_preuves_et_echelles.xlsx"
DEST.parent.mkdir(exist_ok=True)
preuves = lire_json("synthese_preuves.json", [])
echelles = lire_json("catalogue_echelles.json", [])
f_hyp = DATA / "hypotheses_preuves.json"
hypotheses = json.loads(f_hyp.read_text(encoding="utf-8")) if f_hyp.exists() else []
BLEU = PatternFill("solid", fgColor="1F4E79")
# Une couleur douce par « bloc » de résultats, dans l'ordre où les blocs apparaissent
_PASTELS = ["FCE4D6", "E2EFDA", "DDEBF7", "FFF2CC", "EDE7F6", "E7E6E6", "F8CBAD", "D9D9D9", "D0E8F2", "F4E1F0"]
COULEURS = {}
for _p in preuves:
    COULEURS.setdefault(_p.get("bloc", ""), _PASTELS[len(COULEURS) % len(_PASTELS)])

wb = Workbook()
wb.remove(wb.active)


def feuille(nom, entetes, lignes, largeurs, couleur_par=None):
    ws = wb.create_sheet(nom)
    ws.append(entetes)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = BLEU
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for l in lignes:
        ws.append(["\n".join(map(str, x)) if isinstance(x, (list, tuple)) else x for x in l])
        if couleur_par is not None and l[couleur_par] in COULEURS:
            for c in ws[ws.max_row]:
                c.fill = PatternFill("solid", fgColor=COULEURS[l[couleur_par]])
    for i, w in enumerate(largeurs, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


feuille("Synthèse des preuves",
        ["Bloc", "Prédicteur / processus", "Résultat", "Effet (tel que rapporté)", "Design", "Population",
         "Public isolé ou vulnérable ?", "Niveau de preuve", "Fiche source",
         "Titre clair", "Ce que ça veut dire", "Précisions (tirées de l'article)", "Extrait du PDF", "Page du PDF"],
        [[p["bloc"], p["predicteur"], p["resultat"], p["effet"], p["design"], p["population"], p["public_isole"],
          p.get("niveau_preuve", ""), p["source"], p.get("titre_clair", ""), p.get("interpretation", ""),
          p.get("precisions", ""), p.get("extrait", ""), p.get("extrait_page", "")] for p in preuves],
        [20, 34, 30, 42, 30, 36, 18, 30, 34, 40, 50, 60, 60, 10], couleur_par=0)

# Carte des manques : ce que le corpus couvre et ne couvre pas
par_bloc = collections.defaultdict(list)
for p in preuves:
    par_bloc[p["bloc"]].append(p)
lignes = []
for bloc, ps in par_bloc.items():
    long = sum(1 for p in ps if "ongitudinal" in p["design"] or "expériment" in p["design"].lower())
    isol = sum(1 for p in ps if not p["public_isole"].startswith("Non"))
    eleve = sum(1 for p in ps if p.get("niveau_preuve", "").startswith("Élevé"))
    lignes.append([bloc, len(ps), len({p["source"] for p in ps}), long, isol, eleve])
feuille("Carte des manques",
        ["Bloc", "Nb de résultats", "Nb d'articles", "Dont longitudinaux / expérimentaux",
         "Dont publics isolés ou vulnérables", "Dont niveau de preuve élevé"],
        lignes, [30, 14, 14, 22, 24, 22])
ws = wb["Carte des manques"]
ws.append([])
f_md = SORTIES / "syntheses" / "hypotheses_preuves.md"
manques = []
if f_md.exists():
    bloc_md = f_md.read_text(encoding="utf-8").split("## Les manques qui justifient le projet", 1)
    if len(bloc_md) > 1:
        manques = [re.sub(r"\*\*", "", l[2:]).strip() for l in bloc_md[1].split("\n## ")[0].splitlines() if l.startswith("- ")]
ws.append(["LES MANQUES QUI JUSTIFIENT LA THÈSE (d'après sorties/syntheses/hypotheses_preuves.md, tiré des fiches)"])
ws.cell(ws.max_row, 1).font = Font(bold=True)
for t in manques or ["(lancer la synthèse hypothèses ↔ preuves pour remplir cette partie)"]:
    ws.append(["• " + t])
    ws.cell(ws.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")
ws.column_dimensions["A"].width = 30

feuille("Catalogue des échelles",
        ["Construit", "Échelle", "Dans ton projet ?", "Nb d'items", "Temps de passation", "Validation française",
         "Droits d'usage", "Adaptation aux publics étudiés", "Référence originale (DOI)",
         "Version française (détail)", "Items / format", "Fidélité observée dans le corpus", "Utilisée dans (fiches)",
         "Remarques pour tes publics", "Statut de vérification", "Sources de vérification"],
        [[e.get("construit"), e.get("echelle"), e.get("dans_projet"), e.get("nb_items", "à rechercher"),
          e.get("temps_passation", ""), e.get("version_fr_validee", "à rechercher"), e.get("droits_usage", "à vérifier"),
          e.get("adaptation_publics_fragiles", ""), e.get("reference"), e.get("version_fr"), e.get("items"),
          e.get("fidelite_observee"), e.get("utilisee_dans"), e.get("remarque"), e.get("verification"),
          e.get("sources_verification", "")]
         for e in echelles],
        [20, 28, 12, 16, 18, 36, 26, 40, 40, 32, 28, 30, 24, 36, 22, 36])

# ---------- Échelles relevées article par article (data/echelles_articles.json) ----------
f_ea = DATA / "echelles_articles.json"
if f_ea.exists():
    ea = json.loads(f_ea.read_text(encoding="utf-8"))
    ws_ea = feuille("Échelles par article",
                    ["Article", "Étude", "Échantillon", "Ce qui est mesuré (processus)", "Construit", "Échelle",
                     "Référence citée par l'article", "Version", "Nb d'items", "Exemples d'items / consigne",
                     "Format de réponse", "Fidélité rapportée", "Moment de mesure", "Remarque", "Fiche"],
                    [[e.get("article"), e.get("etude"), e.get("echantillon"), e.get("processus_mesure"),
                      e.get("construit"), e.get("echelle"), e.get("reference_citee"), e.get("version"),
                      e.get("nb_items"), e.get("exemples_items"), e.get("format_reponse"), e.get("fiabilite"),
                      e.get("moment"), e.get("remarque"), e.get("fiche")] for e in ea],
                    [24, 30, 34, 22, 28, 32, 34, 22, 14, 44, 32, 26, 26, 34, 30])
    couleurs_etude = ["DDEBF7", "E2EFDA", "FFF2CC", "FCE4D6", "EDE7F6", "E7E6E6"]
    vues = {}
    for row in ws_ea.iter_rows(min_row=2):
        cle = (row[0].value, row[1].value)
        vues.setdefault(cle, couleurs_etude[len(vues) % len(couleurs_etude)])
        for c in row:
            c.fill = PatternFill("solid", fgColor=vues[cle])

# ---------- Hypothèses du projet ↔ preuves du corpus ----------
if hypotheses:
    feuille("Hypothèses ↔ preuves",
            ["Id", "Étude", "Hypothèse", "Ce qui la soutient (fiche : résultat)", "Ce qui la nuance", "Ce qui manque",
             "À chercher"],
            [[h.get("id"), h.get("etude"), h.get("hypothese"),
              "\n".join(f"• {x['fiche']} : {x['pourquoi']}" for x in h.get("soutient", [])),
              "\n".join(f"• {x['fiche']} : {x['pourquoi']}" for x in h.get("nuance", [])),
              h.get("manque", ""), h.get("a_chercher", "")] for h in hypotheses],
            [8, 28, 44, 60, 50, 44, 36])

# ---------- Couverture du corpus : publics du projet et thèmes ----------
# Publics / terrains du projet (config.json « publics » : nom + mots qui les repèrent dans la ligne « Population »)
PUBLICS = [(x["nom"], "|".join(re.escape(m) for m in x.get("mots", []) if m) or "$^") for x in CONFIG.get("publics", [])]
fiches_pop = {}
for f in sorted((SORTIES / "fiches").glob("*.md")):
    t = f.read_text(encoding="utf-8")
    m = re.search(r"\*\*Population\*\*\s*:(.*?)(?:\n\*\*|\n## )", t, re.S)
    th = re.search(r"\*\*Thématique\*\*\s*:\s*([^→\n]+)", t)
    fiches_pop[f.stem] = ((m.group(1) if m else "").strip(), (th.group(1).strip() if th else "?"))
lignes = []
for nom, motif in PUBLICS:
    ok = [k for k, (pop, _) in fiches_pop.items() if re.search(motif, pop, re.I)]
    lignes.append([nom, len(ok), ", ".join(ok) if ok else "AUCUNE fiche : manque à combler (veille et recherche ciblées)"])
ws = feuille("Couverture du corpus", ["Public du projet", "Nb de fiches", "Fiches concernées"], lignes, [40, 12, 120])
ws.append([])
ws.append(["Thème principal des fiches", "Nb de fiches", ""])
for c in ws[ws.max_row]:
    c.font = Font(bold=True)
import unicodedata  # « Methodologie » et « Méthodologie » = un seul thème
cle_th = lambda t: "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower().split(" (")[0]
noms_th = {}
for _, th in fiches_pop.values():
    if cle_th(th) not in noms_th or th != cle_th(th):
        noms_th[cle_th(th)] = th if any(ord(c) > 127 for c in th) or cle_th(th) not in noms_th else noms_th[cle_th(th)]
for k, n in collections.Counter(cle_th(th) for _, th in fiches_pop.values()).most_common():
    ws.append([noms_th[k], n, ""])
if hypotheses:
    ws.append([])
    ws.append(["Étude / axe du projet", "Nb d'hypothèses", "Fiches qui soutiennent (distinctes)"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    par_etude = collections.defaultdict(list)
    for h in hypotheses:
        par_etude[h.get("etude", "?")].append(h)
    for etude, hs in par_etude.items():
        fs = {x["fiche"] for h in hs for x in h.get("soutient", [])}
        ws.append([etude, len(hs), f"{len(fs)} : " + ", ".join(sorted(fs))])
ws.append([])
ws.append(["Repérage automatique sur la ligne « Population » des fiches (mots-clés) : une fiche peut compter dans plusieurs publics. À relire, pas à citer tel quel."])


# ---------- Analyse de puissance : formules Excel vivantes (réglages : config.json « puissance ») ----------
def feuille_puissance():
    P = CONFIG.get("puissance", {})
    ws = wb.create_sheet("Puissance")
    G = Font(bold=True); T = Font(bold=True, size=13)
    JAUNE = PatternFill("solid", fgColor="FFF2CC"); VERT = PatternFill("solid", fgColor="E2EFDA")
    ws["A1"] = P.get("titre", "Combien de participants ? (2 groupes comparés, mesure avant puis mesures après)"); ws["A1"].font = T
    ws["A2"] = ("Les cases jaunes sont modifiables : tout le tableau se recalcule. Approximation normale (proche de G*Power) ; "
                "à confirmer par G*Power ou par simulation avec votre encadrant·e.")
    params = [("Seuil alpha (bilatéral)", P.get("alpha", 0.05)), ("Puissance visée", P.get("puissance", 0.80)),
              ("Corrélation entre deux temps de mesure (ρ)", P.get("rho", 0.5)),
              ("Nombre de mesures après la mesure initiale", P.get("mesures_apres", 1))]
    for i, (lab, v) in enumerate(params, start=4):
        ws.cell(i, 1, lab); c = ws.cell(i, 2, v); c.fill = JAUNE
    ws["A8"] = "z (alpha) + z (puissance)"; ws["B8"] = "=NORM.S.INV(1-B4/2)+NORM.S.INV(B5)"
    ws["A10"] = "Taille d'effet visée (d) et participants à recruter PAR GROUPE (multiplier par 2 pour le total)"; ws["A10"].font = G
    perdus = P.get("perdus", [0.20, 0.33, 0.50])
    ent = ["d", "D'où vient cette valeur ?", "Comparaison simple (fin)", "Fin ajustée sur la mesure initiale (ANCOVA)",
           "Moyenne des mesures après (modèle mixte)"] + [f"+ {round(a * 100)} % de perdus" for a in perdus]
    for j, e in enumerate(ent, start=1):
        c = ws.cell(11, j, e); c.font = Font(bold=True, color="FFFFFF"); c.fill = BLEU; c.alignment = Alignment(wrap_text=True)
    lignes = [(x["d"], x.get("source", "")) for x in P.get("tailles_effet", [])] or [
        (0.20, "Petit effet (repère conventionnel de Cohen, 1988)"), (0.30, "Entre petit et moyen"),
        (0.50, "Effet moyen (Cohen, 1988)"), (0.80, "Grand effet (Cohen, 1988)")]
    k = 12
    for k, (d, src) in enumerate(lignes, start=12):
        ws.cell(k, 1, d).fill = JAUNE; ws.cell(k, 2, src)
        base = f"(2*$B$8^2/A{k}^2+NORM.S.INV(1-$B$4/2)^2/4)"
        ws.cell(k, 3, f"=ROUNDUP({base},0)")
        ws.cell(k, 4, f"=ROUNDUP({base}*(1-$B$6^2),0)")
        ws.cell(k, 5, f"=ROUNDUP({base}*(1+($B$7-1)*$B$6)/$B$7,0)")
        for j, a in enumerate(perdus, start=6):
            ws.cell(k, j, f"=ROUNDUP(D{k}/(1-{a}),0)").fill = VERT
    k += 1
    ws.cell(k, 1, "Colonnes vertes : effectif à RECRUTER par groupe, à partir de la colonne « ANCOVA » (si la mesure initiale existe).")
    k += 2
    ws.cell(k, 1, P.get("titre_correlations", "Lien attendu entre deux variables (corrélation)")).font = G
    k += 1
    for j, e in enumerate(["r attendu", "Source", "N nécessaire (corrélation)", f"+ {round(perdus[1] * 100)} % de perdus"], start=1):
        c = ws.cell(k, j, e); c.font = Font(bold=True, color="FFFFFF"); c.fill = BLEU
    cors = [(x["r"], x.get("source", "")) for x in P.get("correlations", [])] or [
        (0.10, "Petite corrélation (Cohen, 1988)"), (0.30, "Corrélation moyenne (Cohen, 1988)"), (0.50, "Grande corrélation (Cohen, 1988)")]
    for kk, (r, src) in enumerate(cors, start=k + 1):
        ws.cell(kk, 1, r).fill = JAUNE; ws.cell(kk, 2, src)
        ws.cell(kk, 3, f"=ROUNDUP(($B$8/ATANH(A{kk}))^2+3,0)")
        ws.cell(kk, 4, f"=ROUNDUP(C{kk}/(1-{perdus[1]}),0)").fill = VERT
    k = kk + 2
    notes = ["À savoir avant de choisir :",
             "• Une taille d'effet tirée d'une étude sans groupe témoin (avant/après) surestime en général l'effet entre groupes.",
             "• Les méta-analyses d'essais randomisés donnent les repères les plus réalistes : cherchez-les dans vos fiches.",
             "• Prévoyez les perdus de vue réalistes pour votre terrain (études longues, publics difficiles à joindre).",
             "• Si l'effet doit être testé séparément dans plusieurs sous-groupes, il faut cet effectif DANS CHAQUE sous-groupe.",
             "• Participants regroupés (classes, groupes, structures) : demandez s'il faut corriger l'effectif pour l'effet de grappe."] + \
            [f"• {n}" for n in P.get("notes", [])]
    for i, t in enumerate(notes, start=k):
        ws.cell(i, 1, t).alignment = Alignment(wrap_text=False)
    ws.cell(k, 1).font = G
    for col, w in zip("ABCDEFGH", [46, 70, 16, 18, 18, 14, 16, 18]):
        ws.column_dimensions[col].width = w


feuille_puissance()

ws = wb.create_sheet("Lisez-moi", 0)
for t in [
    f"Synthèse des preuves et catalogue des échelles — {CONFIG.get('titre_bibliotheque', 'ma bibliothèque de recherche')}",
    "",
    "Onglet « Synthèse des preuves » : un résultat par ligne, tel que rapporté dans l'article (via sa fiche vérifiée).",
    "   Les effets ne sont pas directement comparables entre eux (r, β, d, g, η² viennent de designs différents).",
    "Onglet « Carte des manques » : ce que le corpus couvre, et surtout ce qui manque (argument du projet).",
    "   Chaque résultat a un « niveau de preuve » (Élevé, Modéré, Faible) justifié par son design et son échantillon.",
    "Onglet « Échelles par article » : chaque échelle utilisée dans un article, étude par étude (items, format, fidélité, moment de mesure), tirée du texte intégral.",
    "Onglet « Hypothèses ↔ preuves » : pour chaque hypothèse du projet, les fiches qui la soutiennent, la nuancent, et ce qui manque.",
    "Onglet « Couverture du corpus » : combien de fiches portent sur chacun des publics ou terrains du projet.",
    "Onglet « Puissance » : combien de participants recruter, selon la taille d'effet et les perdus de vue (cases jaunes modifiables).",
    "Onglet « Catalogue des échelles » : les instruments de ton protocole (nb d'items, temps, validation française, droits, adaptation aux publics fragiles).",
    "   « Référence vérifiée » = existence confirmée dans Crossref. « Fiche lue » = informations tirées d'un article lu.",
    "   « À rechercher », « À relever », « À VÉRIFIER » = information non encore établie : rien n'a été deviné.",
    "",
    "Mise à jour : demander à l'agent « mets à jour la synthèse » après de nouvelles fiches.",
]:
    ws.append([t])
ws.column_dimensions["A"].width = 120

wb.save(DEST)
print(f"-> {DEST} ({len(preuves)} résultats, {len(echelles)} échelles)")
