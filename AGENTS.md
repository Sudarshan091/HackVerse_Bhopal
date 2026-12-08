# Unbin workspace instructions

- Follow [the product specification](docs/PRODUCT_SPEC.md). Build locally in this workspace with one coding agent and the existing `.venv`. Use `.venv/bin/python` for Python commands.
- Use Flask's application factory and Blueprints, Jinja, HTML/CSS/vanilla JS, google-genai, Pydantic, Pillow, SQLite and pytest. Preserve `.env` and never expose or commit keys. Install dependencies only when a required dependency is missing.
- Follow the milestone order: foundation and live Gemini connectivity, image analysis and deterministic guidance, scan UI, impact journal, then tests and documentation. Verify each milestone and report measured results and any blockers.
- Keep Gemini calls in `services/gemini.py`. Validate structured responses and report failures explicitly. Verify live image analysis separately from mocked tests.
- Keep recovery decisions deterministic and conservative. Curate steps, alternatives and warnings, and preserve hazards through clarification. Use official Indian waste sources and acknowledge local variation.
- Keep uploaded image bytes transient. Scope scans and actions to the anonymous signed session. Count only confirmed actions as completed, and keep offline examples outside real journal metrics.
- Build a responsive and keyboard-accessible scan flow and impact journal. Render untrusted text as text. Verify visible controls, including loading, retries, clarification and reset.
