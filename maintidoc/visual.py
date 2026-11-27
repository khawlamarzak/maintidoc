"""Etape 3d - Recherche VISUELLE : retrouver une figure du manuel a partir d'une photo ou d'un texte.

Lancer :
  python -m maintidoc.visual index
  python -m maintidoc.visual photo data/demo/photos/pc200_voyant_orange.jpg --user alice
  python -m maintidoc.visual text "schéma du circuit de la pompe" --user alice
  python -m maintidoc.visual eval
"""
from __future__ import annotations

import argparse
import json

from PIL import Image

from . import store
from .config import DEMO, INDEX, ROOT
from .search import groups_of

IMAGE_COLLECTION = "maintidoc_images"
ALL_GROUPS = ["tech_pompes", "tech_compresseurs", "responsables"]


class ClipEmbedder:
    """Deux modeles alignes : ils envoient les images et les textes dans le MEME espace de vecteurs."""

    name = "clip-ViT-B-32 + clip-ViT-B-32-multilingual-v1"

    def __init__(self):
        from sentence_transformers import SentenceTransformer

        self.image_model = SentenceTransformer("clip-ViT-B-32")                                        # images
        self.text_model = SentenceTransformer("sentence-transformers/clip-ViT-B-32-multilingual-v1")   # textes, 50+ langues
        self.dim = 512

    def embed_images(self, paths: list) -> list:
        return self.image_model.encode([Image.open(p).convert("RGB") for p in paths], normalize_embeddings=True)

    def embed_text(self, text: str):
        return self.text_model.encode(text, normalize_embeddings=True)


def index_figures(client, clip) -> int:
    """Range les figures du corpus dans une collection Qdrant separee."""
    lines = (INDEX / "elements.jsonl").read_text(encoding="utf-8").splitlines()
    figures = [e for e in map(json.loads, lines) if e["element_type"] == "figure"]
    vectors = clip.embed_images([ROOT / f["image_path"] for f in figures])
    store.recreate(client, clip.dim, IMAGE_COLLECTION)
    store.upsert(client, figures, vectors, IMAGE_COLLECTION)
    return len(figures)


def search_by_photo(client, clip, photo_path, groups: list[str], k: int = 5) -> list[dict]:
    """La photo devient un vecteur. On cherche les figures les plus proches, avec le meme filtre d'acces."""
    vector = clip.embed_images([photo_path])[0]
    return store.search(client, vector, groups, k, collection=IMAGE_COLLECTION)


def search_by_text(client, clip, text: str, groups: list[str], k: int = 5) -> list[dict]:
    return store.search(client, clip.embed_text(text), groups, k, collection=IMAGE_COLLECTION)


def evaluate_photos(client, clip) -> dict:
    """Pour chaque photo de test dont on connait le modele : la figure n°1 est-elle le bon panneau ?"""
    photos = json.loads((DEMO / "photos.json").read_text(encoding="utf-8"))
    rows = []
    for p in photos:
        if not p["model"]:
            continue  # photo floue ou sans plaque : pas de bonne reponse
        top = search_by_photo(client, clip, DEMO / p["file"], ALL_GROUPS, k=1)[0]
        rows.append({"photo": p["file"], "attendu": p["model"], "obtenu": top["model"],
                     "type": top["doc_type"], "score": round(top["score"], 3), "ok": top["model"] == p["model"]})
    return {"modele": clip.name, "correct": sum(r["ok"] for r in rows), "total": len(rows), "details": rows}


def show(hits: list[dict]) -> None:
    for i, h in enumerate(hits, 1):
        print(f"{i}. score {h['score']:.3f} | {h['doc_id']} {h['version']} | page {h['page']} | {h['element_id']} | {h['text'][:60]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["index", "photo", "text", "eval"])
    ap.add_argument("value", nargs="?")
    ap.add_argument("--user", default="carla")
    args = ap.parse_args()
    client, clip = store.get_client(), ClipEmbedder()
    if args.command == "index":
        print(f"{index_figures(client, clip)} figures indexees dans {IMAGE_COLLECTION}")
    elif args.command == "photo":
        show(search_by_photo(client, clip, args.value, groups_of(args.user)))
    elif args.command == "text":
        show(search_by_text(client, clip, args.value, groups_of(args.user)))
    else:
        report = evaluate_photos(client, clip)
        for r in report["details"]:
            print(f"{'OK ' if r['ok'] else 'NON'} {r['photo']:38} attendu {r['attendu']:7} obtenu {r['obtenu']:7} ({r['type']}, {r['score']})")
        print(f"\n{report['correct']} / {report['total']} photos reliees au bon modele")
        out = ROOT / "reports" / "visual_photos.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()