# unbin.

**Rethink waste. Rediscover value.**

Unbin is a condition-aware household recovery assistant built for HackVerse 2026. Reusable objects often go to waste because their owners lack practical guidance. Incorrect segregation can also expose waste handlers to hazardous items. Unbin looks at a photo, asks about condition when it matters, and suggests a recovery route.

## How a scan works

1. Choose, drop, or capture a JPEG, PNG, or WebP photo of one household item. Pillow validates the actual file, fixes its orientation, removes metadata, and resizes it for Gemini.
2. The official google-genai SDK sends the normalized photo to Gemini. Pydantic validates the structured response, including its waste category, observations, confidence, and typed hazard flags.
3. The Python decision engine applies curated rules from `data/waste_rules.json`. It can replace Gemini’s suggested route and supplies its own steps, alternatives, and warnings. Raw model advice is excluded from the public response.
4. A condition response can change the route. For example, a working charger can stay in use, a discarded charger can go to e-waste collection, and exposed wiring triggers specialized handling. A response cannot clear an existing hazard flag.
5. Confirm a route in My Impact only after completing the action. The journal stores scans, actions, and optional user-reported amounts in SQLite. Uploaded photos are transient, so reopened scans show their saved analysis without a photo.

## Run locally

Use the workspace’s existing `.venv`. On a fresh checkout, create it once and install the pinned dependencies.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

The pinned environment was verified with Python 3.15.0. Copy `.env.example` to `.env` if the file does not exist, then set its permissions with `chmod 600 .env`. Set `GEMINI_API_KEY` to your Google AI Studio key and keep `GEMINI_MODEL=gemini-3.5-flash-lite` for the verified configuration. Generate a persistent `SECRET_KEY` with `.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"`. Keep `FLASK_DEBUG=0`. [Google AI Studio API keys](https://aistudio.google.com/apikey)

```bash
.venv/bin/python -m flask --app app run --port 8000
```

Open [Unbin on port 8000](http://127.0.0.1:8000). SQLite creates `instance/unbin.sqlite3` on startup. Keep using the same host in your browser, as `localhost` and `127.0.0.1` have separate cookie stores.


```bash
curl -fsS http://127.0.0.1:8000/health
.venv/bin/python -m pytest -q
.venv/bin/python scripts/check_gemini.py /absolute/path/to/photo.jpg
```

The health endpoint checks the app and reports whether the model and key are configured. The photo check sends a real request and prints the returned model, item identification, and measured latency. The automated suite mocks Gemini and runs without network access.

For an optional Gunicorn run behind HTTPS, set `SESSION_COOKIE_SECURE=1` and start the app with `.venv/bin/gunicorn --timeout 60 'app:create_app()'`. Keep the SQLite instance directory on a persistent local disk.

## Deploy on Vercel
url=https://unbin-nine.vercel.app/

The Vercel configuration uses the Flask preset, Python 3.14, and the Mumbai region. The build copies the existing static assets to Vercel’s CDN directory. Connect a Turso database to the Vercel project and set `GEMINI_API_KEY`, `GEMINI_MODEL`, and a deployment-specific `SECRET_KEY` in the Production environment. Turso supplies `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN`. Keep the session secret stable across redeploys.

From the linked project directory, run `vercel deploy --prod`. The Vercel deployment accepts photos up to 4.4 MB to leave room for multipart overhead within the platform’s request body limit. Hosted journals start fresh. Local journals continue to use `instance/unbin.sqlite3`. [Vercel Flask guide](https://vercel.com/docs/frameworks/backend/flask) · [Vercel function limits](https://vercel.com/docs/functions/limitations)

## Hackathon demo

1. Upload a photo of a clean cardboard box or banana peel. Point out Gemini’s visible observations and Unbin’s recommended route.
2. Upload a photo of an old phone charger. Answer from what you already know about its condition. Use **Explore a sample analysis** to rehearse both working and damaged responses. Compare the resulting recovery pathways and use **Try another answer** to repeat the example. The synthetic sample runs without a Gemini request.
3. On a live scan with a completed real-world action, log the route. Open **My Impact**, refresh, and reopen the saved scan to verify persistence. Confirm reset only when you intend to clear that session’s journal.
4. Try a landscape or blurred photo for uncertainty handling. An existing photo of a damaged battery can show the safety override without handling the battery for the demo.

## API

| Method | Path | Request or purpose |
| --- | --- | --- |
| GET | `/health` | Application status and Gemini configuration presence |
| POST | `/api/analyze` | Multipart field `image` containing a supported photo up to 5 MB |
| POST | `/api/refine` | JSON `scan_id` and an offered `option_id` |
| GET | `/api/scans/<scan_id>` | Reopen an owned scan and see any completed route |
| GET | `/api/impact` | Session-owned counts, reported totals, route breakdown, and latest 20 scans |
| POST | `/api/actions` | JSON `scan_id`, optional offered `route`, and optional `value_inr` and `weight_kg` |
| POST | `/api/reset` | JSON `{"confirmed": true}` |
| GET / POST | `/api/demo` | Load the synthetic example, or submit an offered JSON `option_id` |

The live scan response includes `ok`, `scan_id`, `analysis`, `decision`, `recovery`, `model`, `latency_ms`, and `mode`. The `recovery` metadata explains ruled-out routes, reported condition, and any safety override using the final decision. API errors use `{"ok": false, "error": {"code": "...", "message": "..."}}`. Use the same signed session cookie across API calls.

```bash
curl -fsS -c /tmp/unbin-session.cookies -b /tmp/unbin-session.cookies \
  -F 'image=@/absolute/path/to/photo.jpg' http://127.0.0.1:8000/api/analyze
```

## Project structure

| Path | Responsibility |
| --- | --- |
| `app.py`, `config.py`, `schemas.py` | Flask factory, environment, typed API and model contracts |
| `routes/` | Page, scan, clarification, and impact endpoints |
| `services/` | Gemini integration, image validation, decision engine, and SQLite |
| `templates/`, `static/` | Jinja templates, responsive CSS, browser JavaScript, and imagery |
| `data/` | Curated waste guidance and synthetic charger example |
| `tests/` | Decision, image validation, provider error, journal, and route coverage |
| `scripts/check_gemini.py` | Live photo verification using the configured model |
| `docs/`, `AGENTS.md` | Product specification, sources, and workspace instructions |

Flask, Jinja, vanilla JavaScript, google-genai, Pydantic, Pillow, SQLite, pytest, python-dotenv, and optional Gunicorn make up the stack.

## Known limitations

- A photo cannot establish electrical safety, contamination, exact composition, or local collection acceptance. Confirm local arrangements through your municipality or an authorized collector.
- Live scans send normalized photo bytes to Google Gemini and depend on the API connection, service availability, and account quota.
- The browser’s signed cookie provides journal access. Clearing it, changing hosts, or rotating the session secret loses access to earlier entries from that browser.
- The app accepts still JPEG, PNG and WebP images. Convert HEIC or animated files before upload.
- Photos have a 5 MB upload limit. JPEGs can be up to 120 megapixels and 16,384 pixels per side. PNG and WebP images can be up to 32 megapixels and 8,192 pixels per side. Unbin reduces the longest edge to 1,280 pixels for Gemini.
- My Impact reports completed actions and optional user-entered measurements. Recovery routes describe next steps and do not estimate emissions savings.

See [the product specification](docs/PRODUCT_SPEC.md) and [technical and waste guidance sources](docs/SOURCES.md).
