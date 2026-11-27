"""Etape 2 - Mesure de la recherche.   Lancer :   python -m maintidoc.evaluate

Pour chaque question de la verite terrain, on regarde a quel rang sort la bonne page.
C'est la mesure de reference "SANS reranker". On la comparera aux etapes suivantes.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from . import store
from .config import CORPUS, INDEX, ROOT
from .embedding import get_embedder
from .hybrid import hybrid_search
from .lexical import load_bm25
from .rerank import Reranker, rerank

ALL_GROUPS = ["tech_pompes", "tech_compresseurs", "responsables"]


def rank_of_good_page(hits: list[dict], fact: dict) -> int | None:
    """Rang de la bonne page (1 = premiere). Plusieurs elements d'une meme page comptent pour une seule page."""
    pages = []
    for h in hits:
        key = (h["doc_id"], h["version"], h["page"])
        if key not in pages:
            pages.append(key)
    good = (fact["doc_id"], fact["version"], fact["page"])
    return pages.index(good) + 1 if good in pages else None


def metrics(ranks: list[int | None]) -> dict:
    n = len(ranks)
    return {"n": n,
            # Recall@5 : la bonne page est-elle dans les 5 premieres ?
            "recall@5": round(sum(r is not None and r <= 5 for r in ranks) / n, 3),
            # MRR@10 : moyenne de 1/rang. Rang 1 -> 1 ; rang 2 -> 0,5 ; absente -> 0.
            "mrr@10": round(sum(1 / r for r in ranks if r is not None and r <= 10) / n, 3),
            # nDCG@5 : comme le MRR, mais la penalite du rang est plus douce (1/log2(rang+1)).
            "ndcg@5": round(sum(1 / math.log2(r + 1) for r in ranks if r is not None and r <= 5) / n, 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(CORPUS / "ground_truth.jsonl"))  # quel jeu de questions
    ap.add_argument("--out", default="retrieval_baseline.json")                 # ou ecrire le rapport
    ap.add_argument("--mode", default="dense", choices=["dense", "hybrid"])       # quelle recherche mesurer
    ap.add_argument("--rerank", action="store_true")                              # reclasser les 30 candidats
    args = ap.parse_args()
    facts = [json.loads(line) for line in Path(args.questions).read_text(encoding="utf-8").splitlines()]
    client, embedder = store.get_client(), get_embedder()
    bm25 = load_bm25() if args.mode == "hybrid" else None
    reranker = Reranker() if args.rerank else None
    by_kind, all_ranks, misses = defaultdict(list), [], []
    for f in facts:
        if args.mode == "hybrid":
            hits = hybrid_search(f["question"], ALL_GROUPS, client, embedder, bm25, k=30)
        else:
            hits = store.search(client, embedder.embed_query(f["question"]), ALL_GROUPS, k=30)
        if reranker:
            hits = rerank(f["question"], hits, reranker, k=30)
        r = rank_of_good_page(hits, f)
        by_kind[f["kind"]].append(r)
        all_ranks.append(r)
        if r is None or r > 5:
            misses.append({"fact_id": f["fact_id"], "question": f["question"], "rank": r,
                           "expected": f"{f['doc_id']} {f['version']} p{f['page']}",
                           "got": f"{hits[0]['doc_id']} {hits[0]['version']} p{hits[0]['page']}" if hits else None})
    info = json.loads((INDEX / "index_info.json").read_text())
    report = {"setup": f"recherche {args.mode}, " + (f"reranker {reranker.name}" if reranker else "sans reranker"), "index": info,
              "global": metrics(all_ranks), "par_type": {k: metrics(v) for k, v in by_kind.items()}, "echecs": misses}
    out = ROOT / "reports" / args.out
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Modele : {info['embed_model']}\n")
    print(f"{'type':24}{'n':>5}{'recall@5':>10}{'mrr@10':>9}{'ndcg@5':>9}")
    for kind, m in {**report["par_type"], "TOTAL": report["global"]}.items():
        print(f"{kind:24}{m['n']:>5}{m['recall@5']:>10}{m['mrr@10']:>9}{m['ndcg@5']:>9}")
    print(f"\n{len(misses)} question(s) ou la bonne page n'est pas dans les 5 premieres -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
