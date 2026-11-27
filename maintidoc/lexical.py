"""Etape 3a - Recherche par MOTS EXACTS (BM25), ecrite a la main, sans bibliotheque.

Lancer :   python -m maintidoc.lexical "Le PC-200 affiche A12, que dois-je faire ?" --user alice

Les embeddings comparent le sens. Un code comme "A12" n'a pas de sens : il faut le retrouver tel quel.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import unicodedata
from collections import Counter

from .config import INDEX
from .search import groups_of

# Mots tres frequents qui n'aident pas a trouver un document.
STOPWORDS = set("a au aux ce ces d dans de des du elle en est et il je l la le les ma me mon n ne on ou par pas "
                "pour qu que qui s sa se ses son sur un une y ca dois faire fais faut quoi quel quelle".split())


def tokenize(text: str) -> list[str]:
    """ "Le PC-200 affiche A12 !"  ->  ["pc-200", "affiche", "a12"] """
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()  # enleve les accents
    words = re.findall(r"[a-z0-9]+(?:-[0-9]+)*", text)                                       # garde "pc-200" entier
    return [w for w in words if w not in STOPWORDS]


class BM25:
    def __init__(self, elements: list[dict], k1: float = 1.5, b: float = 0.75):
        self.elements = elements
        self.k1, self.b = k1, b
        # Pour chaque element : combien de fois chaque mot apparait.
        self.counts = [Counter(tokenize(e["search_text"])) for e in elements]

    def search(self, question: str, groups: list[str], k: int = 10, include_superseded: bool = False) -> list[dict]:
        # 1. Controle d'acces D'ABORD : on ne garde que les elements autorises.
        #    Les statistiques ci-dessous sont calculees sur eux seuls : rien ne fuit des documents interdits.
        allowed = [i for i, e in enumerate(self.elements)
                   if set(e["access_groups"]) & set(groups) and (include_superseded or e["status"] == "current")]
        if not allowed:
            return []
        n = len(allowed)
        avg_len = sum(sum(self.counts[i].values()) for i in allowed) / n

        scores = Counter()
        for word in set(tokenize(question)):
            df = sum(1 for i in allowed if word in self.counts[i])   # dans combien d'elements est ce mot ?
            if df == 0:
                continue
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))          # mot rare -> idf grand
            for i in allowed:
                tf = self.counts[i][word]                            # combien de fois dans CET element ?
                if tf:
                    length = sum(self.counts[i].values())
                    scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * length / avg_len))
        return [{**self.elements[i], "score": s} for i, s in scores.most_common(k)]


def load_bm25() -> BM25:
    lines = (INDEX / "elements.jsonl").read_text(encoding="utf-8").splitlines()
    return BM25([json.loads(line) for line in lines])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="carla")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    print(f"\nMots cherches : {tokenize(args.question)}\n")
    for i, h in enumerate(load_bm25().search(args.question, groups_of(args.user), args.k), 1):
        print(f"{i}. score {h['score']:.2f} | {h['doc_id']} {h['version']} | page {h['page']} | {h['element_id']} | {h['section'][:45]}")


if __name__ == "__main__":
    main()