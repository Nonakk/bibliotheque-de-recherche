"""Verifie le contenu de la collection Zotero de config.json (lecture seule) : nb d'articles et marqueurs."""
import collections

import sys

from commun import CONFIG, ZOTERO_ACTIF, _requete_zotero

if not ZOTERO_ACTIF:
    print("Zotero n'est pas relié à cette bibliothèque.")
    sys.exit(0)

nom = CONFIG.get("zotero_collection", "").replace("'", "''")
items = _requete_zotero(f"""SELECT ci.itemID FROM collectionItems ci JOIN collections c USING(collectionID)
                            WHERE c.collectionName='{nom}'
                            AND ci.itemID NOT IN (SELECT itemID FROM deletedItems)""")
ids = ",".join(str(i[0]) for i in items) or "0"
tags = _requete_zotero(f"""SELECT t.name FROM itemTags it JOIN tags t USING(tagID) WHERE it.itemID IN ({ids})""")
print(f"Collection '{CONFIG.get('zotero_collection')}' : {len(items)} documents")
for t, n in sorted(collections.Counter(t[0] for t in tags).items()):
    print(f"  {n:>3}  {t}")
