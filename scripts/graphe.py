"""Etape 3 - Carte interactive des citations (sorties/graphe_citations.html).
Gros points colores = articles du corpus ; points gris = references citees par au moins 2 d'entre eux.
Taille d'un point gris = nombre d'articles du corpus qui le citent. Cliquer un point ouvre son DOI.
"""
import json

from commun import CONFIG, DATA, SORTIES
from commun import lire_json  # noqa: E402

g = lire_json("graphe.json")
_PALETTE = ["#2E75B6", "#C55A11", "#548235", "#7030A0", "#BF8F00", "#0F7B83", "#A23B72", "#5B5B5B", "#3F6FD8", "#B5651D"]
COULEURS = {t: _PALETTE[i % len(_PALETTE)] for i, t in enumerate(CONFIG.get("themes", []))}
noeuds = []
for n in g["noeuds"]:
    corpus = n["corpus"]
    noeuds.append({
        "id": n["id"], "label": n["label"],
        "title": f"{n['titre']}\n{n['revue']}\nCitations : {n['citations']}"
                 + (f"\nCite par {n['freq']} articles du corpus" if not corpus else "\n[Article du corpus]"),
        "value": 30 if corpus else 4 + 6 * n["freq"],
        "color": COULEURS.get(n["theme"], "#1F4E79") if corpus else "#A6A6A6",
        "font": {"size": 16 if corpus else 11, "bold": corpus},
        "doi": n["doi"], "shape": "dot",
    })
legende = "".join(f'<span><i style="background:{c}"></i>{t}</span>' for t, c in COULEURS.items())

html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Carte des citations</title>
<script src="https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"></script>
<style>
body{{margin:0;font-family:system-ui,sans-serif;background:#fafafa;color:#222}}
header{{padding:10px 16px;border-bottom:1px solid #ddd;background:#fff}}
h1{{font-size:18px;margin:0 0 4px}} p{{margin:2px 0;font-size:13px;color:#555}}
.leg span{{margin-right:14px;font-size:12px;white-space:nowrap}}
.leg i{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:4px}}
#g{{height:calc(100vh - 92px)}}
</style></head><body>
<header><h1>Carte des citations du corpus</h1>
<p>Gros points : articles lus. Points gris : references citees par au moins 2 d'entre eux (taille = nb d'articles qui la citent). Clic = ouvrir l'article.</p>
<div class="leg">{legende}<span><i style="background:#A6A6A6"></i>Reference citee</span></div></header>
<div id="g"></div>
<script>
const nodes = new vis.DataSet({json.dumps(noeuds, ensure_ascii=False)});
const edges = new vis.DataSet({json.dumps(g["aretes"])}.map(e => ({{...e, arrows:"to", color:{{opacity:0.25}}}})));
const net = new vis.Network(document.getElementById("g"), {{nodes, edges}}, {{
  nodes:{{scaling:{{min:6,max:40}}}}, physics:{{solver:"forceAtlas2Based", stabilization:{{iterations:300}}}},
  interaction:{{hover:true, tooltipDelay:100}} }});
net.on("doubleClick", p => {{ const n = nodes.get(p.nodes[0]); if (n && n.doi) window.open("https://doi.org/"+n.doi); }});
net.on("click", p => {{ const n = nodes.get(p.nodes[0]); if (n && n.doi) window.open("https://doi.org/"+n.doi); }});
</script></body></html>"""
(SORTIES / "graphe_citations.html").write_text(html, encoding="utf-8")
print(f"-> {SORTIES / 'graphe_citations.html'} ({len(noeuds)} points, {len(g['aretes'])} liens)")
