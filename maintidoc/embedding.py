"""Etape 2b - Embeddings : un texte devient un vecteur (une liste de nombres).

Deux textes de sens proche donnent deux vecteurs proches.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

import numpy as np

from .config import EMBED_MODEL


class Embedder:
    """Le vrai modele (BGE-M3 par defaut), charge avec sentence-transformers."""

    def __init__(self, name: str = EMBED_MODEL):
        from sentence_transformers import SentenceTransformer

        self.name = name
        self.model = SentenceTransformer(name)
        self.model.max_seq_length = 512
        self.dim = self.model.get_sentence_embedding_dimension()
        # Les modeles E5 demandent un prefixe different pour la question et pour le document.
        self.q_prefix, self.d_prefix = ("query: ", "passage: ") if "e5" in name.lower() else ("", "")

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        return self.model.encode([self.d_prefix + t for t in texts], normalize_embeddings=True,
                                 batch_size=8, show_progress_bar=True)

    def embed_query(self, text: str) -> np.ndarray:
        return self.model.encode(self.q_prefix + text, normalize_embeddings=True)


class HashEmbedder:
    """FAUX modele, pour les tests uniquement. Il compte les mots, il ne comprend pas le sens.
    Avantage : instantane, aucun telechargement, toujours le meme resultat."""

    name, dim = "hash", 512

    def _vec(self, text: str) -> np.ndarray:
        text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
        v = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"\w+", text):
            v[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim] += 1.0
        return v / (np.linalg.norm(v) or 1.0)

    def embed_documents(self, texts):
        return np.stack([self._vec(t) for t in texts])

    def embed_query(self, text):
        return self._vec(text)


def get_embedder(name: str = EMBED_MODEL):
    return HashEmbedder() if name == "hash" else Embedder(name)
