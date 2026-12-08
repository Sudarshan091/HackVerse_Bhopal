from secrets import token_urlsafe

from flask import current_app, request, session
from pydantic import ValidationError


def owner():
    if not current_app.secret_key:
        raise ApiError("session_not_configured", "The journal requires a configured session secret.", 503)
    if "owner" not in session:
        session["owner"] = token_urlsafe(24)
    return session["owner"]


class ApiError(Exception):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


def error_response(error):
    return {"ok": False, "error": {"code": error.code, "message": str(error)}}, error.status


def json_body(schema):
    if not request.is_json:
        raise ApiError("json_required", "Send this request as JSON.", 415)
    request.max_content_length = 16 * 1024
    try:
        return schema.model_validate_json(request.get_data())
    except ValidationError:
        raise ApiError("invalid_request", "Check the information in this request and try again.", 400) from None
