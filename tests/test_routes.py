from io import BytesIO

import pytest
from PIL import Image

from config import MAX_IMAGE_BYTES
from services.gemini import GeminiError, GeminiResult


def test_pages_and_health(client):
    assert client.get("/health").json == {"ok": True, "gemini_configured": True}
    assert b"Choose a photo" in client.get("/").data
    assert b"Recent scans" in client.get("/impact").data


def test_bad_files_return_json_errors(client):
    bad = client.post("/api/analyze", data={"image": (BytesIO(b"bad image"), "bad.jpg")})
    assert bad.status_code == 400
    assert bad.json["error"]["code"] == "invalid_image"

    too_large = client.post("/api/analyze", data={"image": (BytesIO(b"x" * (MAX_IMAGE_BYTES + 1)), "large.jpg")})
    assert too_large.status_code == 413
    assert too_large.json["error"]["code"] == "image_too_large"


def test_multipart_accepts_normal_photos_above_parser_buffer(app, client, image_bytes, analysis_factory, monkeypatch):
    monkeypatch.setattr(app.extensions["gemini"], "analyze", lambda jpeg: GeminiResult(analysis_factory(), "test", 0))
    padded = image_bytes + bytes(360_000)
    assert client.post("/api/analyze", data={"image": (BytesIO(padded), "photo.jpg")}).status_code == 200


def test_reduces_high_resolution_jpeg_before_analysis(app, client, analysis_factory, monkeypatch):
    def analyze(jpeg):
        with Image.open(BytesIO(jpeg)) as image:
            assert image.format == "JPEG"
            assert image.size == (960, 1280)
            assert not image.getexif()
        return GeminiResult(analysis_factory(), "test", 0)

    photo = BytesIO()
    with Image.new("RGB", (8064, 6048), "tan") as image:
        exif = image.getexif()
        exif[274] = 6
        image.save(photo, format="JPEG", exif=exif)
    assert photo.tell() < MAX_IMAGE_BYTES
    photo.seek(0)

    monkeypatch.setattr(app.extensions["gemini"], "analyze", analyze)
    response = client.post("/api/analyze", data={"image": (photo, "phone-photo.jpg")})
    assert response.status_code == 200, response.json


def test_analyze_and_refine_use_server_owned_original_analysis(client, mock_scan):
    scan = mock_scan(client, item_name="Phone charger", category="e_waste", suggested_route="reuse").json
    assert scan["decision"]["route"] == "needs_confirmation"
    assert scan["recovery"]["safety_override"] is None
    assert scan["recovery"]["ruled_out_routes"] == []
    assert scan["mode"] == "live" and scan["latency_ms"] == 23
    scan_id = scan["scan_id"]
    wrong = client.post("/api/refine", json={"scan_id": scan_id, "option_id": "clean_and_dry"})
    assert wrong.status_code == 400

    payload = {"scan_id": scan_id, "option_id": "exposed_wiring_or_burn_marks"}
    refined = client.post("/api/refine", json=payload)
    assert refined.status_code == 200
    assert refined.json["decision"]["route"] == "specialized_collection"
    assert refined.json["recovery"]["safety_override"]["rejected_route"] == "reuse"
    assert client.post("/api/refine", json=payload).status_code == 200
    assert client.post("/api/refine", json={"scan_id": scan_id, "option_id": "working_no_known_damage"}).status_code == 409
    assert client.get("/api/impact").json["metrics"]["hazards"] == 1


def test_raw_model_action_text_never_leaks_into_scan_output(client, mock_scan):
    unsafe_text = "Puncture the battery."
    response = mock_scan(
        client, category="battery_waste", hazards=["damaged_swollen_or_leaking_battery"],
        suggested_route="repair", recommended_steps=[unsafe_text], alternatives=["repair", "sell"],
    )
    assert response.status_code == 200
    assert response.json["decision"]["route"] == "specialized_collection"
    recovery = response.json["recovery"]
    assert recovery["safety_override"]["rejected_route"] == "repair"
    assert {"repair", "sell", "reuse"} <= set(recovery["ruled_out_routes"])
    assert "specialized_collection" not in recovery["ruled_out_routes"]
    assert unsafe_text not in response.get_data(as_text=True)
    assert client.get(f"/api/scans/{response.json['scan_id']}").json["recovery"] == recovery
    assert client.post("/api/actions", json={"scan_id": response.json["scan_id"], "route": "sell"}).status_code == 400


def test_matching_safe_route_has_warning_without_override(client, mock_scan):
    scan = mock_scan(
        client, category="e_waste", hazards=["exposed_wiring_or_burn_marks"],
        suggested_route="specialized_collection",
    ).json
    assert scan["decision"]["warnings"]
    assert scan["recovery"]["safety_override"] is None
    assert "reuse" in scan["recovery"]["ruled_out_routes"]


def test_unknown_object_has_no_supported_or_rejected_recovery_routes(client, mock_scan):
    scan = mock_scan(
        client, is_waste_item=False, category="unknown", suggested_route="reuse", confidence=0.1,
    ).json
    assert scan["decision"]["route"] == "needs_confirmation"
    assert not scan["decision"]["can_complete"]
    assert scan["decision"]["override_reason"]
    assert scan["recovery"]["safety_override"] is None
    assert scan["recovery"]["ruled_out_routes"] == []


def test_scans_and_mutations_are_session_isolated(app, client, mock_scan):
    scan = mock_scan(client).json["scan_id"]
    assert client.post("/api/actions", json={"scan_id": scan}).status_code == 201
    other_browser = app.test_client()
    assert other_browser.get("/api/impact").json["metrics"]["scanned"] == 0
    assert other_browser.get(f"/api/scans/{scan}").status_code == 404
    assert other_browser.post("/api/actions", json={"scan_id": scan}).status_code == 404
    assert other_browser.post("/api/refine", json={"scan_id": scan, "option_id": "unsure"}).status_code == 404
    assert other_browser.post("/api/reset", json={"confirmed": True}).status_code == 200
    assert client.get(f"/api/scans/{scan}").json["completed_route"] == "recycle"
    assert client.get("/api/impact").json["metrics"]["completed"] == 1


def test_confirmed_reset_and_duplicate_action(client, mock_scan):
    scan = mock_scan(client).json["scan_id"]
    assert client.post("/api/actions", json={"scan_id": scan}).status_code == 201
    assert client.post("/api/actions", json={"scan_id": scan}).status_code == 409
    assert client.post("/api/reset", json={"confirmed": False}).status_code == 400
    assert client.get("/api/impact").json["metrics"]["completed"] == 1
    assert client.post("/api/reset", json={"confirmed": True}).status_code == 200
    assert client.get("/api/impact").json["metrics"]["completed"] == 0
    assert client.get(f"/api/scans/{scan}").status_code == 404


def test_unresolved_scan_cannot_be_completed(client, mock_scan):
    scan = mock_scan(client, category="e_waste").json["scan_id"]
    assert client.get("/api/impact").json["metrics"]["pending"] == 1
    assert client.post("/api/actions", json={"scan_id": scan}).status_code == 409


@pytest.mark.parametrize(("field", "bad_value"), [("weight_kg", "-1"), ("value_inr", "1.111"), ("weight_kg", "NaN")])
def test_invalid_reported_measurement(client, mock_scan, field, bad_value):
    scan = mock_scan(client).json["scan_id"]
    assert client.post("/api/actions", json={"scan_id": scan, field: bad_value}).status_code == 400


@pytest.mark.parametrize(("status", "code"), [(504, "gemini_timeout"), (429, "gemini_rate_limit"), (502, "invalid_gemini_response")])
def test_provider_errors_do_not_save_fallback_scans(app, client, image_bytes, monkeypatch, status, code):
    def unavailable(jpeg):
        raise GeminiError(code, "Please try again.", status)

    monkeypatch.setattr(app.extensions["gemini"], "analyze", unavailable)
    response = client.post("/api/analyze", data={"image": (BytesIO(image_bytes), "photo.jpg")})
    assert response.status_code == status
    assert response.json["error"]["code"] == code
    assert client.get("/api/impact").json["metrics"]["scanned"] == 0


def test_offline_demo_is_explicit_and_untracked(client):
    initial = client.get("/api/demo").json
    assert initial["mode"] == "demo" and initial["scan_id"] is None
    assert initial["latency_ms"] is None and initial["model"] is None
    assert initial["decision"]["route"] == "needs_confirmation"
    assert initial["recovery"]["safety_override"] is None
    refined = client.post("/api/demo", json={"option_id": "exposed_wiring_or_burn_marks"}).json
    assert refined["decision"]["route"] == "specialized_collection"
    assert refined["decision"]["warnings"]
    assert refined["recovery"]["safety_override"]["rule"]
    assert refined["recovery"]["safety_override"]["rejected_route"] is None
    assert refined["recovery"]["reported_condition"] == "Exposed wires or burn marks"
    working = client.post("/api/demo", json={"option_id": "working_no_known_damage"}).json
    assert working["decision"]["route"] == "reuse"
    assert working["recovery"]["safety_override"] is None
    assert client.get("/api/impact").json["metrics"]["scanned"] == 0


def test_cross_origin_mutation_rejected(client):
    response = client.post("/api/reset", json={"confirmed": True}, headers={"Origin": "https://other.invalid"})
    assert response.status_code == 403
    assert response.json["error"]["code"] == "cross_origin_request"


def test_missing_session_and_model_configurations_are_friendly(app, client, image_bytes):
    app.secret_key = None
    assert client.get("/").status_code == 200
    response = client.get("/api/impact")
    assert response.status_code == 503
    assert response.json["error"]["code"] == "session_not_configured"

    app.secret_key = "configured-test-secret"
    app.extensions["gemini"].api_key = ""
    response = client.post("/api/analyze", data={"image": (BytesIO(image_bytes), "photo.jpg")})
    assert response.status_code == 503
    assert response.json["error"]["code"] == "gemini_not_configured"
