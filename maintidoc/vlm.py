"""Etape 4a - Parler au modele vision-langage (Qwen2.5-VL) via Ollama, en HTTP brut, sans SDK.

Lancer :   python -m maintidoc.vlm data/demo/photos/pc200_voyant_orange.jpg
"""
from __future__ import annotations

import base64
import io
import json
import sys
import urllib.request

import yaml
from PIL import Image

from .config import OLLAMA_URL, PROMPTS, VLM_MODEL
from .schemas import PhotoAnalysis

MAX_IMAGE_SIDE = 640    # limite sur la taille des images (budget du prototype)
TIMEOUT = 300           # secondes


def load_prompt(name: str) -> dict:
    """Les prompts sont des fichiers versionnes dans Git, pas du texte cache dans le code."""
    return yaml.safe_load((PROMPTS / f"{name}.yaml").read_text(encoding="utf-8"))


def encode_image(path) -> str:
    """Reduit l'image puis la transforme en texte base64, le format attendu par Ollama."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode()


def chat(user: str, system: str = "", images: list = (), schema: dict | None = None, max_tokens: int = 500) -> dict:
    """Un appel au modele. `schema` force la sortie a respecter une forme JSON precise."""
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": user, "images": [encode_image(p) for p in images]})
    body = {"model": VLM_MODEL, "messages": messages, "stream": False,
            "options": {"temperature": 0, "num_predict": max_tokens}}   # temperature 0 : reponse stable
    if schema:
        body["format"] = schema
    request = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        data = json.load(response)
    return {"text": data["message"]["content"], "seconds": round(data.get("total_duration", 0) / 1e9, 1),
            "model": VLM_MODEL}


def analyze_photo(path) -> tuple[PhotoAnalysis, dict]:
    """Photo -> observations structurees. Retourne aussi les infos de l'appel (duree, modele, prompt)."""
    prompt = load_prompt("visual_analysis_v1")
    out = chat(prompt["user"], prompt["system"], images=[path], schema=PhotoAnalysis.model_json_schema())
    analysis = PhotoAnalysis.model_validate_json(out["text"])   # Pydantic refuse toute sortie mal formee
    return analysis, {"seconds": out["seconds"], "model": out["model"], "prompt": prompt["version"]}


if __name__ == "__main__":
    analysis, info = analyze_photo(sys.argv[1])
    print(analysis.model_dump_json(indent=2))
    print(info)