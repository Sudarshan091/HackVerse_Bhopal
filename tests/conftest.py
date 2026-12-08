from io import BytesIO

import pytest
from PIL import Image

from app import create_app
from schemas import AIAnalysis
from services.gemini import GeminiResult


@pytest.fixture
def analysis_factory():
    def build(**changes):
        analysis = {
            "is_waste_item": True,
            "item_name": "Cardboard box",
            "category": "dry",
            "materials": ["Cardboard"],
            "visual_observations": ["Open rectangular box"],
            "visible_condition": "Appears intact",
            "confidence": 0.95,
            "hazards": [],
            "needs_clarification": False,
            "clarification_question": "",
            "clarification_options": [],
            "suggested_route": "recycle",
            "route_reason": "Dry cardboard may be recyclable.",
            "alternatives": ["reuse"],
            "recommended_steps": [],
            "prohibited_actions": [],
            "uncertainty_note": "Not all surfaces are visible.",
        }
        return AIAnalysis.model_validate({**analysis, **changes})

    return build


@pytest.fixture
def image_bytes():
    buffer = BytesIO()
    Image.new("RGB", (80, 60), (130, 92, 67)).save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE": tmp_path / "journal.sqlite3",
        "SECRET_KEY": "test-session-secret",
        "GEMINI_API_KEY": "test-key",
        "GEMINI_MODEL": "gemini-3.5-flash-lite",
    })


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def mock_scan(app, analysis_factory, image_bytes, monkeypatch):
    def scan(client, **changes):
        analysis = analysis_factory(**changes)
        monkeypatch.setattr(app.extensions["gemini"], "analyze", lambda jpeg: GeminiResult(analysis, "mocked-model", 23))
        return client.post("/api/analyze", data={"image": (BytesIO(image_bytes), "item.jpg")})

    return scan
