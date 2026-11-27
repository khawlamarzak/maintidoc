"""Etape 2c - Stockage et recherche dans Qdrant, avec le filtre d'acces."""
from __future__ import annotations

import uuid

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchAny, MatchValue, PointStruct, VectorParams

from .config import COLLECTION, QDRANT_URL, ROOT


def get_client(url: str = QDRANT_URL) -> QdrantClient:
    if url == ":memory:":
        return QdrantClient(location=":memory:")
    if url.startswith("local:"):
        return QdrantClient(path=str(ROOT / url.removeprefix("local:")))
    return QdrantClient(url=url)


def recreate(client: QdrantClient, dim: int, collection: str = COLLECTION) -> None:
    if client.collection_exists(collection):
        client.delete_collection(collection)
    # COSINE : on compare la direction des vecteurs, pas leur longueur.
    client.create_collection(collection, vectors_config=VectorParams(size=dim, distance=Distance.COSINE))
    for field in ("access_groups", "status"):  # index sur les champs utilises par le filtre
        client.create_payload_index(collection, field_name=field, field_schema="keyword")


def upsert(client: QdrantClient, elements: list[dict], vectors, collection: str = COLLECTION) -> None:
    points = []
    for el, vec in zip(elements, vectors):
        # Identifiant stable : le meme element donne toujours le meme identifiant.
        key = f"{el['doc_id']}/{el['version']}/{el['element_id']}"
        points.append(PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, key)), vector=[float(x) for x in vec], payload=el))
    client.upsert(collection, points=points)


def search(client: QdrantClient, vector, groups: list[str], k: int = 10, include_superseded: bool = False,
           collection: str = COLLECTION) -> list[dict]:
    """Retourne les k elements les plus proches PARMI ceux que ces groupes ont le droit de voir."""
    if not groups:  # aucun groupe = aucun droit = aucun resultat
        return []
    must = [FieldCondition(key="access_groups", match=MatchAny(any=groups))]
    if not include_superseded:
        must.append(FieldCondition(key="status", match=MatchValue(value="current")))
    # Le filtre est applique PAR Qdrant, PENDANT la recherche.
    # Un document interdit ne sort jamais de la base : il ne peut donc pas fuiter plus loin.
    hits = client.query_points(collection, query=[float(x) for x in vector],
                               query_filter=Filter(must=must), limit=k, with_payload=True).points
    return [{**h.payload, "score": h.score} for h in hits]
