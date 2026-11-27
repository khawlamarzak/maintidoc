"""Etape 3 : recherche visuelle. Faux modele : aucune image n'est 'comprise', on teste la logique et l'acces."""
import json

import numpy as np
import pytest
from PIL import Image

from maintidoc import store, visual
from maintidoc.config import DEMO, INDEX
from maintidoc.ingest import extract_corpus


class FakeClip:
    """Faux CLIP : le vecteur est l'image reduite a 8x8 pixels."""

    name, dim = "fake", 192

    def embed_images(self, paths):
        vecs = [np.asarray(Image.open(p).convert("RGB").resize((8, 8)), dtype=np.float32).ravel() for p in paths]
        return np.stack([v / np.linalg.norm(v) for v in vecs])


@pytest.fixture(scope="module")
def index():
    INDEX.mkdir(parents=True, exist_ok=True)
    with (INDEX / "elements.jsonl").open("w", encoding="utf-8") as f:   # l'indexation lit ce fichier
        for e in extract_corpus():
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    client, clip = store.get_client(":memory:"), FakeClip()
    assert visual.index_figures(client, clip) == 8
    return client, clip


def test_photo_search_respects_access_groups(index):
    photo = DEMO / "photos" / "cv75_voyant_orange.jpg"
    alice = visual.search_by_photo(*index, photo, ["tech_pompes"], k=10)
    assert len(alice) == 4 and all(h["family"] == "pompes" for h in alice)   # 2 panneaux + 2 schemas de pompes
    assert visual.search_by_photo(*index, photo, [], k=10) == []


def test_photo_evaluation_counts_only_photos_with_a_known_model(index):
    report = visual.evaluate_photos(*index)
    assert report["total"] == 5 and 0 <= report["correct"] <= 5