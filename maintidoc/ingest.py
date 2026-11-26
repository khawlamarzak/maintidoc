"""Etape 2 - Ingestion complete.   Lancer :   python -m maintidoc.ingest

PDF -> elements -> vecteurs -> Qdrant
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

from . import store
from .config import COLLECTION, CORPUS, INDEX
from .embedding import get_embedder
from .extract import extract_document


def extract_corpus() -> list[dict]:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    elements = []
    for meta in manifest:
        elements += extract_document(meta)
    return elements


def build_index(client, embedder, elements: list[dict]) -> None:
    vectors = embedder.embed_documents([e["search_text"] for e in elements])
    store.recreate(client, embedder.dim)
    store.upsert(client, elements, vectors)


def main():
    INDEX.mkdir(parents=True, exist_ok=True)
    print("1/3 Extraction des PDF...")
    elements = extract_corpus()
    with (INDEX / "elements.jsonl").open("w", encoding="utf-8") as f:
        for e in elements:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print("   ", dict(Counter(e["element_type"] for e in elements)))

    print("2/3 Calcul des embeddings...")
    embedder = get_embedder()
    print("3/3 Ecriture dans Qdrant...")
    build_index(store.get_client(), embedder, elements)

    # Fiche d'identite de l'index : quel modele, quel corpus. Utile pour tracer chaque experience.
    info = {"collection": COLLECTION, "embed_model": embedder.name, "dim": embedder.dim, "elements": len(elements),
            "corpus_sha256": hashlib.sha256((CORPUS / "manifest.json").read_bytes()).hexdigest()[:16]}
    (INDEX / "index_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"{len(elements)} elements indexes avec {embedder.name} (dimension {embedder.dim})")


if __name__ == "__main__":
    main()
