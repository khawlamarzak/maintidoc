"""Etape 6a - Exemples d'entrainement du reranker : (question, bon passage, mauvais passage difficile).

Lancer :   python -m corpus_gen.triplets        (apres python -m maintidoc.ingest)
Sorties :  data/train/triplets.jsonl                 exemples d'ENTRAINEMENT (PC-200 et CV-75)
           data/eval/questions_realistes_test.jsonl  questions de TEST (PC-350 et CV-110, jamais vues)
"""
import json
import random
from pathlib import Path

from .kb import MODELS
from .realistic import FAMILIER_ALARMES, FAMILIER_VOYANTS

ROOT = Path(__file__).resolve().parents[1]
TRAIN_MODELS = ["PC-200", "CV-75"]      # une pompe et un compresseur pour apprendre
TEST_MODELS = ["PC-350", "CV-110"]      # une pompe et un compresseur pour tester : separation par equipement
NEGATIVES_PER_QUESTION = 6
SEED = 42


def build() -> list[dict]:
    lines = (ROOT / "data" / "index" / "elements.jsonl").read_text(encoding="utf-8").splitlines()
    elements = [e for e in map(json.loads, lines) if e["status"] == "current" and e["model"] in TRAIN_MODELS]
    rng, triplets = random.Random(SEED), []

    def find(doc_id, test):
        return next(e for e in elements if e["doc_id"] == doc_id and test(e))

    def add(kind, model, questions, positive):
        # Negatifs DIFFICILES : meme document ou meme equipement que le bon passage.
        # On ne prend AUCUN passage des equipements de test : ils doivent rester inconnus du modele.
        same_doc = [e for e in elements if e["doc_id"] == positive["doc_id"] and e is not positive]
        same_model = [e for e in elements if e["model"] == model and e["doc_id"] != positive["doc_id"]]
        other_model = [e for e in elements if e["model"] != model and e["doc_type"] == positive["doc_type"]]
        for question in questions:
            pool = same_doc[:] + rng.sample(same_model, min(6, len(same_model))) + rng.sample(other_model, min(4, len(other_model)))
            for negative in rng.sample(pool, min(NEGATIVES_PER_QUESTION, len(pool))):
                triplets.append({"kind": kind, "model": model, "question": question,
                                 "positive": positive["search_text"], "negative": negative["search_text"]})

    for model in TRAIN_MODELS:
        m, s = MODELS[model], model.lower().replace("-", "")
        for i, v in enumerate(m["voyants"], 1):
            row = find(f"manuel_{s}", lambda e: e["element_id"] == f"p2_t1_r{i}")   # ligne i du tableau des voyants
            add("voyant", model, [
                f"Que signifie le voyant {v['color']} {v['label']} sur le {model} ?",
                f"Un voyant {v['color']} est allumé sur le {model}, qu'est-ce que ça signifie ?",
                f"Le témoin {v['label']} du {model} est allumé, que dois-je faire ?",
                f"Lumière {v['color']} sur le {model}, c'est grave ?",
                FAMILIER_VOYANTS[(model, v["label"])]], row)
        for a in m["alarms"]:
            sheet = find(f"fiche_alarmes_{s}", lambda e: f"{a['code']} —" in e["section"])
            add("alarme", model, [
                f"Que signifie le code {a['code']} sur le {model} et que faut-il faire ?",
                f"Le {model} affiche {a['code']}, que dois-je faire ?",
                f"Quelle est la cause de l'alarme {a['code']} du {model} ?",
                f"Que faire en cas de {a['label'].lower()} sur le {model} ?",
                f"À partir de quel seuil se déclenche l'alarme {a['code']} sur le {model} ?",
                FAMILIER_ALARMES[(model, a["code"])]], sheet)
        for p in m["procedures"]:
            doc = f"proc_{s}_{p['slug']}"
            add("procedure", model, [
                f"Quelle est la périodicité de l'opération « {p['title'].lower()} » sur le {model} ?",
                f"Tous les combien faut-il faire ça sur le {model} : {p['title'].lower()} ?"],
                find(doc, lambda e: e["element_type"] == "text"))
            add("procedure", model, [
                f"Comment réaliser l'opération « {p['title'].lower()} » sur le {model} ?",
                f"Quelles sont les étapes pour : {p['title'].lower()} ({model}) ?"],
                find(doc, lambda e: e["element_type"] == "table"))
    return triplets


def main():
    triplets = build()
    out = ROOT / "data" / "train" / "triplets.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(t, ensure_ascii=False) for t in triplets) + "\n", encoding="utf-8")

    questions = (ROOT / "data" / "eval" / "questions_realistes.jsonl").read_text(encoding="utf-8").splitlines()
    test = [q for q in questions if json.loads(q)["model"] in TEST_MODELS]
    (ROOT / "data" / "eval" / "questions_realistes_test.jsonl").write_text("\n".join(test) + "\n", encoding="utf-8")
    print(f"{len(triplets)} exemples d'entrainement ({', '.join(TRAIN_MODELS)}) -> data/train/triplets.jsonl")
    print(f"{len(test)} questions de test ({', '.join(TEST_MODELS)}) -> data/eval/questions_realistes_test.jsonl")


if __name__ == "__main__":
    main()