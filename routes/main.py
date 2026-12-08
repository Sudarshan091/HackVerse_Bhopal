from flask import Blueprint, current_app, render_template

from routes import owner

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    if current_app.secret_key:
        owner()
    return render_template("index.html")


@bp.get("/privacy")
def privacy():
    return render_template("privacy.html")


@bp.get("/health")
def health():
    return {
        "ok": True,
        "gemini_configured": bool(
            current_app.config["GEMINI_API_KEY"] and current_app.config["GEMINI_MODEL"]
        ),
    }
