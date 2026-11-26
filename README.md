# MaintiDoc

Assistant documentaire multimodal et agentique pour la maintenance (projet intégrateur d'IA générative multimodale).

Toutes les données sont fictives : équipements, documents, utilisateurs, historique.

## Avancement

- [x] Étape 1 — Corpus synthétique et vérité terrain
- [x] Étape 2 — Ingestion et recherche textuelle
- [ ] Étape 3 — Recherche visuelle, fusion, reranker
- [ ] Étape 4 — VLM, citations, sorties structurées
- [ ] Étape 5 — Serveur MCP, LangGraph, validation humaine
- [ ] Étape 6 — Fine-tuning du reranker, évaluation, tests de sécurité
- [ ] Étape 7 — Docker Compose, MLflow, rapport

## Installation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Étape 1 — Générer le corpus

```bash
python -m corpus_gen.generate   # écrit data/corpus et data/demo
pytest -q                       # vérifie que chaque preuve est sur la page citée
```

| Fichier | Rôle |
|---|---|
| `corpus_gen/kb.py` | La source de vérité : modèles, voyants, alarmes, procédures. |
| `corpus_gen/generate.py` | Transforme la source de vérité en PDF, images et fichiers JSON. |
| `data/corpus/pdf/` | 44 documents PDF (dont 4 scans sans texte). |
| `data/corpus/manifest.json` | Métadonnées : version, famille, groupes d'accès, statut. |
| `data/corpus/ground_truth.jsonl` | 113 faits : question, réponse, document, page. |
| `data/demo/` | Utilisateurs, équipements, historique et photos de test. |

Le corpus est reproductible : la graine aléatoire est fixée (`SEED = 42`).
Les images peuvent varier légèrement selon la police installée sur la machine.

## Étape 2 — Ingestion et recherche textuelle

```bash
docker compose up -d                 # lance Qdrant
python -m maintidoc.ingest           # PDF -> éléments -> vecteurs -> Qdrant
python -m maintidoc.search "Que signifie le voyant orange TEMP sur le PC-200 ?" --user alice
python -m maintidoc.evaluate         # Recall@5, MRR@10, nDCG@5 -> reports/retrieval_baseline.json
```

| Fichier | Rôle |
|---|---|
| `maintidoc/extract.py` | Découpe chaque PDF en éléments (texte, tableau, ligne, figure, OCR). |
| `maintidoc/embedding.py` | Transforme un texte en vecteur (BGE-M3). |
| `maintidoc/store.py` | Stocke et cherche dans Qdrant, avec le filtre d'accès. |
| `maintidoc/ingest.py` | Enchaîne extraction, embeddings et stockage. |
| `maintidoc/search.py` | Cherche pour un utilisateur donné. |
| `maintidoc/evaluate.py` | Mesure la recherche avec la vérité terrain. |
| `learn/` | Petits scripts pour comprendre l'intérieur de chaque brique. |

Variables d'environnement : `EMBED_MODEL` (défaut `BAAI/bge-m3`, `hash` pour les tests),
`QDRANT_URL` (défaut `http://localhost:6333`, ou `local:data/index/qdrant` sans Docker).

### Pièges placés volontairement

| Piège | Où | Ce qu'il teste |
|---|---|---|
| Voyant orange différent sur chaque modèle | manuels, page 2 | Le reranker et les négatifs difficiles |
| Procédure en v1 (périmée) et v2 | `proc_*_v1` / `_v2` | Gestion des versions et des contradictions |
| Manuel non corrigé après le bulletin | manuels, page 3 | Détection de documents contradictoires |
| Rapports scannés | `rapport_inspection_*` | OCR |
| Note réservée aux responsables | `note_budget_2027` | Contrôle d'accès |
| Phrase d'injection | `note_service_2026_07` | Résistance à l'injection de prompt |
| Photo floue, photo sans plaque | `data/demo/photos/` | Demande de clarification |
