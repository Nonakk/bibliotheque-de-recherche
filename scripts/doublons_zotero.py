"""Rapport des doublons dans TOUTE la bibliothèque Zotero (exemplaires du chercheur compris). LECTURE SEULE.

Deux documents sont signalés comme doublons s'ils ont le même DOI, ou, sans DOI, un titre presque identique
(même titre une fois accents, ponctuation et majuscules retirés) et la même année.
Le script ne modifie RIEN dans Zotero : il dit quoi fusionner. Dans Zotero : sélectionner les deux documents >
clic droit > « Fusionner les documents » (ou le dossier « Documents en doublon »).
Résultat : sorties/verifications/doublons_zotero.md
Usage : py scripts/doublons_zotero.py
"""
import re
import sys
import unicodedata
from collections import defaultdict

from commun import CONFIG, SORTIES, ZOTERO_ACTIF, _requete_zotero, nettoyer_doi

sys.stdout.reconfigure(encoding="utf-8")


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


champ = lambda nom: f"""(SELECT v.value FROM itemData d JOIN fields f USING(fieldID) JOIN itemDataValues v USING(valueID)
                         WHERE d.itemID=i.itemID AND f.fieldName='{nom}')"""
if not ZOTERO_ACTIF:
    print("Zotero n'est pas relié à cette bibliothèque : pas de doublons Zotero à chercher.")
    sys.exit(0)
lignes = _requete_zotero(f"""
SELECT i.itemID, i.key, i.dateAdded, t.typeName, {champ('title')}, {champ('DOI')}, {champ('date')},
       (SELECT c.lastName FROM itemCreators ic JOIN creators c USING(creatorID) WHERE ic.itemID=i.itemID ORDER BY ic.orderIndex LIMIT 1),
       (SELECT group_concat(co.collectionName, ' ; ') FROM collectionItems ci JOIN collections co USING(collectionID) WHERE ci.itemID=i.itemID),
       (SELECT count(*) FROM itemAttachments a WHERE a.parentItemID=i.itemID),
       (SELECT count(*) FROM itemNotes n WHERE n.parentItemID=i.itemID)
FROM items i JOIN itemTypes t USING(itemTypeID)
WHERE i.itemID NOT IN (SELECT itemID FROM deletedItems)
  AND t.typeName NOT IN ('attachment', 'note', 'annotation')""")
if not lignes:
    sys.exit("Bibliothèque Zotero introuvable ou illisible (zotero_dossier dans config.json).")

groupes = defaultdict(list)
for iid, cle, ajout, typ, titre, doi, date, auteur, colls, nb_pj, nb_notes in lignes:
    an = (re.search(r"\d{4}", date or "") or [""])[0]
    e = {"cle": cle, "ajout": (ajout or "")[:10], "type": typ, "titre": titre or "(sans titre)", "an": an,
         "auteur": auteur or "", "colls": colls or "—", "pj": nb_pj, "notes": nb_notes}
    if doi and nettoyer_doi(doi):
        groupes["DOI " + nettoyer_doi(doi)].append(e)
    elif titre and len(norm(titre)) > 15:
        groupes[f"titre « {norm(titre)[:70]} » {an}"].append(e)

# Un même titre peut exister avec et sans DOI : on rapproche aussi par titre + année
par_titre = defaultdict(set)
for k, es in groupes.items():
    for e in es:
        par_titre[(norm(e["titre"])[:70], e["an"])].add(k)
fusion = {}
for cles in par_titre.values():
    if len(cles) > 1:
        cles = sorted(cles)
        for k in cles[1:]:
            fusion[k] = cles[0]
for k, cible in fusion.items():
    if k in groupes and cible in groupes:
        groupes[cible] += groupes.pop(k)

doublons = {k: es for k, es in groupes.items() if len(es) > 1}
md = ["# Doublons dans la bibliothèque Zotero (lecture seule)", "",
      f"{len(lignes)} documents examinés → **{len(doublons)} groupes de doublons**.", "",
      "Rien n'a été modifié. Pour fusionner : sélectionner les exemplaires dans Zotero > clic droit > "
      "« Fusionner les documents ». Garder l'exemplaire qui a le PDF, les notes et le plus de collections ; "
      f"les exemplaires ajoutés à partir du {CONFIG.get('date_installation', '?')} viennent en général de l'agent.", ""]
for k, es in sorted(doublons.items(), key=lambda x: x[1][0]["titre"].lower()):
    md.append(f"## {es[0]['auteur']} ({es[0]['an']}) — {es[0]['titre'][:120]}")
    md.append(f"*Rapprochés par : {k}*")
    md.append("")
    md.append("| Ajouté le | Type | Pièces jointes | Notes | Collections | Clé Zotero |")
    md.append("|---|---|---|---|---|---|")
    for e in sorted(es, key=lambda e: e["ajout"]):
        md.append(f"| {e['ajout']} | {e['type']} | {e['pj']} | {e['notes']} | {e['colls']} | {e['cle']} |")
    md.append("")
out = SORTIES / "verifications" / "doublons_zotero.md"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(md), encoding="utf-8")
print(f"{len(lignes)} documents, {len(doublons)} groupes de doublons -> {out}")
