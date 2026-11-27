"""Chemins et reglages. Tout ce qui change selon la machine passe par des variables d'environnement."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus"
DEMO = ROOT / "data" / "demo"
INDEX = ROOT / "data" / "index"          # tout ce que l'ingestion produit

# Qdrant : "http://localhost:6333" (Docker), "local:chemin" (fichier, sans Docker), ":memory:" (tests)
QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION = "maintidoc_text"

# Modele d'embeddings. "hash" = faux modele, reserve aux tests (aucun telechargement).
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-m3")

# Reranker : un petit modele multilingue (licence Apache 2.0), entraine sur mMARCO (14 langues dont le francais).
RERANK_MODEL = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")