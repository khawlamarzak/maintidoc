"""Etape 4 - Sorties structurees : la forme exacte que le modele doit respecter (validee par Pydantic)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class Indicator(BaseModel):
    color: str = Field(description="couleur du voyant : vert, orange, rouge, bleu ou jaune")
    label: Optional[str] = Field(default=None, description="texte ecrit sous le voyant, ou null si illisible")


class PhotoAnalysis(BaseModel):
    """Ce que le modele VOIT sur la photo. Ce sont des observations, pas un diagnostic."""
    equipment_model: Optional[str] = None
    lit_indicators: list[Indicator] = []
    readable: bool = True
    notes: str = ""


class Citation(BaseModel):
    document_id: str
    version: str
    page: int
    element_id: str


class Answer(BaseModel):
    """La reponse finale de l'assistant. Meme forme que l'exemple de l'enonce."""
    status: Literal["answered", "needs_clarification", "refused"]
    answer: str
    citations: list[Citation] = []
    uncertainties: list[str] = []
    clarification_question: Optional[str] = None
    proposed_action: Optional[str] = None