import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hmac import digest
from pathlib import Path
from threading import Lock
from time import time
from uuid import uuid4

from schemas import AIAnalysis, Decision
from services.decision_engine import explain_recovery
from services.turso import TursoConnection

SCANS_SQL = """
CREATE TABLE IF NOT EXISTS scans (
    id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    created_at TEXT NOT NULL,
    analysis TEXT NOT NULL,
    decision TEXT NOT NULL,
    model TEXT NOT NULL,
    latency_ms INTEGER NOT NULL,
    UNIQUE (id, owner)
);
CREATE INDEX IF NOT EXISTS scans_owner_created ON scans (owner, created_at DESC);
"""
ACTIONS_SQL = """
CREATE TABLE IF NOT EXISTS actions (
    scan_id TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    route TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    value_paise INTEGER CHECK (value_paise >= 0),
    weight_grams INTEGER CHECK (weight_grams >= 0),
    FOREIGN KEY (scan_id, owner) REFERENCES scans (id, owner) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS actions_owner_route ON actions (owner, route);
"""
RATE_SQL = """
CREATE TABLE IF NOT EXISTS live_scan_budget (
    bucket TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (bucket, expires_at)
);
CREATE INDEX IF NOT EXISTS live_scan_budget_expiry ON live_scan_budget (expires_at);
"""


class ScanNotFound(LookupError):
    pass


class ScanConflict(ValueError):
    pass


class InvalidAnswer(ValueError):
    pass


class InvalidRoute(ValueError):
    pass


class ScanRateLimited(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


class Journal:
    def __init__(self, path, *, database_url="", auth_token=""):
        self.path = Path(path)
        self.database_url = database_url
        self.auth_token = auth_token
        self._initialized = False
        self._initialize_lock = Lock()

    def connect(self):
        if self.database_url:
            connection = TursoConnection(self.database_url, self.auth_token)
        else:
            connection = sqlite3.connect(self.path, timeout=5, autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL)
            connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA foreign_keys = ON")
        except Exception:
            connection.close()
            raise
        return connection

    def initialize(self):
        with self._initialize_lock:
            if self._initialized:
                return
            if not self.database_url:
                self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with closing(self.connect()) as connection:
                connection.executescript(SCANS_SQL + ACTIONS_SQL + RATE_SQL)
            self._initialized = True

    @contextmanager
    def transaction(self, *, write=False):
        if not self._initialized:
            self.initialize()
        with closing(self.connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection

    def reserve_live_scan(self, address, secret, limits):
        now = int(time())
        with self.transaction(write=True) as connection:
            for period, client_cap, shared_cap in limits:
                expires_at = (now // period + 1) * period
                fingerprint = digest(secret, f"{expires_at}:{address}".encode(), "sha256").hex()
                for bucket, cap in ((f"{period}:client:{fingerprint}", client_cap), (f"{period}:global", shared_cap)):
                    reserved = connection.execute(
                        """
                        INSERT INTO live_scan_budget (bucket, expires_at) VALUES (?, ?)
                        ON CONFLICT (bucket, expires_at) DO UPDATE SET attempts = attempts + 1
                        WHERE attempts < ?
                        """,
                        (bucket, expires_at, cap),
                    )
                    if reserved.rowcount != 1:
                        raise ScanRateLimited(expires_at - now)
            connection.execute("DELETE FROM live_scan_budget WHERE expires_at <= ?", (now,))

    def save_scan(self, owner, analysis, decision, model, latency_ms):
        scan_id = uuid4().hex
        with self.transaction(write=True) as connection:
            connection.execute(
                """
                INSERT INTO scans (id, owner, created_at, analysis, decision, model, latency_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scan_id, owner, datetime.now(UTC).isoformat(), analysis.model_dump_json(),
                    decision.model_dump_json(), model, latency_ms,
                ),
            )
        return scan_id

    @staticmethod
    def owned_scan(connection, owner, scan_id):
        scan = connection.execute(
            "SELECT * FROM scans WHERE id = ? AND owner = ?", (scan_id, owner)
        ).fetchone()
        if scan is None:
            raise ScanNotFound("This scan could not be found in your journal.")
        return scan

    def refine(self, owner, scan_id, answer, decide):
        with self.transaction(write=True) as connection:
            scan = self.owned_scan(connection, owner, scan_id)
            analysis = AIAnalysis.model_validate_json(scan["analysis"])
            decision = Decision.model_validate_json(scan["decision"])
            if decision.clarification_answer == answer:
                return analysis, decision, scan["model"], scan["latency_ms"]
            if decision.clarification_answer is not None:
                raise ScanConflict("This scan already has a condition response.")
            if answer not in {option.id for option in decision.clarification_options}:
                raise InvalidAnswer("Choose one of the answers offered for this scan.")
            decision = decide(analysis, answer)
            connection.execute(
                "UPDATE scans SET decision = ? WHERE id = ? AND owner = ?",
                (decision.model_dump_json(), scan_id, owner),
            )
            return analysis, decision, scan["model"], scan["latency_ms"]

    def get_scan(self, owner, scan_id):
        with self.transaction() as connection:
            scan = self.owned_scan(connection, owner, scan_id)
            action = connection.execute(
                "SELECT route FROM actions WHERE scan_id = ? AND owner = ?", (scan_id, owner)
            ).fetchone()
            return scan, action

    def complete(self, owner, scan_id, route=None, value_inr=None, weight_kg=None):
        with self.transaction(write=True) as connection:
            scan = self.owned_scan(connection, owner, scan_id)
            decision = Decision.model_validate_json(scan["decision"])
            if not decision.can_complete:
                raise ScanConflict("Finish identifying the item or confirming its condition before logging an action.")
            route = route or decision.route
            if route not in (decision.route, *decision.alternatives):
                raise InvalidRoute("Choose one of the routes offered for this scan.")
            inserted = connection.execute(
                """
                INSERT INTO actions (scan_id, owner, route, completed_at, value_paise, weight_grams)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (scan_id) DO NOTHING
                """,
                (
                    scan_id, owner, route, datetime.now(UTC).isoformat(),
                    None if value_inr is None else int(value_inr * 100),
                    None if weight_kg is None else int(weight_kg * 1000),
                ),
            )
            if inserted.rowcount != 1:
                raise ScanConflict("An action for this scan has already been saved to My Impact.")
            return route

    def impact(self, owner):
        with self.transaction() as connection:
            counts = connection.execute(
                """
                SELECT COUNT(*) AS scanned, COUNT(a.scan_id) AS completed,
                       COUNT(CASE WHEN a.scan_id IS NULL AND (
                           json_extract(s.decision, '$.can_complete') = 1 OR
                           json_array_length(s.decision, '$.clarification_options') > 0
                       ) THEN 1 END) AS pending,
                       COUNT(CASE WHEN json_array_length(s.decision, '$.hazards') > 0 THEN 1 END) AS hazards,
                       SUM(a.value_paise) AS value_paise, SUM(a.weight_grams) AS weight_grams
                FROM scans AS s LEFT JOIN actions AS a ON a.scan_id = s.id AND a.owner = s.owner
                WHERE s.owner = ?
                """,
                (owner,),
            ).fetchone()
            routes = connection.execute(
                "SELECT route, COUNT(*) AS count FROM actions WHERE owner = ? GROUP BY route ORDER BY count DESC, route",
                (owner,),
            ).fetchall()
            rows = connection.execute(
                """
                SELECT s.id AS scan_id, s.created_at, a.completed_at, a.route AS completed_route,
                       json_extract(s.analysis, '$.item_name') AS item_name,
                       json_extract(s.analysis, '$.category') AS category,
                       json_extract(s.analysis, '$.is_waste_item') AS is_waste_item,
                       json_extract(s.decision, '$.route') AS recommended_route,
                       json_array_length(s.decision, '$.hazards') > 0 AS hazard_flagged
                FROM scans AS s LEFT JOIN actions AS a ON a.scan_id = s.id AND a.owner = s.owner
                WHERE s.owner = ? ORDER BY s.created_at DESC, s.id DESC LIMIT 20
                """,
                (owner,),
            ).fetchall()
            changed_scans = connection.execute(
                "SELECT analysis, decision FROM scans WHERE owner = ? AND json_extract(decision, '$.override_reason') IS NOT NULL",
                (owner,),
            ).fetchall()
        interventions = sum(
            explain_recovery(
                AIAnalysis.model_validate_json(scan["analysis"]),
                Decision.model_validate_json(scan["decision"]),
            )["safety_override"] is not None
            for scan in changed_scans
        )
        return {
            "metrics": {
                "scanned": counts["scanned"],
                "completed": counts["completed"],
                "pending": counts["pending"],
                "hazards": counts["hazards"],
                "safety_overrides": interventions,
                "value_inr": None if counts["value_paise"] is None else counts["value_paise"] / 100,
                "weight_kg": None if counts["weight_grams"] is None else counts["weight_grams"] / 1000,
            },
            "routes": [dict(route) for route in routes],
            "history": [dict(row) for row in rows],
        }

    def reset(self, owner):
        with self.transaction(write=True) as connection:
            connection.execute("DELETE FROM scans WHERE owner = ?", (owner,))
