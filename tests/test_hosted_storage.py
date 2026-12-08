import json
import sqlite3
from contextlib import closing

import httpx2
import pytest

from services.decision_engine import decide
from services.storage import Journal, ScanConflict


def test_hosted_journal_round_trip(tmp_path, monkeypatch, analysis_factory):
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as backend:
        def pipeline(request):
            assert request.url.path == "/v2/pipeline"
            assert request.headers["Authorization"] == "Bearer test-only-token"
            payload = json.loads(request.content)
            results = []
            for operation in payload["requests"]:
                if operation["type"] == "close":
                    results.append({"type": "ok", "response": {"type": "close"}})
                    continue
                statement = operation["stmt"]
                args = [
                    int(arg["value"]) if arg["type"] == "integer" else arg.get("value")
                    for arg in statement["args"]
                ]
                cursor = backend.execute(statement["sql"], args)
                result = {
                    "cols": [{"name": item[0]} for item in cursor.description or ()],
                    "rows": [[
                        {"type": "null"} if value is None else
                        {"type": "integer" if isinstance(value, int) else "text", "value": str(value)}
                        for value in row
                    ] for row in cursor.fetchall()],
                    "affected_row_count": max(0, cursor.rowcount),
                }
                results.append({"type": "ok", "response": {"type": "execute", "result": result}})
            closed = payload["requests"][-1]["type"] == "close"
            return httpx2.Response(200, json={"baton": None if closed else "stream", "results": results})

        client = httpx2.Client
        transport = httpx2.MockTransport(pipeline)
        monkeypatch.setattr("services.turso.httpx2.Client", lambda **kwargs: client(transport=transport, **kwargs))
        file = tmp_path / "local.sqlite3"
        options = {"database_url": "libsql://journal.example", "auth_token": "test-only-token"}
        hosted = Journal(file, **options)
        analysis = analysis_factory()
        scan_id = hosted.save_scan("owner", analysis, decide(analysis), "demo-model", 120)
        assert hosted.impact("owner")["metrics"]["pending"] == 1

        another_instance = Journal(file, **options)
        another_instance.complete("owner", scan_id)
        assert hosted.impact("owner")["metrics"]["completed"] == 1
        assert hosted.impact("other")["metrics"]["scanned"] == 0
        with pytest.raises(ScanConflict):
            hosted.complete("owner", scan_id)
        another_instance.reset("owner")
        assert hosted.impact("owner")["history"] == []
        assert not file.exists()
