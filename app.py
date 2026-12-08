from pathlib import Path

from flask import Flask, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from config import settings
from routes import ApiError, error_response
from routes.analyze import bp as analyze_bp
from routes.impact import bp as impact_bp
from routes.main import bp as main_bp
from services.gemini import GeminiAnalyzer, GeminiError
from services.image_validator import ImageValidationError
from services.storage import Journal
from services.turso import JournalUnavailable


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(settings())
    app.config["DATABASE"] = Path(app.instance_path) / "unbin.sqlite3"
    if test_config is not None:
        app.config.update(test_config)

    database_url = app.config["TURSO_DATABASE_URL"].strip()
    database_token = app.config["TURSO_AUTH_TOKEN"].strip()
    if bool(database_url) != bool(database_token) or (app.config["ON_VERCEL"] and not database_url):
        raise RuntimeError("Set TURSO_DATABASE_URL and TURSO_AUTH_TOKEN for the hosted journal.")
    if app.config["ON_VERCEL"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    journal = Journal(app.config["DATABASE"], database_url=database_url, auth_token=database_token)
    if not database_url:
        journal.initialize()
    app.extensions["journal"] = journal
    app.extensions["gemini"] = GeminiAnalyzer(
        app.config["GEMINI_API_KEY"], app.config["GEMINI_MODEL"], app.config["GEMINI_TIMEOUT_MS"]
    )
    app.register_blueprint(main_bp)
    app.register_blueprint(analyze_bp)
    app.register_blueprint(impact_bp)

    for error_type in (ApiError, GeminiError, ImageValidationError):
        app.register_error_handler(error_type, error_response)

    @app.errorhandler(JournalUnavailable)
    def journal_error(error):
        return error_response(ApiError("journal_unavailable", str(error), 503))

    @app.errorhandler(RequestEntityTooLarge)
    def request_too_large(error):
        message = "This request is too large."
        if request.endpoint == "analyze.analyze":
            message = f"Choose an image up to {app.config['MAX_IMAGE_LABEL']}."
        return error_response(ApiError("request_too_large", message, 413))

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return error_response(ApiError("http_error", error.description, error.code))
        return error

    @app.errorhandler(500)
    def server_error(error):
        if request.path.startswith("/api/"):
            return error_response(ApiError("server_error", "Something went wrong. Please try again.", 500))
        return error

    @app.before_request
    def protect_mutations():
        if request.method == "POST" and request.path.startswith("/api/"):
            origin = request.headers.get("Origin")
            site = request.headers.get("Sec-Fetch-Site")
            if site == "cross-site" or (origin is not None and origin != request.host_url.rstrip("/")):
                raise ApiError("cross_origin_request", "Open Unbin directly to perform this action.", 403)

    @app.after_request
    def secure_response(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'; object-src 'none'"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return app


app = create_app()
