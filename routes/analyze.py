from ipaddress import ip_address, ip_network

from flask import Blueprint, current_app, request

from config import ROOT
from routes import ApiError, json_body, owner
from schemas import AIAnalysis, Decision, DemoCase, DemoRequest, RefineRequest
from services.decision_engine import decide, explain_recovery
from services.image_validator import normalize_image
from services.storage import InvalidAnswer, ScanConflict, ScanNotFound, ScanRateLimited

bp = Blueprint("analyze", __name__, url_prefix="/api")
DEMO_ANALYSES = {
    case: AIAnalysis.model_validate_json((ROOT / "data" / filename).read_bytes())
    for case, filename in ((DemoCase.CHARGER, "demo.json"), (DemoCase.BATTERY, "demo-battery.json"))
}

OBSERVATIONAL_FIELDS = {
    "is_waste_item", "item_name", "category", "materials",
    "visual_observations", "visible_condition", "confidence", "hazards",
}


def scan_response(scan_id, analysis, decision, model, latency_ms, *, mode="live"):
    return {
        "ok": True,
        "scan_id": scan_id,
        "analysis": analysis.model_dump(mode="json", include=OBSERVATIONAL_FIELDS),
        "decision": decision.model_dump(mode="json"),
        "recovery": explain_recovery(analysis, decision),
        "model": model,
        "latency_ms": latency_ms,
        "mode": mode,
    }


@bp.post("/analyze")
def analyze():
    session_owner = owner()
    image = request.files.get("image")
    if image is None:
        raise ApiError("image_required", "Choose a photo before starting a scan.", 400)

    jpeg = normalize_image(image.stream, max_bytes=current_app.config["MAX_IMAGE_BYTES"])
    limits = current_app.config["LIVE_SCAN_LIMITS"]
    journal = current_app.extensions["journal"]
    if limits:
        address = request.remote_addr or "unknown"
        try:
            parsed = ip_address(address)
            address = str(ip_network((parsed, 64), strict=False)) if parsed.version == 6 else str(parsed)
        except ValueError:
            address = "unknown"
        secret = current_app.secret_key
        if isinstance(secret, str):
            secret = secret.encode()
        try:
            journal.reserve_live_scan(address, secret, limits)
        except ScanRateLimited as exc:
            return {
                "ok": False,
                "error": {
                    "code": "scan_budget_exceeded",
                    "message": "Live scans are temporarily limited. Try again later or explore the interactive demo.",
                },
            }, 429, {"Retry-After": str(exc.seconds)}
    result = current_app.extensions["gemini"].analyze(jpeg)
    decision = decide(result.analysis)
    scan_id = journal.save_scan(
        session_owner, result.analysis, decision, result.model, result.latency_ms
    )
    return scan_response(scan_id, result.analysis, decision, result.model, result.latency_ms)


@bp.post("/refine")
def refine():
    body = json_body(RefineRequest)
    try:
        analysis, decision, model, latency_ms = current_app.extensions["journal"].refine(
            owner(), body.scan_id, body.option_id, decide
        )
    except ScanNotFound as exc:
        raise ApiError("scan_not_found", str(exc), 404) from None
    except ScanConflict as exc:
        raise ApiError("scan_conflict", str(exc), 409) from None
    except InvalidAnswer as exc:
        raise ApiError("invalid_option", str(exc), 400) from None
    return scan_response(body.scan_id, analysis, decision, model, latency_ms)


@bp.get("/scans/<scan_id>")
def archived_scan(scan_id):
    try:
        scan, action = current_app.extensions["journal"].get_scan(owner(), scan_id)
    except ScanNotFound as exc:
        raise ApiError("scan_not_found", str(exc), 404) from None
    return {
        **scan_response(
            scan_id,
            AIAnalysis.model_validate_json(scan["analysis"]),
            Decision.model_validate_json(scan["decision"]),
            scan["model"],
            scan["latency_ms"],
        ),
        "completed_route": action["route"] if action is not None else None,
    }


@bp.route("/demo", methods=["GET", "POST"])
def demo():
    body = json_body(DemoRequest) if request.method == "POST" else None
    try:
        case = body.case if body else DemoCase(request.args.get("case", DemoCase.CHARGER))
    except ValueError:
        raise ApiError("unknown_demo", "Choose one of the available demo examples.", 400) from None
    analysis = DEMO_ANALYSES[case]
    decision = decide(analysis)
    comparison = []
    for option in decision.clarification_options:
        outcome = decide(analysis, option.id)
        comparison.append({
            "id": option.id,
            "label": option.label,
            "route": outcome.route,
            "hazard_warning": bool(outcome.warnings),
        })
    if body is not None:
        if body.option_id not in {option.id for option in decision.clarification_options}:
            raise ApiError("invalid_option", "Choose one of the answers offered for this example.", 400)
        decision = decide(analysis, body.option_id)
    return {
        **scan_response(None, analysis, decision, None, None, mode="demo"),
        "sample_case": case,
        "comparison": comparison,
    }
