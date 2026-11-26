"""Etape 2 - Recherche.   Lancer :   python -m maintidoc.search "ma question" --user alice"""
from __future__ import annotations

import argparse
import json

from . import store
from .config import DEMO
from .embedding import get_embedder


def groups_of(user_id: str) -> list[str]:
    users = {u["user_id"]: u for u in json.loads((DEMO / "users.json").read_text(encoding="utf-8"))}
    if user_id not in users:
        raise PermissionError(f"Utilisateur inconnu : {user_id}")
    return users[user_id]["groups"]


def search(question: str, user_id: str, client, embedder, k: int = 5) -> list[dict]:
    groups = groups_of(user_id)                 # 1. qui demande, et que peut-il voir ?
    vector = embedder.embed_query(question)     # 2. la question devient un vecteur
    return store.search(client, vector, groups, k)  # 3. Qdrant cherche parmi les documents autorises


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="carla")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args()
    hits = search(args.question, args.user, store.get_client(), get_embedder(), args.k)
    print(f"\nQuestion : {args.question}\nUtilisateur : {args.user} {groups_of(args.user)}\n")
    for i, h in enumerate(hits, 1):
        print(f"{i}. score {h['score']:.3f} | {h['doc_id']} {h['version']} | page {h['page']} | {h['element_id']} ({h['element_type']})")
        print(f"   {h['text'][:160]}")
    if not hits:
        print("Aucun resultat accessible.")


if __name__ == "__main__":
    main()
