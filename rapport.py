"""
Rapports de données : un fichier CSV ou Excel devient un tableau de bord (chiffres clés, graphique, tableau).
Tout est calculé sur ton PC, sans internet, et la page produite est autonome (aucun script ni lien externe).
Bibliothèque standard seulement ; la lecture d'Excel (.xlsx) utilise openpyxl s'il est installé (pip install openpyxl).
"""

import csv
import io
from html import escape
from pathlib import Path

MAX_LIGNES = 20000


class RapportErreur(Exception):
    pass


def lire_tableau(chemin):
    """Renvoie (colonnes, lignes) : lignes = liste de listes de texte. Lève RapportErreur si illisible."""
    chemin = Path(chemin)
    ext = chemin.suffix.lower()
    if ext == ".csv" or ext == ".txt":
        brut = chemin.read_bytes()
        try:
            texte = brut.decode("utf-8-sig")
        except UnicodeDecodeError:
            texte = brut.decode("cp1252", errors="replace")
        try:
            dialecte = csv.Sniffer().sniff(texte[:4000], delimiters=",;\t|")
        except csv.Error:
            dialecte = csv.excel
        lignes = [l for l in csv.reader(io.StringIO(texte), dialecte) if any(c.strip() for c in l)]
    elif ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            raise RapportErreur("Pour lire un fichier Excel il faut openpyxl : pip install openpyxl (ou enregistre-le en .csv).")
        try:
            classeur = openpyxl.load_workbook(chemin, read_only=True, data_only=True)
            feuille = classeur.active
            lignes = [["" if c is None else str(c) for c in l] for l in feuille.iter_rows(values_only=True, max_row=MAX_LIGNES + 1)]
            lignes = [l for l in lignes if any(c.strip() for c in l)]
        except Exception as erreur:
            raise RapportErreur("Je n'arrive pas à lire ce fichier Excel (" + type(erreur).__name__ + ").")
    else:
        raise RapportErreur("Je fais des rapports à partir de fichiers .csv ou .xlsx.")
    if len(lignes) < 2:
        raise RapportErreur("Le fichier ne contient pas assez de lignes pour faire un rapport.")
    colonnes = [c.strip() or "Colonne " + str(i + 1) for i, c in enumerate(lignes[0])]
    corps = [(l + [""] * len(colonnes))[:len(colonnes)] for l in lignes[1:MAX_LIGNES + 1]]
    return colonnes, corps


def _nombre(texte):
    t = str(texte).strip().replace(" ", "").replace("\xa0", "").replace(" ", "")
    if not t:
        return None
    t = t.replace("€", "").replace("$", "").replace("%", "")
    if t.count(",") == 1 and t.count(".") == 0:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def analyser(colonnes, lignes):
    """Statistiques par colonne : numérique (somme, moyenne, min, max) ou texte (valeurs les plus fréquentes)."""
    stats = []
    for i, nom in enumerate(colonnes):
        valeurs = [l[i] for l in lignes if l[i].strip()]
        nombres = [_nombre(v) for v in valeurs]
        if valeurs and sum(n is not None for n in nombres) >= 0.8 * len(valeurs):
            nums = [n for n in nombres if n is not None]
            stats.append({"nom": nom, "type": "nombre", "n": len(nums), "somme": sum(nums), "moyenne": sum(nums) / len(nums), "min": min(nums), "max": max(nums)})
        else:
            frequences = {}
            for v in valeurs:
                frequences[v] = frequences.get(v, 0) + 1
            stats.append({"nom": nom, "type": "texte", "n": len(valeurs), "distincts": len(frequences),
                          "top": sorted(frequences.items(), key=lambda kv: -kv[1])[:6]})
    return stats


def _fmt(x):
    if abs(x) >= 1000 or x == int(x):
        return f"{x:,.0f}".replace(",", " ")
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")


def _graphique(colonnes, lignes, stats):
    """Barres SVG : somme de la 1re colonne numérique par la 1re colonne texte à valeurs répétées ; sinon premières lignes."""
    num = next((i for i, s in enumerate(stats) if s["type"] == "nombre"), None)
    if num is None:
        return "", ""
    cat = next((i for i, s in enumerate(stats) if s["type"] == "texte" and 1 < s["distincts"] <= max(40, len(lignes) // 2)), None)
    if cat is not None:
        cumul = {}
        for l in lignes:
            v = _nombre(l[num])
            if v is not None and l[cat].strip():
                cumul[l[cat]] = cumul.get(l[cat], 0) + v
        donnees = sorted(cumul.items(), key=lambda kv: -kv[1])[:8]
        titre = colonnes[num] + " par " + colonnes[cat]
    else:
        donnees = [(str(i + 1), _nombre(l[num])) for i, l in enumerate(lignes[:12]) if _nombre(l[num]) is not None]
        titre = colonnes[num] + " (premières lignes)"
    if not donnees:
        return "", ""
    maximum = max(abs(v) for _, v in donnees) or 1
    barres = []
    for k, (nom, v) in enumerate(donnees):
        largeur = max(2, int(300 * abs(v) / maximum))
        y = 10 + k * 30
        barres.append('<text x="0" y="%d" class="et">%s</text><rect x="130" y="%d" width="%d" height="18" rx="3" class="barre"/><text x="%d" y="%d" class="va">%s</text>'
                      % (y + 13, escape(str(nom)[:18]), y, largeur, 136 + largeur, y + 13, escape(_fmt(v))))
    svg = '<svg viewBox="0 0 560 %d" role="img" aria-label="%s" width="100%%">%s</svg>' % (20 + 30 * len(donnees), escape(titre), "".join(barres))
    return titre, svg


def construire_html(nom_fichier, colonnes, lignes):
    stats = analyser(colonnes, lignes)
    nums = [s for s in stats if s["type"] == "nombre"]
    tuiles = [("Lignes", _fmt(len(lignes)), "")]
    for s in nums[:3]:
        tuiles.append(("Total · " + s["nom"], _fmt(s["somme"]), "moyenne " + _fmt(s["moyenne"])))
    titre_graph, svg = _graphique(colonnes, lignes, stats)
    notes = []
    for s in nums[:4]:
        notes.append("%s : de %s à %s (moyenne %s)." % (s["nom"], _fmt(s["min"]), _fmt(s["max"]), _fmt(s["moyenne"])))
    for s in [s for s in stats if s["type"] == "texte" and s["distincts"] > 1][:3]:
        notes.append("%s : %d valeurs différentes ; la plus fréquente est « %s » (%d fois)." % (s["nom"], s["distincts"], s["top"][0][0], s["top"][0][1]))
    entete = "".join("<th>%s</th>" % escape(c) for c in colonnes)
    corps = "".join("<tr>" + "".join("<td>%s</td>" % escape(c) for c in l) + "</tr>" for l in lignes[:20])
    kpis = "".join('<div class="kpi"><span>%s</span><b>%s</b><i>%s</i></div>' % (escape(a), escape(b), escape(c)) for a, b, c in tuiles)
    return """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rapport · %(nom)s</title><style>
:root{--fond:#0d0a1c;--carte:#17122e;--texte:#ece8ff;--doux:#9d93c9;--accent:#36e0ff;--ligne:#2b2450}
@media(prefers-color-scheme:light){:root{--fond:#f5f3ff;--carte:#fff;--texte:#1d1738;--doux:#6c6396;--accent:#0a7da3;--ligne:#ddd8f3}}
*{box-sizing:border-box}body{margin:0;padding:18px;background:var(--fond);color:var(--texte);font:14px/1.5 system-ui,'Segoe UI',Roboto,sans-serif}
h1{font-size:20px;margin:0 0 4px}h2{font-size:13px;text-transform:uppercase;letter-spacing:.1em;color:var(--doux);margin:22px 0 8px}p.sous{margin:0;color:var(--doux)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:14px}
.kpi{background:var(--carte);border:1px solid var(--ligne);border-radius:10px;padding:12px}.kpi span{display:block;color:var(--doux);font-size:12px}
.kpi b{display:block;font-size:22px;color:var(--accent)}.kpi i{font-style:normal;color:var(--doux);font-size:12px}
.carte{background:var(--carte);border:1px solid var(--ligne);border-radius:10px;padding:12px;overflow:auto}
svg .et{fill:var(--doux);font-size:12px}svg .va{fill:var(--texte);font-size:12px}svg .barre{fill:var(--accent)}
table{border-collapse:collapse;width:100%%;font-size:13px}th,td{padding:6px 10px;border-bottom:1px solid var(--ligne);text-align:left;white-space:nowrap}th{color:var(--doux);position:sticky;top:0;background:var(--carte)}
ul{margin:0;padding-left:18px}</style></head><body>
<h1>Rapport · %(nom)s</h1><p class="sous">%(l)d lignes · %(c)d colonnes · calculé sur ton PC</p>
<div class="kpis">%(kpis)s</div>
%(graph)s
<h2>Observations</h2><div class="carte"><ul>%(notes)s</ul></div>
<h2>Les 20 premières lignes</h2><div class="carte"><table><thead><tr>%(entete)s</tr></thead><tbody>%(corps)s</tbody></table></div>
</body></html>""" % {"nom": escape(nom_fichier), "l": len(lignes), "c": len(colonnes), "kpis": kpis,
                    "graph": ('<h2>%s</h2><div class="carte">%s</div>' % (escape(titre_graph), svg)) if svg else "",
                    "notes": "".join("<li>%s</li>" % escape(n) for n in notes) or "<li>Pas de valeur numérique à résumer.</li>",
                    "entete": entete, "corps": corps}


def resume_texte(nom_fichier, colonnes, lignes):
    stats = analyser(colonnes, lignes)
    morceaux = [nom_fichier + " : " + str(len(lignes)) + " lignes, " + str(len(colonnes)) + " colonnes (" + ", ".join(colonnes[:6]) + ("…" if len(colonnes) > 6 else "") + ")."]
    for s in [s for s in stats if s["type"] == "nombre"][:3]:
        morceaux.append("• " + s["nom"] + " : total " + _fmt(s["somme"]) + ", moyenne " + _fmt(s["moyenne"]) + ", de " + _fmt(s["min"]) + " à " + _fmt(s["max"]))
    for s in [s for s in stats if s["type"] == "texte" and s["distincts"] > 1][:2]:
        morceaux.append("• " + s["nom"] + " : " + str(s["distincts"]) + " valeurs ; la plus fréquente : « " + s["top"][0][0] + " »")
    return "\n".join(morceaux)
