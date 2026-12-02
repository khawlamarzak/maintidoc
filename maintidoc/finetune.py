"""Etape 6b - Fine-tuning du reranker sur nos exemples.

Lancer :   python -m maintidoc.finetune
Sortie :   models/reranker-maintidoc/
"""
import json

import torch
from sentence_transformers import CrossEncoder, InputExample
from torch.utils.data import DataLoader

from .config import ROOT

BASE = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
OUT = ROOT / "models" / "reranker-maintidoc"
EPOCHS, BATCH, LR, SEED = 2, 16, 2e-5, 42


def main():
    torch.manual_seed(SEED)
    rows = [json.loads(line) for line in (ROOT / "data" / "train" / "triplets.jsonl").read_text(encoding="utf-8").splitlines()]
    examples = []
    for r in rows:
        examples.append(InputExample(texts=[r["question"], r["positive"]], label=1.0))   # bonne paire  -> note haute
        examples.append(InputExample(texts=[r["question"], r["negative"]], label=0.0))   # mauvaise paire -> note basse
    loader = DataLoader(examples, shuffle=True, batch_size=BATCH)
    steps = len(loader) * EPOCHS
    print(f"{len(rows)} triplets -> {len(examples)} paires, {steps} pas d'entrainement")

    model = CrossEncoder(BASE, num_labels=1, max_length=256 , device="cpu")
    model.fit(train_dataloader=loader, epochs=EPOCHS, warmup_steps=int(0.1 * steps),
              optimizer_params={"lr": LR}, show_progress_bar=True)
    model.save(str(OUT))
    (OUT / "training_info.json").write_text(json.dumps(
        {"base": BASE, "triplets": len(rows), "epochs": EPOCHS, "batch": BATCH, "lr": LR, "seed": SEED}, indent=2))
    print(f"Modele adapte enregistre dans {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()