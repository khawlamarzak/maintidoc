"""Etape 4b - Examiner la photo AVANT d'appeler le gros modele : nettete, puis lecture du modele d'equipement.

On commence par les outils rapides (calcul, OCR). Le modele de vision n'est appele que si l'OCR echoue.
"""
from __future__ import annotations

import json
import re

import numpy as np
from PIL import Image, ImageFilter

from .config import CORPUS

SHARPNESS_MIN = 300.0   # mesure sur nos photos : nette > 1300, floue ~ 23


def known_models() -> dict[str, str]:
    """{"PC-200": "pompes", ...} : les equipements couverts par le corpus."""
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    return {d["model"]: d["family"] for d in manifest if d["model"]}


def find_model(text: str) -> str | None:
    """Cherche un nom de modele connu dans un texte. "pc 200" et "PC-200" sont reconnus."""
    flat = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    for model in sorted(known_models(), key=len, reverse=True):
        if re.sub(r"[^A-Z0-9]", "", model) in flat:
            return model
    return None


def sharpness(img: Image.Image) -> float:
    """Une image nette a des contours marques. On mesure la variation des contours."""
    edges = img.convert("L").filter(ImageFilter.FIND_EDGES)
    return float(np.asarray(edges, dtype=np.float32).var())


def ocr(img: Image.Image) -> str:
    import pytesseract

    big = img.resize((img.width * 2, img.height * 2))
    lang = "fra" if "fra" in pytesseract.get_languages() else "eng"
    texts = [pytesseract.image_to_string(big, lang=lang, config=cfg) for cfg in ("", "--psm 11")]
    return " ".join(" ".join(texts).split())


def inspect_photo(path, analyze=None) -> dict:
    """analyze = fonction du modele de vision (vlm.analyze_photo). Utilisee seulement en secours."""
    img = Image.open(path).convert("RGB")
    info = {"sharpness": round(sharpness(img), 1), "readable": True, "model": None, "method": None,
            "ocr_text": "", "model_calls": 0}
    if info["sharpness"] < SHARPNESS_MIN:
        info["readable"] = False          # photo floue : inutile d'aller plus loin
        return info
    info["ocr_text"] = ocr(img)
    info["model"] = find_model(info["ocr_text"])
    if info["model"]:
        info["method"] = "ocr"
    elif analyze:                         # secours : le modele de vision essaie de lire la plaque
        analysis, _ = analyze(path)
        info["model_calls"] = 1
        info["model"] = find_model(analysis.equipment_model or "")
        info["method"] = "vlm" if info["model"] else None
    return info