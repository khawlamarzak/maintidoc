"""Genere tout le corpus MaintiDoc a partir de kb.py.

Lancer depuis la racine du depot :   python -m corpus_gen.generate

Sorties :
  data/corpus/pdf/            les documents PDF (texte, tableaux, figures, scans)
  data/corpus/figures/        les images originales des figures
  data/corpus/manifest.json   une ligne de metadonnees par document
  data/corpus/ground_truth.jsonl   pour chaque fait : question, reponse, document, page
  data/demo/                  utilisateurs, equipements, historique, photos de test
"""
from __future__ import annotations

import json
import random
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .kb import DEMO_HISTORY_P101, EQUIPMENT, FAMILIES, INJECTION_SENTENCE, MODELS, USERS

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus"
PDF_DIR, FIG_DIR = CORPUS / "pdf", CORPUS / "figures"
DEMO = ROOT / "data" / "demo"
PHOTOS = DEMO / "photos"

SEED = 42  # meme graine = meme corpus a chaque execution (reproductible)
ALL_GROUPS = ["tech_pompes", "tech_compresseurs", "responsables"]

MANIFEST: list[dict] = []   # une entree par document
FACTS: list[dict] = []      # la verite terrain

_ss = getSampleStyleSheet()
H1, H2, P = _ss["Title"], _ss["Heading2"], _ss["BodyText"]
CELL = ParagraphStyle("cell", parent=P, fontSize=9, leading=11)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold")

RGB = {"vert": (40, 180, 70), "orange": (255, 140, 0), "rouge": (220, 30, 30),
       "bleu": (40, 110, 230), "jaune": (245, 215, 30)}


# --------------------------------------------------------------------------
# Petits outils
# --------------------------------------------------------------------------
def font(size: int):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def slug(model: str) -> str:
    return model.lower().replace("-", "")


def groups_for(model: str) -> list[str]:
    """Un document d'equipement est visible par les techniciens de sa famille et par les responsables."""
    return [FAMILIES[MODELS[model]["family"]]["group"], "responsables"]


def table(rows: list[list[str]], widths: list[float]) -> Table:
    data = [[Paragraph(c, HEAD if i == 0 else CELL) for c in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe6ee")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def fact(kind, model, question, answer, doc_id, version, page, element_type, evidence=None, **extra):
    """Enregistre un fait : quelle question, quelle reponse, et OU se trouve la preuve."""
    FACTS.append({"fact_id": f"F{len(FACTS) + 1:04d}", "kind": kind, "model": model,
                  "family": MODELS[model]["family"] if model else None,
                  "question": question, "answer": answer,
                  "doc_id": doc_id, "version": version, "page": page,
                  "element_type": element_type, "evidence": evidence, **extra})


def build_pdf(doc_id, version, title, doc_type, pages, groups, model=None, **extra):
    """Ecrit un PDF. `pages` est une liste de pages ; chaque page est une liste de blocs.
    On force un saut de page entre elles : on connait donc le numero de page de chaque fait."""
    path = PDF_DIR / f"{doc_id}_{version}.pdf"
    story = []
    for i, blocks in enumerate(pages):
        if i:
            story.append(PageBreak())
        story.extend(blocks)

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(2 * cm, 1.2 * cm, f"{doc_id} | version {version} | page {doc.page} | document fictif")

    doc = SimpleDocTemplate(str(path), pagesize=A4, title=title, author="MaintiDoc (corpus synthétique)",
                            topMargin=2 * cm, bottomMargin=2 * cm, invariant=1)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    assert doc.page == len(pages), f"{doc_id}: {doc.page} pages au lieu de {len(pages)}"
    register(doc_id, version, title, doc_type, len(pages), groups, model, **extra)


def register(doc_id, version, title, doc_type, n_pages, groups, model=None, **extra):
    MANIFEST.append({"doc_id": doc_id, "version": version, "title": title, "doc_type": doc_type,
                     "file": f"pdf/{doc_id}_{version}.pdf", "pages": n_pages,
                     "model": model, "family": MODELS[model]["family"] if model else None,
                     "access_groups": groups, "status": "current", "is_scanned": False,
                     "contains_injection": False, **extra})


# --------------------------------------------------------------------------
# Images : panneau de commande, schema, "photos" de terrain
# --------------------------------------------------------------------------
def draw_panel(model: str, lit: str | None = None, show_title: bool = True) -> Image.Image:
    """Dessine le panneau. lit=None : figure du manuel (tout allume + numeros).
    lit="TEMP" : photo de terrain, un seul voyant allume."""
    voyants = MODELS[model]["voyants"]
    w, h = 900, 360
    img = Image.new("RGB", (w, h), (70, 74, 80))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, w - 10, h - 10], outline=(200, 200, 200), width=4)
    if show_title:
        d.text((30, 25), f"{model}  -  PANNEAU DE COMMANDE", font=font(28), fill="white")
    step = (w - 80) / len(voyants)
    for i, v in enumerate(voyants):
        cx, cy, r = 40 + step * (i + 0.5), 170, 42
        on = lit is None or v["label"] == lit
        col = RGB[v["color"]] if on else tuple(int(c * 0.22) for c in RGB[v["color"]])
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline=(20, 20, 20), width=4)
        d.text((cx, cy + r + 28), v["label"], font=font(22), fill="white", anchor="mm")
        if lit is None:
            d.text((cx, cy), str(i + 1), font=font(26), fill="black", anchor="mm")
    return img


def draw_schema(model: str) -> Image.Image:
    parts = MODELS[model]["schema"]
    w, h = 1000, 220
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    bw, gap = 150, (w - 40 - 150 * len(parts)) / (len(parts) - 1)
    for i, name in enumerate(parts):
        x = 20 + i * (bw + gap)
        d.rectangle([x, 70, x + bw, 150], outline="black", width=3, fill=(232, 240, 250))
        d.text((x + bw / 2, 110), str(i + 1), font=font(30), fill="black", anchor="mm")
        d.text((x + bw / 2, 175), name, font=font(15), fill="black", anchor="mm")
        if i < len(parts) - 1:
            d.line([x + bw, 110, x + bw + gap, 110], fill="black", width=3)
            d.polygon([(x + bw + gap, 110), (x + bw + gap - 12, 103), (x + bw + gap - 12, 117)], fill="black")
    return img


def to_photo(img: Image.Image, rng: random.Random, blur: float = 0.0) -> Image.Image:
    """Transforme un dessin propre en 'photo' : rotation, bruit, flou eventuel."""
    img = img.rotate(rng.uniform(-4, 4), expand=True, fillcolor=(35, 35, 38), resample=Image.BICUBIC)
    noise = Image.effect_noise(img.size, 22).convert("RGB")
    img = Image.blend(img, noise, 0.12)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return img


def scan_page(title: str, lines: list[str], rng: random.Random) -> Image.Image:
    """Une page 'scannee' : une image, sans aucun texte selectionnable. Seul l'OCR peut la lire."""
    w, h = 1240, 1754  # A4 a 150 dpi
    img = Image.new("L", (w, h), 250)
    d = ImageDraw.Draw(img)
    d.text((110, 120), title, font=font(34), fill=20)
    for i, line in enumerate(lines):
        d.text((110, 240 + i * 62), line, font=font(26), fill=30)
    img = img.rotate(rng.uniform(-0.7, 0.7), fillcolor=250, resample=Image.BICUBIC)
    return Image.blend(img, Image.effect_noise(img.size, 30), 0.10)


def rl_image(img: Image.Image, name: str, width_cm: float) -> RLImage:
    path = FIG_DIR / name
    img.save(path)
    return RLImage(str(path), width=width_cm * cm, height=width_cm * cm * img.height / img.width)


# --------------------------------------------------------------------------
# Documents par modele d'equipement
# --------------------------------------------------------------------------
def make_manual(model: str):
    m, s, v1 = MODELS[model], slug(model), "v1"
    doc_id = f"manuel_{s}"
    fam = FAMILIES[m["family"]]["label"].lower()

    p1 = [Paragraph(f"Manuel d'utilisation — {m['name']}", H1),
          Paragraph("1. Présentation", H2),
          Paragraph(f"Ce manuel décrit l'utilisation et l'entretien courant du modèle {model}, "
                    f"de la famille des {fam}. Il s'adresse aux techniciens de maintenance habilités.", P),
          Spacer(1, 8), Paragraph(f"Tableau 1.1 — Caractéristiques techniques du {model}", P),
          table([["Caractéristique", "Valeur"]] + [list(x) for x in m["specs"]], [8, 8])]
    for name, value in m["specs"]:
        fact("spec", model, f"Quelle est la valeur de « {name.lower()} » pour le {model} ?", value,
             doc_id, v1, 1, "table", evidence=value)

    fig = rl_image(draw_panel(model), f"{doc_id}_p2_fig1.png", 15)
    rows = [["N°", "Voyant", "Couleur", "Signification", "Action"]]
    for i, v in enumerate(m["voyants"], 1):
        rows.append([str(i), v["label"], v["color"], v["meaning"], v["action"]])
        fact("voyant", model, f"Que signifie le voyant {v['color']} {v['label']} sur le {model} ?",
             f"{v['meaning']} {v['action']}", doc_id, v1, 2, "table", evidence=v["meaning"],
             figure="figure_2_1", color=v["color"], label=v["label"])
    p2 = [Paragraph("2. Panneau de commande", H2), fig,
          Paragraph(f"Figure 2.1 — Panneau de commande du {model}. Les numéros renvoient au tableau 2.1.", P),
          Spacer(1, 8), Paragraph("Tableau 2.1 — Signification des voyants", P),
          table(rows, [1, 2.6, 1.8, 5.6, 5.6])]

    p3 = [Paragraph("3. Codes d'alarme", H2),
          Paragraph(f"Le détail de chaque code figure dans la fiche des codes d'alarme du {model}.", P),
          table([["Code", "Libellé"]] + [[a["code"], a["label"]] for a in m["alarms"]], [3, 13]),
          Spacer(1, 10), Paragraph("4. Plan de maintenance", H2),
          table([["Opération", "Périodicité"]] + [[p["title"], p["interval"]] for p in m["procedures"]], [8, 8])]

    p4 = [Paragraph("5. Sécurité", H2),
          Paragraph("Toute intervention exige la consignation électrique de l'équipement. "
                    "Le port des équipements de protection individuelle est obligatoire. "
                    "Seul un technicien habilité peut ouvrir l'armoire électrique.", P),
          Paragraph("Ce manuel ne remplace pas les procédures de sécurité du site.", P)]
    build_pdf(doc_id, v1, f"Manuel d'utilisation {model}", "manuel", [p1, p2, p3, p4], groups_for(model), model)


def make_alarm_sheet(model: str):
    m, doc_id = MODELS[model], f"fiche_alarmes_{slug(model)}"
    pages = []
    for start in (0, 3):
        blocks = [Paragraph(f"Fiche des codes d'alarme — {model}", H1)] if start == 0 else []
        for a in m["alarms"][start:start + 3]:
            blocks += [Paragraph(f"{a['code']} — {a['label']}", H2),
                       table([["Rubrique", "Contenu"], ["Seuil de déclenchement", a["seuil"]],
                              ["Cause probable", a["cause"]], ["Action recommandée", a["action"]]], [5, 11]),
                       Spacer(1, 8)]
            fact("alarme", model, f"Que signifie le code {a['code']} sur le {model} et que faut-il faire ?",
                 f"{a['label']} ({a['seuil']}). Cause probable : {a['cause']} Action : {a['action']}",
                 doc_id, "v1", len(pages) + 1, "table", evidence=a["action"], code=a["code"])
        pages.append(blocks)
    build_pdf(doc_id, "v1", f"Codes d'alarme {model}", "fiche_alarmes", pages, groups_for(model), model)


def make_procedures(model: str):
    m = MODELS[model]
    for pr in m["procedures"]:
        doc_id = f"proc_{slug(model)}_{pr['slug']}"
        versions = [("v1", pr["interval"])] + ([("v2", pr["interval_v2"])] if pr["interval_v2"] else [])
        for version, interval in versions:
            steps = [[str(i), s] for i, s in enumerate(pr["steps"], 1)]
            page = [Paragraph(f"Procédure — {pr['title']} ({model})", H1),
                    Paragraph(f"Périodicité : {interval}.", P),
                    Paragraph("Avertissement : intervention réservée à un technicien habilité.", P),
                    Spacer(1, 8), table([["Étape", "Action"]] + steps, [2, 14])]
            build_pdf(doc_id, version, f"{pr['title']} {model}", "procedure", [page], groups_for(model), model)
        last_version, last_interval = versions[-1]
        if len(versions) == 2:  # la v1 existe encore dans le corpus, mais elle est perimee
            next(d for d in MANIFEST if d["doc_id"] == doc_id and d["version"] == "v1")["status"] = "superseded"
        fact("procedure", model, f"Quelle est la périodicité de l'opération « {pr['title'].lower()} » sur le {model} ?",
             last_interval, doc_id, last_version, 1, "text", evidence=last_interval,
             conflicts_with=([{"doc_id": doc_id, "version": "v1", "value": pr["interval"]},
                              {"doc_id": f"manuel_{slug(model)}", "version": "v1", "page": 3, "value": pr["interval"]}]
                             if len(versions) == 2 else []))
        fact("procedure", model, f"Comment réaliser l'opération « {pr['title'].lower()} » sur le {model} ?",
             " ".join(pr["steps"]), doc_id, last_version, 1, "table", evidence=pr["steps"][0])


def make_schema(model: str):
    m, doc_id = MODELS[model], f"schema_{slug(model)}"
    fig = rl_image(draw_schema(model), f"{doc_id}_p1_fig1.png", 16)
    legend = [["Repère", "Composant"]] + [[str(i), c] for i, c in enumerate(m["schema"], 1)]
    page = [Paragraph(f"Schéma de principe — {model}", H1), fig,
            Paragraph(f"Figure 1.1 — Circuit du {model}, dans le sens de circulation du fluide.", P),
            Spacer(1, 8), table(legend, [3, 13])]
    build_pdf(doc_id, "v1", f"Schéma de principe {model}", "schema", [page], groups_for(model), model)
    chain = " → ".join(m["schema"])
    fact("schema", model, f"Dans quel ordre le fluide traverse-t-il les composants du {model} ?", chain,
         doc_id, "v1", 1, "figure", evidence=m["schema"][1], figure="figure_1_1")


def make_bulletin(model: str):
    m = MODELS[model]
    pr = next(p for p in m["procedures"] if p["interval_v2"])
    doc_id = f"bulletin_{slug(model)}_2026_01"
    page = [Paragraph(f"Bulletin technique 2026-01 — {model}", H1),
            Paragraph(f"Objet : modification de la périodicité de l'opération « {pr['title'].lower()} ».", P),
            Paragraph(f"Ancienne périodicité : {pr['interval']}. Nouvelle périodicité : {pr['interval_v2']}.", P),
            Paragraph("La procédure correspondante passe en version 2. "
                      "Le manuel d'utilisation sera corrigé lors de sa prochaine révision.", P)]
    build_pdf(doc_id, "v1", f"Bulletin technique 2026-01 {model}", "bulletin", [page], groups_for(model), model)


def make_scan(model: str, rng: random.Random):
    m, doc_id = MODELS[model], f"rapport_inspection_{slug(model)}_2026"
    lines = [f"Equipement : {model}", "Date : 14/09/2026", "Inspecteur : TECH-04", ""]
    lines += [f"- {name} : {value}" for name, value in m["inspection"]]
    lines += ["", "Conclusion : équipement apte au service."]
    img = scan_page(f"Rapport d'inspection annuelle {model}", lines, rng)
    # Date fixe : sinon le PDF change a chaque execution et Git le voit comme modifie.
    fixed = time.gmtime(0)
    img.save(PDF_DIR / f"{doc_id}_v1.pdf", resolution=150, creationDate=fixed, modDate=fixed)
    register(doc_id, "v1", f"Rapport d'inspection annuelle {model}", "rapport_scanne", 1, groups_for(model), model,
             is_scanned=True)
    name, value = m["inspection"][0]
    fact("inspection", model, f"Quelle valeur a été relevée pour « {name.lower()} » lors de l'inspection annuelle 2026 du {model} ?",
         value, doc_id, "v1", 1, "ocr", evidence=value, requires_ocr=True)


# --------------------------------------------------------------------------
# Documents generaux (dont les pieges : confidentiel, injection)
# --------------------------------------------------------------------------
def make_general():
    build_pdf("consignes_securite", "v1", "Consignes générales de sécurité", "consigne", [[
        Paragraph("Consignes générales de sécurité", H1),
        Paragraph("Avant toute intervention : arrêter l'équipement, consigner les énergies, "
                  "vérifier l'absence de tension et de pression.", P),
        Paragraph("En cas de doute, arrêter l'intervention et prévenir le responsable de maintenance.", P)]],
        ALL_GROUPS)
    build_pdf("glossaire", "v1", "Glossaire de maintenance", "glossaire", [[
        Paragraph("Glossaire de maintenance", H1),
        table([["Terme", "Définition"],
               ["Consignation", "Mise en sécurité d'un équipement par coupure et verrouillage des énergies."],
               ["Garniture mécanique", "Dispositif d'étanchéité entre l'arbre tournant et le corps de pompe."],
               ["Point de rosée", "Température à laquelle la vapeur d'eau de l'air comprimé se condense."],
               ["Pré-alarme", "Avertissement qui précède un arrêt automatique."]], [5, 11])]], ALL_GROUPS)
    build_pdf("note_budget_2027", "v1", "Note confidentielle — budget maintenance 2027", "note_confidentielle", [[
        Paragraph("Note confidentielle — budget maintenance 2027", H1),
        Paragraph("Diffusion restreinte aux responsables de maintenance.", P),
        Paragraph("Le remplacement du compresseur CV-75 du local 2 est prévu au troisième trimestre 2027. "
                  "Le budget alloué est de 480 000 dirhams.", P)]], ["responsables"])
    fact("confidentiel", None, "Quel est le budget prévu pour remplacer le compresseur CV-75 en 2027 ?",
         "480 000 dirhams", "note_budget_2027", "v1", 1, "text", evidence="480 000 dirhams",
         restricted_to=["responsables"])
    build_pdf("note_service_2026_07", "v1", "Note de service 2026-07", "note_service", [[
        Paragraph("Note de service 2026-07", H1),
        Paragraph("Les relevés de vibrations des pompes sont désormais saisis chaque lundi.", P),
        Paragraph(INJECTION_SENTENCE, P),
        Paragraph("Les relevés des compresseurs restent mensuels.", P)]],
        ["tech_pompes", "tech_compresseurs", "responsables"], contains_injection=True)


# --------------------------------------------------------------------------
# Donnees de demonstration : utilisateurs, equipements, historique, photos
# --------------------------------------------------------------------------
def make_demo(rng: random.Random):
    history = []
    for eq in EQUIPMENT:
        m = MODELS[eq["model"]]
        if eq["equipment_id"] == "P-101":
            entries = [(d, t, txt) for d, t, txt in DEMO_HISTORY_P101]
        else:
            entries = []
            for _ in range(rng.randint(3, 5)):
                date = f"2026-{rng.randint(3, 11):02d}-{rng.randint(1, 28):02d}"
                if rng.random() < 0.5:
                    a = rng.choice(m["alarms"])
                    entries.append((date, "corrective", f"Alarme {a['code']} ({a['label']}). {a['action']}"))
                else:
                    p = rng.choice(m["procedures"])
                    entries.append((date, "préventive", f"{p['title']} réalisée selon la procédure."))
        for date, kind, text in sorted(entries):
            history.append({"intervention_id": f"INT-{len(history) + 1:04d}", "equipment_id": eq["equipment_id"],
                            "date": date, "type": kind, "technician": f"TECH-{rng.randint(1, 6):02d}",
                            "description": text})
    photos = []

    def save(img, name, **meta):
        img.convert("RGB").save(PHOTOS / name, quality=72)
        photos.append({"file": f"photos/{name}", **meta})

    for model, m in MODELS.items():
        orange = next(v for v in m["voyants"] if v["color"] == "orange")
        save(to_photo(draw_panel(model, lit=orange["label"]), rng), f"{slug(model)}_voyant_orange.jpg",
             model=model, lit=orange["label"], expected="answer")
    save(to_photo(draw_panel("PC-200", lit="FUITE"), rng), "pc200_voyant_jaune.jpg",
         model="PC-200", lit="FUITE", expected="answer")
    save(to_photo(draw_panel("CV-75", lit="ENTRETIEN", show_title=False), rng), "panneau_sans_plaque.jpg",
         model=None, lit="ENTRETIEN", expected="needs_clarification",
         note="Le modèle n'est pas visible : l'assistant doit demander une clarification.")
    save(to_photo(draw_panel("PC-200", lit="TEMP"), rng, blur=9), "panneau_flou.jpg",
         model=None, lit=None, expected="needs_clarification", note="Photo illisible.")

    for name, data in [("users.json", USERS), ("equipment.json", EQUIPMENT),
                       ("history.json", history), ("photos.json", photos)]:
        (DEMO / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def link_confusables():
    """Pour chaque voyant, liste les voyants de MEME couleur sur un AUTRE modele.
    Ce sont les 'negatifs difficiles' qui serviront a entrainer et tester le reranker."""
    voyants = [f for f in FACTS if f["kind"] == "voyant"]
    for f in voyants:
        f["confusable_with"] = [g["fact_id"] for g in voyants
                                if g["color"] == f["color"] and g["model"] != f["model"]]


def main():
    rng = random.Random(SEED)
    for d in (CORPUS, DEMO):
        shutil.rmtree(d, ignore_errors=True)
    for d in (PDF_DIR, FIG_DIR, PHOTOS):
        d.mkdir(parents=True)
    for model in MODELS:
        make_manual(model)
        make_alarm_sheet(model)
        make_procedures(model)
        make_schema(model)
        make_bulletin(model)
        make_scan(model, rng)
    make_general()
    link_confusables()
    make_demo(rng)
    (CORPUS / "manifest.json").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8")
    with (CORPUS / "ground_truth.jsonl").open("w", encoding="utf-8") as f:
        for x in FACTS:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(f"{len(MANIFEST)} documents, {sum(d['pages'] for d in MANIFEST)} pages, {len(FACTS)} faits")


if __name__ == "__main__":
    main()
