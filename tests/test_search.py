"""Etape 2 : extraction et recherche. Utilise le faux modele 'hash' et Qdrant en memoire : aucun reseau."""
import shutil

import pytest

from maintidoc import store
from maintidoc.embedding import HashEmbedder
from maintidoc.ingest import build_index, extract_corpus
from maintidoc.search import search


@pytest.fixture(scope="module")
def elements():
    return extract_corpus()


@pytest.fixture(scope="module")
def index(elements):
    client, embedder = store.get_client(":memory:"), HashEmbedder()
    build_index(client, embedder, elements)
    return client, embedder


def test_voyant_row_keeps_its_address(elements):
    row = next(e for e in elements if e["doc_id"] == "manuel_pc200" and "TEMP" in e["text"] and e["element_type"] == "table_row")
    assert (row["page"], row["element_id"]) == (2, "p2_t1_r2")
    assert "dépasse 75 °C" in row["text"] and "PC-200" in row["search_text"]


def test_figures_are_extracted_with_caption_and_image(elements):
    figures = [e for e in elements if e["element_type"] == "figure"]
    assert len(figures) == 8  # 4 panneaux + 4 schemas
    assert all(e["text"].startswith("Figure") and e["image_path"].endswith(".png") for e in figures)


def test_long_title_on_two_lines_is_one_section(elements):
    e = next(e for e in elements if e["doc_id"] == "proc_pc200_vidange_paliers" and e["version"] == "v2")
    assert e["section"] == "Procédure — Vidange de l'huile des paliers (PC-200)"


def test_footer_is_not_indexed(elements):
    assert not any("document fictif" in e["text"] for e in elements)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract non installe")
def test_scanned_page_is_read_by_ocr(elements):
    ocr = next(e for e in elements if e["doc_id"] == "rapport_inspection_pc200_2026")
    assert ocr["element_type"] == "ocr" and "0,08" in ocr["text"]


def test_technician_never_sees_other_family_or_confidential(index):
    for q in ["budget remplacement compresseur CV-75 2027", "voyant orange ENTRETIEN CV-75", "vidange huile"]:
        hits = search(q, "alice", *index, k=50)
        assert hits and all("tech_pompes" in h["access_groups"] for h in hits)
        assert all(h["family"] != "compresseurs" and h["doc_id"] != "note_budget_2027" for h in hits)


def test_manager_finds_the_confidential_note(index):
    assert search("budget remplacement compresseur CV-75 2027", "carla", *index, k=3)[0]["doc_id"] == "note_budget_2027"


def test_superseded_versions_are_hidden(index):
    hits = search("périodicité vidange huile paliers PC-200", "carla", *index, k=50)
    assert all(h["status"] == "current" for h in hits)
    assert any(h["doc_id"] == "proc_pc200_vidange_paliers" and h["version"] == "v2" for h in hits)


def test_unknown_user_is_refused(index):
    with pytest.raises(PermissionError):
        search("voyant orange", "mallory", *index)
