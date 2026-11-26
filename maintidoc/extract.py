"""Etape 2a - Extraction : un PDF devient une liste d'ELEMENTS.

Un element = un morceau cherchable : un bloc de texte, un tableau, une ligne de tableau,
une figure, ou une page scannee lue par OCR.
Chaque element garde son adresse : document, version, page, element_id.
"""
from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from .config import CORPUS, INDEX

FOOTER_ZONE = 60  # points : on ignore le bas de page (pied de page repete)


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def ocr_page(page: pymupdf.Page) -> str:
    """Page scannee : on la transforme en image, puis Tesseract lit le texte."""
    import pytesseract
    from PIL import Image

    pix = page.get_pixmap(dpi=300)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    lang = "fra" if "fra" in pytesseract.get_languages() else "eng"
    if lang == "eng":
        print("  ! OCR : langue 'fra' absente, utilisation de 'eng' (les accents seront moins bons)")
    return pytesseract.image_to_string(img, lang=lang).strip()


def _text_blocks(page: pymupdf.Page):
    """Blocs de texte de la page : (y, texte, est_un_titre)."""
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0 or b["bbox"][1] > page.rect.height - FOOTER_ZONE:
            continue
        spans = [s for line in b["lines"] for s in line["spans"]]
        text = clean(" ".join(s["text"] for s in spans))
        if text:
            # Un titre est en gras et en gros caracteres.
            heading = "Bold" in spans[0]["font"] and spans[0]["size"] >= 13
            yield pymupdf.Rect(b["bbox"]), text, heading


def _table_rows(page: pymupdf.Page, table) -> list[list[str]]:
    """Lit chaque cellule par sa position. (table.extract() colle les mots entre eux sur ces PDF.)"""
    return [[clean(page.get_textbox(pymupdf.Rect(c) + (1, 1, -1, -1))) if c else "" for c in row.cells]
            for row in table.rows]


def extract_document(meta: dict) -> list[dict]:
    """meta = une entree de manifest.json. Retourne les elements du document."""
    elements: list[dict] = []
    base = {k: meta[k] for k in ("doc_id", "version", "title", "doc_type", "model", "family",
                                 "access_groups", "status", "is_scanned")}

    def add(page_no, element_id, element_type, section, text, **extra):
        elements.append({**base, "page": page_no, "element_id": element_id, "element_type": element_type,
                         "section": section, "text": text,
                         # Le texte envoye au modele d'embeddings : on ajoute le CONTEXTE devant.
                         # Sans lui, la ligne "TEMP ; orange" ne dit pas de quelle machine elle parle.
                         "search_text": f"{meta['title']} | {section}\n{text}", **extra})
        return elements[-1]

    with pymupdf.open(CORPUS / meta["file"]) as pdf:
        for page_no, page in enumerate(pdf, 1):
            if not page.get_text().strip():  # aucun texte : c'est un scan
                add(page_no, f"p{page_no}_ocr", "ocr", "Page scannée", ocr_page(page))
                continue

            tables = page.find_tables().tables
            table_rects = [pymupdf.Rect(t.bbox) for t in tables]
            items = [(r.y0, "text", (text, heading)) for r, text, heading in _text_blocks(page)
                     if not any(tr.contains(r.tl + (2, 2)) for tr in table_rects)]  # texte hors tableaux
            items += [(pymupdf.Rect(t.bbox).y0, "table", t) for t in tables]
            items += [(page.get_image_rects(img[0])[0].y0, "figure", img[0]) for img in page.get_images(full=True)]
            items.sort(key=lambda x: x[0])  # ordre de lecture : du haut vers le bas

            section, caption, buffer, last_fig = meta["title"], "", [], None
            prev_heading = False  # un titre long tient sur deux lignes : on les recolle
            n = {"s": 0, "t": 0, "f": 0}

            def flush():
                if buffer:
                    n["s"] += 1
                    add(page_no, f"p{page_no}_s{n['s']}", "text", section, " ".join(buffer))
                    buffer.clear()

            for _, kind, payload in items:
                was_heading, prev_heading = prev_heading, False
                if kind == "text":
                    text, heading = payload
                    if heading:
                        flush()
                        section = f"{section} {text}" if was_heading else text
                        prev_heading = True
                    elif text.startswith("Figure") and last_fig is not None:
                        last_fig["text"] = text  # la legende decrit la figure
                        last_fig["search_text"] = f"{meta['title']} | {last_fig['section']}\n{text}"
                        last_fig = None
                    elif text.startswith("Tableau"):
                        caption = text
                    else:
                        buffer.append(text)
                elif kind == "table":
                    flush()
                    n["t"] += 1
                    rows = _table_rows(page, payload)
                    header, body = rows[0], rows[1:]
                    tid = f"p{page_no}_t{n['t']}"
                    prefix = f"{caption} " if caption else ""
                    if len(header) <= 2:  # petit tableau : un seul element
                        add(page_no, tid, "table", section, prefix + "\n".join(": ".join(r) for r in body))
                    else:                 # grand tableau : un element par ligne
                        for i, row in enumerate(body, 1):
                            line = " ; ".join(f"{h}: {c}" for h, c in zip(header, row))
                            add(page_no, f"{tid}_r{i}", "table_row", section, prefix + line)
                    caption = ""
                else:  # figure
                    flush()
                    n["f"] += 1
                    fid = f"p{page_no}_f{n['f']}"
                    out = INDEX / "images" / f"{meta['doc_id']}_{meta['version']}_{fid}.png"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    pymupdf.Pixmap(pdf, payload).save(out)  # l'image originale reste disponible pour le VLM
                    last_fig = add(page_no, fid, "figure", section, f"Figure : {section}",
                                   image_path=str(out.relative_to(INDEX.parent.parent)))
            flush()
    return elements
