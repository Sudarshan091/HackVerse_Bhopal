from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from google.genai import errors
from PIL import Image

from config import MAX_IMAGE_BYTES
from services.gemini import GeminiAnalyzer, GeminiError
from services.image_validator import ImageValidationError, normalize_image


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
def test_accepts_supported_image_content(format):
    candidate = BytesIO()
    Image.new("RGB", (64, 48)).save(candidate, format=format)
    clean = normalize_image(BytesIO(candidate.getvalue()))
    with Image.open(BytesIO(clean)) as image:
        assert image.format == "JPEG"
        assert image.size == (64, 48)


def test_corrupted_image(image_bytes):
    with pytest.raises(ImageValidationError, match="readable"):
        normalize_image(BytesIO(image_bytes[:30]))


def test_image_size_limit():
    with pytest.raises(ImageValidationError) as error:
        normalize_image(BytesIO(b"x" * (MAX_IMAGE_BYTES + 1)))
    assert error.value.status == 413


@pytest.mark.parametrize(("format", "side", "limit"), [("PNG", 8193, "8,192"), ("JPEG", 16_385, "16,384")])
def test_rejects_unreasonable_dimensions(format, side, limit):
    candidate = BytesIO()
    Image.new("RGB", (side, 2)).save(candidate, format=format)
    with pytest.raises(ImageValidationError) as error:
        normalize_image(BytesIO(candidate.getvalue()))
    assert error.value.code == "invalid_dimensions"
    assert limit in str(error.value)


def test_normalizes_orientation_resolution_and_exif():
    candidate = BytesIO()
    image = Image.new("RGB", (2000, 1000))
    exif = image.getexif()
    exif[274] = 6
    exif[270] = "private image notes"
    image.save(candidate, format="JPEG", exif=exif)
    with Image.open(BytesIO(normalize_image(BytesIO(candidate.getvalue())))) as normalized:
        assert normalized.size == (640, 1280)
        assert not normalized.getexif()


@pytest.fixture
def fake_google(monkeypatch):
    api_client = MagicMock()
    api_client.__enter__.return_value = api_client
    monkeypatch.setattr("services.gemini.genai.Client", lambda **kwargs: api_client)
    return api_client.models.generate_content


def test_gemini_receives_image_and_returns_validated_json(fake_google, image_bytes, analysis_factory):
    analysis = analysis_factory()
    fake_google.return_value = SimpleNamespace(text=analysis.model_dump_json(), model_version="served-model")
    result = GeminiAnalyzer("test-key", "gemini-3.5-flash-lite", 1000).analyze(image_bytes)
    assert result.analysis == analysis
    assert result.model == "served-model"
    assert result.latency_ms >= 0
    request = fake_google.call_args.kwargs
    assert request["contents"][0].inline_data.data == image_bytes
    assert request["contents"][0].inline_data.mime_type == "image/jpeg"
    assert request["config"].response_json_schema["properties"]


@pytest.mark.parametrize("payload", ["not JSON", '{"item_name":"Only a name"}', None])
def test_invalid_gemini_json_is_rejected(fake_google, payload, image_bytes):
    fake_google.return_value = SimpleNamespace(text=payload, model_version=None)
    with pytest.raises(GeminiError) as raised:
        GeminiAnalyzer("test-key", "gemini-3.5-flash-lite", 1000).analyze(image_bytes)
    assert raised.value.status == 502
    assert raised.value.code == "invalid_gemini_response"


@pytest.mark.parametrize(
    ("provider_error", "status", "code"),
    [
        (httpx2.ReadTimeout("read timed out"), 504, "gemini_timeout"),
        (httpx2.ConnectError("connection failed"), 503, "gemini_network_error"),
        (errors.ClientError(429, {"error": {"message": "quota"}}), 429, "gemini_rate_limit"),
        (errors.ClientError(403, {"error": {"message": "private credential"}}), 503, "gemini_credentials"),
        (errors.ClientError(404, {"error": {"message": "private model information"}}), 503, "gemini_model_unavailable"),
        (errors.ServerError(503, {"error": {"message": "provider unavailable"}}), 503, "gemini_unavailable"),
    ],
)
def test_gemini_failures_are_reported_without_raw_provider_data(fake_google, provider_error, status, code, image_bytes):
    fake_google.side_effect = provider_error
    with pytest.raises(GeminiError) as raised:
        GeminiAnalyzer("test-key", "gemini-3.5-flash-lite", 1000).analyze(image_bytes)
    assert raised.value.status == status
    assert raised.value.code == code
    assert "private" not in str(raised.value)
