"""Etape 3 : recherche par mots, fusion RRF et reranker."""
import pytest

from maintidoc.hybrid import rrf
from maintidoc.ingest import extract_corpus
from maintidoc.lexical import BM25, tokenize
from maintidoc.rerank import rerank


def hit(name):
    return {"doc_id": name, "version": "v1", "element_id": "e"}


def test_tokenize_keeps_model_names_and_drops_stopwords():
    assert tokenize("Le PC-200 affiche A12, que dois-je faire ?") == ["pc-200", "affiche", "a12"]


def test_rrf_rewards_elements_found_by_both_searches():
    fused = rrf([[hit("a"), hit("b"), hit("c")], [hit("d"), hit("c"), hit("b")]])
    assert [h["doc_id"] for h in fused] == ["b", "c", "a", "d"]
    assert fused[0]["score"] == pytest.approx(1 / 62 + 1 / 63)


@pytest.fixture(scope="module")
def bm25():
    return BM25(extract_corpus())


def test_bm25_finds_the_exact_alarm_code(bm25):
    hits = bm25.search("Le PC-200 affiche A12, que dois-je faire ?", ["tech_pompes"], k=5)
    sections = [h["section"] for h in hits]
    assert any(s.startswith("A12") for s in sections) and not any(s.startswith("A01") for s in sections)


def test_bm25_respects_access_groups(bm25):
    hits = bm25.search("budget remplacement compresseur CV-75 2027", ["tech_pompes"], k=50)
    assert all("tech_pompes" in h["access_groups"] for h in hits)
    assert bm25.search("budget", [], k=5) == []


class FakeReranker:
    """Faux reranker pour les tests : la note = nombre de mots de la question presents dans le passage."""

    def score(self, question, texts):
        words = set(tokenize(question))
        return [float(len(words & set(tokenize(t)))) for t in texts]


def test_rerank_reorders_and_remembers_the_old_rank():
    hits = [{"search_text": "vidange huile"}, {"search_text": "vibrations excessives pompe"}]
    out = rerank("vibrations de la pompe", hits, FakeReranker(), k=2)
    assert [h["rank_before"] for h in out] == [2, 1] and out[0]["rerank_score"] == 2.0
    assert rerank("question", [], FakeReranker()) == []