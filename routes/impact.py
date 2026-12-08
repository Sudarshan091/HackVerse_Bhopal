from flask import Blueprint, current_app, render_template

from routes import ApiError, json_body, owner
from schemas import ActionRequest, ResetRequest
from services.storage import InvalidRoute, ScanConflict, ScanNotFound

bp = Blueprint("impact", __name__)


@bp.get("/impact")
def index():
    if current_app.secret_key:
        owner()
    return render_template("impact.html")


@bp.get("/api/impact")
def impact():
    return {"ok": True, **current_app.extensions["journal"].impact(owner())}


@bp.post("/api/actions")
def complete():
    body = json_body(ActionRequest)
    try:
        route = current_app.extensions["journal"].complete(
            owner(), body.scan_id, body.route, body.value_inr, body.weight_kg
        )
    except ScanNotFound as exc:
        raise ApiError("scan_not_found", str(exc), 404) from None
    except ScanConflict as exc:
        raise ApiError("scan_conflict", str(exc), 409) from None
    except InvalidRoute as exc:
        raise ApiError("invalid_route", str(exc), 400) from None
    return {"ok": True, "scan_id": body.scan_id, "route": route}, 201


@bp.post("/api/reset")
def reset():
    body = json_body(ResetRequest)
    if not body.confirmed:
        raise ApiError("confirmation_required", "Confirm before clearing your journal.", 400)
    current_app.extensions["journal"].reset(owner())
    return {"ok": True}
