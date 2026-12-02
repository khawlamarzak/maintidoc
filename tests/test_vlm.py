"""Etape 4 : appel au modele de vision. Ollama est remplace par une fausse reponse HTTP."""
import io
import json

import pytest
from pydantic import ValidationError

from maintidoc import vlm
from maintidoc.config import DEMO
from maintidoc.schemas import Answer

PHOTO = DEMO / "photos" / "pc200_voyant_orange.jpg"


def fake_ollama(monkeypatch, content: str, sent: dict):
    def urlopen(request, timeout):
        sent.update(json.loads(request.data))
        return io.BytesIO(json.dumps({"message": {"content": content}, "total_duration": 2_500_000_000}).encode())
    monkeypatch.setattr(vlm.urllib.request, "urlopen", urlopen)


def test_analyze_photo_sends_image_and_schema_and_validates_output(monkeypatch):
    sent = {}
    fake_ollama(monkeypatch, '{"equipment_model": "PC-200", "lit_indicators": [{"color": "orange", "label": "TEMP"}], "readable": true, "notes": ""}', sent)
    analysis, info = vlm.analyze_photo(PHOTO)
    assert analysis.equipment_model == "PC-200" and analysis.lit_indicators[0].label == "TEMP"
    assert info == {"seconds": 2.5, "model": vlm.VLM_MODEL, "prompt": "visual_analysis_v1"}
    assert len(sent["messages"][-1]["images"]) == 1 and sent["format"]["title"] == "PhotoAnalysis"
    assert sent["options"]["temperature"] == 0


def test_malformed_model_output_is_rejected(monkeypatch):
    fake_ollama(monkeypatch, '{"readable": "peut-etre"', {})
    with pytest.raises(ValidationError):
        vlm.analyze_photo(PHOTO)


def test_answer_status_is_restricted():
    with pytest.raises(ValidationError):
        Answer(status="certain", answer="x")