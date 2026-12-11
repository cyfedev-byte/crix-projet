"""
Module Documents de Crix : fabrique de VRAIS fichiers .docx (Word) et .pdf, sans aucun module à installer.

Le modèle d'IA écrit le texte avec une mise en forme très simple :
    # Titre
    ## Sous-titre
    - une puce
    un paragraphe normal
Ce module transforme ce texte en document.
"""

import re
import zipfile
from xml.sax.saxutils import escape


def lignes_structurees(texte):
    """Découpe le texte en lignes (genre, contenu) : titre1, titre2, puce, paragraphe, vide."""
    resultat = []
    for ligne in str(texte).replace("\r", "").split("\n"):
        brut = ligne.rstrip()
        if not brut.strip():
            resultat.append(("vide", ""))
        elif brut.startswith("### "):
            resultat.append(("titre2", brut[4:].strip(" *")))
        elif brut.startswith("## "):
            resultat.append(("titre2", brut[3:].strip(" *")))
        elif brut.startswith("# "):
            resultat.append(("titre1", brut[2:].strip(" *")))
        elif re.match(r"^\s*[-*•]\s+", brut):
            resultat.append(("puce", re.sub(r"^\s*[-*•]\s+", "", brut).replace("**", "")))
        else:
            resultat.append(("para", brut.strip().replace("**", "")))
    return resultat


# ---------------------------------------------------------------------------
# Word (.docx)
# ---------------------------------------------------------------------------

_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:lang w:val="fr-FR"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Titre1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="320" w:after="160"/></w:pPr><w:rPr><w:b/><w:color w:val="3B1C8C"/><w:sz w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Titre2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/></w:pPr><w:rPr><w:b/><w:color w:val="1F6F8B"/><w:sz w:val="28"/></w:rPr></w:style>
</w:styles>"""


def ecrire_docx(chemin, texte):
    corps = []
    for genre, contenu in lignes_structurees(texte):
        if genre == "vide":
            continue
        style = {"titre1": "Titre1", "titre2": "Titre2"}.get(genre)
        ppr = '<w:pPr><w:pStyle w:val="' + style + '"/></w:pPr>' if style else \
              ('<w:pPr><w:ind w:left="567" w:hanging="283"/></w:pPr>' if genre == "puce" else "")
        if genre == "puce":
            contenu = "•  " + contenu
        corps.append("<w:p>" + ppr + '<w:r><w:t xml:space="preserve">' + escape(contenu) + "</w:t></w:r></w:p>")
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                + "".join(corps) +
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="709" w:footer="709" w:gutter="0"/></w:sectPr>'
                "</w:body></w:document>")
    with zipfile.ZipFile(chemin, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                   "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                   "</Relationships>")
        z.writestr("word/_rels/document.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("word/styles.xml", _STYLES)
        z.writestr("word/document.xml", document)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

LARGEUR_PAGE, HAUTEUR_PAGE, MARGE = 595, 842, 56
_REGLAGES = {"titre1": ("F2", 20, 28), "titre2": ("F2", 14, 22), "para": ("F1", 11, 15), "puce": ("F1", 11, 15)}


def _largeur_texte(texte, taille, gras):
    # largeur moyenne approximative de la police Helvetica
    return len(texte) * taille * (0.55 if gras else 0.50)


def _couper(texte, taille, gras, largeur_max):
    mots, lignes, courante = texte.split(), [], ""
    for mot in mots:
        essai = (courante + " " + mot).strip()
        if _largeur_texte(essai, taille, gras) <= largeur_max or not courante:
            courante = essai
        else:
            lignes.append(courante)
            courante = mot
    if courante:
        lignes.append(courante)
    return lignes or [""]


def _pdf_texte(texte):
    brut = texte.encode("cp1252", errors="replace")
    return brut.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def ecrire_pdf(chemin, texte):
    pages, flux, y = [], [], HAUTEUR_PAGE - MARGE

    def nouvelle_page():
        nonlocal flux, y
        if flux:
            pages.append(b"\n".join(flux))
        flux, y = [], HAUTEUR_PAGE - MARGE

    for genre, contenu in lignes_structurees(texte):
        if genre == "vide":
            y -= 8
            continue
        police, taille, interligne = _REGLAGES[genre]
        indentation = 16 if genre == "puce" else 0
        if genre == "puce":
            contenu = "- " + contenu
        if genre in ("titre1", "titre2"):
            y -= 6
        for ligne in _couper(contenu, taille, police == "F2", LARGEUR_PAGE - 2 * MARGE - indentation):
            if y < MARGE + interligne:
                nouvelle_page()
            flux.append(b"BT /" + police.encode() + b" " + str(taille).encode() + b" Tf " +
                        str(MARGE + indentation).encode() + b" " + str(int(y)).encode() + b" Td (" +
                        _pdf_texte(ligne) + b") Tj ET")
            y -= interligne
    pages.append(b"\n".join(flux))

    objets = []   # contenu de chaque objet, numérotés à partir de 1
    nb_pages = len(pages)
    # 1 = catalogue, 2 = liste des pages, 3 et 4 = polices, puis (page, contenu) pour chaque page
    objets.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = b" ".join(str(5 + 2 * i).encode() + b" 0 R" for i in range(nb_pages))
    objets.append(b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(nb_pages).encode() + b" >>")
    objets.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objets.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    for i, contenu in enumerate(pages):
        objets.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents "
                      + str(6 + 2 * i).encode() + b" 0 R >>")
        objets.append(b"<< /Length " + str(len(contenu)).encode() + b" >>\nstream\n" + contenu + b"\nendstream")

    sortie, positions = bytearray(b"%PDF-1.4\n"), []
    for numero, objet in enumerate(objets, 1):
        positions.append(len(sortie))
        sortie += str(numero).encode() + b" 0 obj\n" + objet + b"\nendobj\n"
    debut_xref = len(sortie)
    sortie += b"xref\n0 " + str(len(objets) + 1).encode() + b"\n0000000000 65535 f \n"
    for position in positions:
        sortie += ("%010d 00000 n \n" % position).encode()
    sortie += (b"trailer\n<< /Size " + str(len(objets) + 1).encode() + b" /Root 1 0 R >>\nstartxref\n"
               + str(debut_xref).encode() + b"\n%%EOF\n")
    with open(chemin, "wb") as fichier:
        fichier.write(bytes(sortie))
