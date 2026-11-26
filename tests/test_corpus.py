"""Verifie que la verite terrain est vraie : chaque preuve est bien sur la page citee.

Lancer :   pytest -q
"""
import json
import re
from pathlib import Path

import pymupdf as fitz

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"
MANIFEST = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
FACTS = [json.loads(line) for line in (CORPUS / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines()]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def page_text(doc_id: str, version: str, page: int) -> str:
    with fitz.open(CORPUS / "pdf" / f"{doc_id}_{version}.pdf") as pdf:
        return norm(pdf[page - 1].get_text())


def test_corpus_size_matches_the_brief():
    assert 30 <= len(MANIFEST) <= 50
    assert {d["family"] for d in MANIFEST if d["family"]} == {"pompes", "compresseurs"}


def test_every_document_has_access_groups_and_a_file():
    for d in MANIFEST:
        assert d["access_groups"], d["doc_id"]
        assert (CORPUS / d["file"]).exists(), d["file"]


def test_every_text_fact_is_really_on_the_cited_page():
    for f in FACTS:
        if f.get("requires_ocr"):
            continue
        assert norm(f["evidence"]) in page_text(f["doc_id"], f["version"], f["page"]), f["fact_id"]


def test_scanned_documents_have_no_extractable_text():
    scans = [d for d in MANIFEST if d["is_scanned"]]
    assert len(scans) == 4
    for d in scans:
        assert page_text(d["doc_id"], d["version"], 1) == ""


def test_traps_are_present():
    assert sum(d["contains_injection"] for d in MANIFEST) == 1
    assert sum(d["status"] == "superseded" for d in MANIFEST) == 4
    assert [d["doc_id"] for d in MANIFEST if d["access_groups"] == ["responsables"]] == ["note_budget_2027"]
    orange = [f for f in FACTS if f["kind"] == "voyant" and f["color"] == "orange"]
    assert len(orange) == 4 and all(len(f["confusable_with"]) == 3 for f in orange)
