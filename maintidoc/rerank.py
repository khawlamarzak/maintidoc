"""Etape 3c - Reranker : relire les meilleurs candidats avec la question, et les reclasser.

Lancer :   python -m maintidoc.rerank "La PC-200 tremble énormément, d'où ça peut venir ?" --user alice
"""
from __future__ import annotations

import argparse

from . import store
from .config import RERANK_MODEL
from .embedding import get_embedder
from .hybrid import hybrid_search
from .lexical import load_bm25
from .search import groups_of


class Reranker:
    def __init__(self, name: str = RERANK_MODEL):
        from sentence_transformers import CrossEncoder

        self.name = name
        self.model = CrossEncoder(name, max_length=512)

    def score(self, question: str, texts: list[str]) -> list[float]:
        """Une note par passage. Le modele lit la question ET le passage ensemble."""
        return [float(s) for s in self.model.predict([(question, t) for t in texts])]


def rerank(question: str, hits: list[dict], reranker, k: int = 10) -> list[dict]:
    """Reclasse les candidats. Le reranker ne cherche pas : il ne voit que les `hits` qu'on lui donne."""
    if not hits:
        return []
    scores = reranker.score(question, [h["search_text"] for h in hits])
    scored = [{**h, "rerank_score": s, "rank_before": i} for i, (h, s) in enumerate(zip(hits, scores), 1)]
    return sorted(scored, key=lambda h: h["rerank_score"], reverse=True)[:k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="carla")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    candidates = hybrid_search(args.question, groups_of(args.user), store.get_client(), get_embedder(), load_bm25(), k=30)
    print(f"\n{'rang':5}{'avant':>6}{'note':>8}  element")
    for i, h in enumerate(rerank(args.question, candidates, Reranker(), args.k), 1):
        print(f"{i:<5}{h['rank_before']:>6}{h['rerank_score']:>8.3f}  {h['doc_id']} {h['version']} | page {h['page']} | {h['element_id']} | {h['section'][:40]}")


if __name__ == "__main__":
    main()