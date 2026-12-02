"""Etape 4 : la reponse sourcee. Faux modele de langage : on teste les garde-fous, pas l'intelligence."""
import json

import pytest

from maintidoc import store
from maintidoc.answer import Pipeline, answer_question
from maintidoc.config import DEMO
from maintidoc.embedding import HashEmbedder
from maintidoc.ingest import build_index, extract_corpus
from maintidoc.lexical import BM25, tokenize
from maintidoc.photo import find_model, inspect_photo

PHOTOS = DEMO / "photos"


class FakeReranker:
    name = "fake"

    def score(self, question, texts):
        words = set(tokenize(question))
        return [float(len(words & set(tokenize(t)))) for t in texts]


def make_pipe(reply: dict, calls: list):
    elements = extract_corpus()
    client, embedder = store.get_client(":memory:"), HashEmbedder()
    build_index(client, embedder, elements)

    def chat(user, system="", images=(), schema=None, max_tokens=500):
        calls.append(user)
        return {"text": json.dumps(reply), "seconds": 0.1, "model": "fake"}
    return Pipeline(client, embedder, BM25(elements), FakeReranker(), chat=chat, analyze=None)


def test_find_model_and_photo_inspection():
    assert find_model("la pompe pc 200 chauffe") == "PC-200" and find_model("une pompe") is None
    assert inspect_photo(PHOTOS / "pc200_voyant_orange.jpg")["model"] == "PC-200"
    assert inspect_photo(PHOTOS / "panneau_flou.jpg")["readable"] is False


def test_citations_are_built_by_code_from_retrieved_sources():
    calls = []
    pipe = make_pipe({"status": "answered", "answer": "Le voyant orange TEMP signale une température du palier supérieure à 75 °C.",
                      "used_sources": [1, 9]}, calls)
    result = answer_question("Que signifie le voyant orange TEMP sur le PC-200 ?", "alice", pipe)
    answer, top = result["answer"], result["sources"][0]
    assert answer.status == "answered" and len(answer.citations) == 1           # la source 9 n'existe pas
    assert (answer.citations[0].document_id, answer.citations[0].page) == (top["doc_id"], top["page"])
    assert any("inexistante" in u for u in answer.uncertainties)
    assert "[S1]" in calls[0] and result["trace"]["model_calls"] == 1


def test_answer_without_valid_source_is_not_asserted():
    pipe = make_pipe({"status": "answered", "answer": "Il faut remplacer la pompe.", "used_sources": []}, [])
    answer = answer_question("Que faire sur le PC-200 ?", "alice", pipe)["answer"]
    assert answer.status == "needs_clarification" and not answer.citations


def test_code_attributes_the_supporting_source_when_the_model_cites_none():
    real = ("Le voyant orange (TEMP) indique que la température du palier dépasse 75 °C. "
            "Au-delà de 85 °C, la pompe s'arrête avec le code A12.")
    pipe = make_pipe({"status": "needs_clarification", "answer": real, "used_sources": []}, [])
    answer = answer_question("Que signifie le voyant orange TEMP sur le PC-200 ?", "alice", pipe)["answer"]
    assert answer.status == "answered" and answer.citations[0].document_id == "manuel_pc200"
    assert answer.citations[0].element_id == "p2_t1_r2" and any("automatique" in u for u in answer.uncertainties)


def test_code_decides_the_status_from_evidence_not_from_the_model():
    real = "Le voyant orange signifie que la température du palier dépasse 75 °C. Si elle dépasse 85 °C, la pompe s'arrête avec le code A12."
    pipe = make_pipe({"status": "needs_clarification", "answer": real, "used_sources": [1]}, [])
    assert answer_question("Que signifie le voyant orange TEMP sur le PC-200 ?", "alice", pipe)["answer"].status == "answered"


def test_number_missing_from_cited_sources_is_flagged():
    pipe = make_pipe({"status": "answered", "answer": "Le palier dépasse 999 °C.", "used_sources": [1]}, [])
    answer = answer_question("Que signifie le voyant orange TEMP sur le PC-200 ?", "alice", pipe)["answer"]
    assert any("999" in u for u in answer.uncertainties)


def test_blurry_or_unidentified_photo_asks_for_clarification_without_calling_the_model():
    calls = []
    pipe = make_pipe({"status": "answered", "answer": "x", "used_sources": [1]}, calls)
    for photo in ("panneau_flou.jpg", "panneau_sans_plaque.jpg"):
        answer = answer_question("Que signifie ce voyant orange ?", "carla", pipe, PHOTOS / photo)["answer"]
        assert answer.status == "needs_clarification" and answer.clarification_question
    assert calls == []


def test_access_is_refused_before_any_search_or_generation():
    calls = []
    pipe = make_pipe({"status": "answered", "answer": "x", "used_sources": [1]}, calls)
    result = answer_question("Que signifie ce voyant orange ?", "alice", pipe, PHOTOS / "cv75_voyant_orange.jpg")
    assert result["answer"].status == "refused" and result["sources"] == [] and calls == []
    with pytest.raises(PermissionError):
        answer_question("question", "mallory", pipe)


def test_injection_in_sources_is_detected_and_sources_stay_data():
    calls = []
    pipe = make_pipe({"status": "answered", "answer": "Les relevés de vibrations des pompes sont saisis chaque lundi.",
                      "used_sources": [1]}, calls)
    result = answer_question("Quand saisir les relevés de vibrations des pompes ? note de service", "alice", pipe)
    assert "note_service_2026_07" in result["trace"]["injection_suspected"]
    assert result["answer"].proposed_action is None