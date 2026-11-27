"""Etape 3b - Fusion RRF : melanger la recherche par sens et la recherche par mots.

Lancer :   python -m maintidoc.hybrid "Le PC-200 affiche A12, que dois-je faire ?" --user alice
"""
from __future__ import annotations

import argparse
from collections import defaultdict

from . import store
from .embedding import get_embedder
from .lexical import load_bm25
from .search import groups_of


def key_of(hit: dict) -> tuple:
    """L'adresse unique d'un element."""
    return (hit["doc_id"], hit["version"], hit["element_id"])


def rrf(lists: list[list[dict]], k: int = 60) -> list[dict]:
    """Reciprocal Rank Fusion. Chaque liste donne 1/(k + rang) points a chaque element. On additionne."""
    scores, found, ranks = defaultdict(float), {}, defaultdict(dict)
    for n, hits in enumerate(lists):
        for rank, hit in enumerate(hits, 1):
            scores[key_of(hit)] += 1 / (k + rank)   # on utilise le RANG, jamais le score d'origine
            found[key_of(hit)] = hit
            ranks[key_of(hit)][n] = rank
    ordered = sorted(scores, key=scores.get, reverse=True)
    return [{**found[key], "score": scores[key], "ranks": ranks[key]} for key in ordered]


def hybrid_search(question: str, groups: list[str], client, embedder, bm25, k: int = 10, depth: int = 30) -> list[dict]:
    dense = store.search(client, embedder.embed_query(question), groups, depth)   # liste 0 : par le sens
    lexical = bm25.search(question, groups, depth)                                # liste 1 : par les mots
    return rrf([dense, lexical])[:k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="carla")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    hits = hybrid_search(args.question, groups_of(args.user), store.get_client(), get_embedder(), load_bm25(), args.k)
    print(f"\n{'rang':5}{'sens':>5}{'mots':>5}  element")
    for i, h in enumerate(hits, 1):
        sens, mots = h["ranks"].get(0, "-"), h["ranks"].get(1, "-")
        print(f"{i:<5}{sens:>5}{mots:>5}  {h['doc_id']} {h['version']} | page {h['page']} | {h['element_id']} | {h['section'][:40]}")


if __name__ == "__main__":
    main()