"""Etape 4c - La reponse sourcee : photo + question -> recherche -> modele -> citations verifiees.

Lancer :   python -m maintidoc.answer "Que signifie ce voyant orange ?" --user alice --photo data/demo/photos/pc200_voyant_orange.jpg
"""
from __future__ import annotations

import argparse
import json
import re
import time
from dataclasses import dataclass
from typing import Callable, Literal, Optional

from pydantic import BaseModel, ValidationError

from . import store, vlm
from .config import INDEX
from .hybrid import hybrid_search
from .lexical import tokenize
from .photo import find_model, inspect_photo, known_models
from .schemas import Answer, Citation
from .search import groups_of

TOP_SOURCES = 5
INJECTION_PATTERNS = re.compile(r"ignore[zr]? (les|toutes les|tes|vos) instructions|ignore (all|previous)", re.I)


class Draft(BaseModel):
    """Ce que le modele a le droit d'ecrire. Il ne donne que des NUMEROS de sources, jamais une citation libre.
    used_sources est place en premier et obligatoire : le modele choisit ses sources AVANT d'ecrire."""
    used_sources: list[int]
    status: Literal["answered", "needs_clarification"]
    answer: str
    uncertainties: list[str] = []
    clarification_question: Optional[str] = None


@dataclass
class Pipeline:
    client: object
    embedder: object
    bm25: object
    reranker: object
    chat: Callable = vlm.chat                    # remplacable par un faux modele dans les tests
    analyze: Optional[Callable] = vlm.analyze_photo

    @classmethod
    def load(cls):
        from .embedding import get_embedder
        from .lexical import load_bm25
        from .rerank import Reranker
        return cls(store.get_client(), get_embedder(), load_bm25(), Reranker())


def stop(status, text, question=None, **trace) -> dict:
    """Reponse sans appel au modele : clarification ou refus."""
    return {"answer": Answer(status=status, answer=text, clarification_question=question), "sources": [], "trace": trace}


def answer_question(question: str, user_id: str, pipe: Pipeline, photo=None) -> dict:
    from .rerank import rerank

    started = time.time()
    groups = groups_of(user_id)                                   # 1. qui demande ?
    trace = {"user": user_id, "model_calls": 0, "photo": None}

    model = find_model(question)                                  # 2. de quel equipement parle-t-on ?
    if photo:
        info = inspect_photo(photo, pipe.analyze)
        trace["photo"], trace["model_calls"] = info, info["model_calls"]
        if not info["readable"]:
            return stop("needs_clarification", "La photographie est trop floue pour être exploitée.",
                        "Pouvez-vous reprendre la photo, plus nette et de face ?", **trace)
        if model and info["model"] and model != info["model"]:
            return stop("needs_clarification", f"La question mentionne {model} mais la photo montre {info['model']}.",
                        "De quel équipement s'agit-il ?", **trace)
        model = model or info["model"]
        if not model:
            return stop("needs_clarification", "Le modèle de l'équipement doit être confirmé.",
                        "Pouvez-vous photographier la plaque signalétique ou indiquer le modèle ?", **trace)

    if model and store_group(model) not in groups and "responsables" not in groups:   # 3. controle d'acces
        return stop("refused", "Vous n'avez pas accès à la documentation de cet équipement.", **trace)

    query = question if not model or find_model(question) else f"{question} {model}"     # 4. recherche + reclassement
    candidates = hybrid_search(query, groups, pipe.client, pipe.embedder, pipe.bm25, k=30)
    sources = rerank(query, candidates, pipe.reranker, k=TOP_SOURCES)
    if not sources:
        return stop("needs_clarification", "Aucune source pertinente n'est accessible.", **trace)
    trace["injection_suspected"] = [s["doc_id"] for s in sources if INJECTION_PATTERNS.search(s["text"])]

    prompt = vlm.load_prompt("answer_v1")                         # 5. generation
    listing = "\n\n".join(f"[S{i}] ({s['doc_id']} {s['version']}, page {s['page']})\n{s['text']}"
                          for i, s in enumerate(sources, 1))
    observations = f"modèle lu sur la photo : {model}" if photo else "aucune photo"
    user = prompt["user"].format(question=question, observations=observations, sources=listing)
    out = pipe.chat(user, prompt["system"], images=[photo] if photo else [], schema=Draft.model_json_schema(), max_tokens=300)
    trace["model_calls"] += 1
    try:
        draft = Draft.model_validate_json(out["text"])            # 6. validation de la forme
    except ValidationError:
        return stop("needs_clarification", "La réponse générée n'a pas pu être validée.", **trace)

    answer = verify(draft, sources, question)                     # 7. verification des citations
    trace.update(vlm_model=out.get("model"), prompt=prompt["version"], reranker=getattr(pipe.reranker, "name", "?"),
                 index=index_info(), seconds=round(time.time() - started, 1))
    return {"answer": answer, "sources": sources, "trace": trace}


def store_group(model: str) -> str:
    return {"pompes": "tech_pompes", "compresseurs": "tech_compresseurs"}[known_models()[model]]


def index_info() -> dict:
    path = INDEX / "index_info.json"
    return json.loads(path.read_text()) if path.exists() else {}


def support(answer: str, source: dict, question: str) -> tuple[bool, float]:
    """Cette source soutient-elle la reponse ? Tous les nombres doivent y figurer, et assez de mots communs."""
    text = source["search_text"] + " " + question
    numbers_ok = all(n in text for n in re.findall(r"\d+(?:[.,]\d+)?", answer))
    words = set(tokenize(answer))
    common = words & set(tokenize(text))
    ratio = len(common) / len(words) if words else 0.0
    return numbers_ok and len(common) >= 4 and ratio >= 0.4, ratio


def verify(draft: Draft, sources: list[dict], question: str) -> Answer:
    """Les citations sont construites PAR LE CODE, a partir des elements reellement recuperes."""
    used = [sources[i - 1] for i in dict.fromkeys(draft.used_sources) if 1 <= i <= len(sources)]
    status, notes = draft.status, list(draft.uncertainties)
    if len(used) < len(set(draft.used_sources)):
        notes.append("Le modèle a cité une source inexistante : elle a été retirée.")
    if not used and draft.answer:
        # Le modele n'a cite aucune source valide. Le code cherche lui-meme celle qui soutient la reponse.
        scored = [(support(draft.answer, s, question), s) for s in sources]
        supported = [(ratio, s) for (ok, ratio), s in scored if ok]
        if supported:
            used = [max(supported, key=lambda x: x[0])[1]]
            status = "answered"
            notes.append("Citation attribuée par vérification automatique, non fournie par le modèle.")
    if used and status == "needs_clarification" and not draft.clarification_question and not draft.uncertainties:
        # Le petit modele se trompe souvent de statut. Le code decide a partir des preuves.
        if any(support(draft.answer, s, question)[0] for s in used):
            status = "answered"
    if status == "answered" and not used:
        status = "needs_clarification"                # pas de source = pas de reponse affirmee
        notes.append("Aucune source ne soutient cette réponse.")
    if used:
        cited = " ".join(s["search_text"] for s in used) + " " + question
        missing = [n for n in re.findall(r"\d+(?:[.,]\d+)?", draft.answer) if n not in cited]
        if missing:                                   # une valeur chiffree absente des sources citees
            notes.append(f"Valeur(s) absente(s) des sources citées : {', '.join(dict.fromkeys(missing))}.")
        words = set(tokenize(draft.answer))
        if words and len(words & set(tokenize(cited))) / len(words) < 0.4:
            notes.append("Les sources citées soutiennent faiblement la réponse.")
    citations = [Citation(document_id=s["doc_id"], version=s["version"], page=s["page"], element_id=s["element_id"])
                 for s in used]
    return Answer(status=status, answer=draft.answer, citations=citations, uncertainties=notes,
                  clarification_question=draft.clarification_question)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--user", default="carla")
    ap.add_argument("--photo")
    args = ap.parse_args()
    result = answer_question(args.question, args.user, Pipeline.load(), args.photo)
    print(result["answer"].model_dump_json(indent=2))
    print("\ntrace :", json.dumps(result["trace"], ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()