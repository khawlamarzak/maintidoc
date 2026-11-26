"""Ouvrir la boite : la recherche vectorielle SANS Qdrant, avec numpy seulement.

Lancer :   python learn/02_recherche_a_la_main.py
(avec EMBED_MODEL=hash pour essayer sans telecharger le modele)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maintidoc.embedding import get_embedder  # noqa: E402

documents = [
    "PC-200 : le voyant orange TEMP signale que la température du palier dépasse 75 °C.",
    "CV-75 : le voyant orange ENTRETIEN signale que la maintenance préventive est due.",
    "La vidange de l'huile des paliers se fait toutes les 1500 heures.",
]
question = "Le palier de ma pompe PC-200 chauffe, quel voyant s'allume ?"

embedder = get_embedder()
doc_vectors = embedder.embed_documents(documents)   # --- le travail du modele : texte -> vecteur
q_vector = embedder.embed_query(question)           # --- le travail du modele

print("Un vecteur, c'est :", doc_vectors.shape[1], "nombres. Les 5 premiers :", doc_vectors[0][:5].round(3))

# --- Le travail de Qdrant, a la main : un produit scalaire par document, puis un tri.
# Les vecteurs sont de longueur 1, donc produit scalaire = similarite cosinus.
scores = doc_vectors @ q_vector
for i in scores.argsort()[::-1]:
    print(f"{scores[i]:.3f}  {documents[i]}")
