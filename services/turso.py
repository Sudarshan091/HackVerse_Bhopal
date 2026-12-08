from contextlib import suppress
from urllib.parse import urlsplit

import httpx2


class JournalUnavailable(RuntimeError):
    pass


def _argument(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, str):
        return {"type": "text", "value": str(value)}
    raise TypeError("Unsupported journal value.")


def _read(value):
    kind = value["type"]
    if kind == "null":
        return None
    if kind == "integer":
        return int(value["value"])
    if kind == "float":
        return float(value["value"])
    if kind == "text":
        return value["value"]
    raise ValueError("Unsupported journal result.")


class TursoResult:
    def __init__(self, result):
        columns = [column["name"] for column in result["cols"]]
        self.rows = [dict(zip(columns, map(_read, row), strict=True)) for row in result["rows"]]
        self.rowcount = result["affected_row_count"]

    def fetchone(self):
        return next(iter(self.rows), None)

    def fetchall(self):
        return self.rows


class TursoConnection:
    """A bounded SQL-over-HTTP stream for one journal operation."""

    def __init__(self, url, token):
        server = urlsplit(url.strip())
        if (
            server.scheme not in ("libsql", "https", "turso")
            or not server.hostname or server.username or server.password
            or server.path not in ("", "/") or server.query or server.fragment
        ):
            raise JournalUnavailable("The hosted journal URL is invalid.")
        self.origin = server.hostname
        self.endpoint = f"https://{server.netloc}/v2/pipeline"
        self.baton = None
        self.client = httpx2.Client(
            headers={"Authorization": f"Bearer {token}"},
            timeout=4.0,
        )

    def _run(self, requests):
        try:
            response = self.client.post(self.endpoint, json={"baton": self.baton, "requests": requests})
            response.raise_for_status()
            payload = response.json()
            self.baton = payload["baton"]
            if self.baton and payload.get("base_url"):
                server = urlsplit(payload["base_url"])
                host = server.hostname or ""
                same_provider = self.origin.endswith(".turso.io") and host.endswith(".turso.io")
                if server.scheme != "https" or server.username or server.password or not (same_provider or host == self.origin):
                    raise ValueError("Unrecognized journal server.")
                self.endpoint = f"https://{server.netloc}/v2/pipeline"
            results = payload["results"]
            if len(results) != len(requests) or any(result["type"] != "ok" for result in results):
                raise ValueError("Hosted journal rejected an operation.")
            return results
        except (httpx2.HTTPError, KeyError, TypeError, ValueError):
            raise JournalUnavailable("The hosted journal is temporarily unavailable. Please try again.") from None

    @staticmethod
    def _statement(sql, arguments=()):
        return {"type": "execute", "stmt": {"sql": sql, "args": [_argument(value) for value in arguments]}}

    def execute(self, sql, arguments=()):
        result, = self._run([self._statement(sql, arguments)])
        try:
            return TursoResult(result["response"]["result"])
        except (KeyError, TypeError, ValueError):
            raise JournalUnavailable("The hosted journal returned an invalid response. Please try again.") from None

    def executescript(self, script):
        # This method only receives the journal's fixed schema statements.
        self._run([self._statement(sql.strip()) for sql in script.split(";") if sql.strip()])

    def __enter__(self):
        return self

    def __exit__(self, kind, error, traceback):
        if kind is None:
            self.execute("COMMIT")
        else:
            with suppress(JournalUnavailable):
                self.execute("ROLLBACK")

    def close(self):
        try:
            if self.baton:
                with suppress(JournalUnavailable):
                    self._run([{"type": "close"}])
        finally:
            self.client.close()
