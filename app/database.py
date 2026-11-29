import json
import sqlite3
from datetime import datetime, timezone
from app.config import settings


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.SQLITE_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Creates OLTP tables and seeds initial microservice health baselines."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS services (
                service_name TEXT PRIMARY KEY,
                owner_team TEXT NOT NULL,
                version TEXT NOT NULL,
                cpu_percent REAL NOT NULL,
                memory_percent REAL NOT NULL,
                status TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS logs (
                log_id TEXT PRIMARY KEY,
                service_name TEXT NOT NULL,
                level TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL,
                rca_json TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_id TEXT NOT NULL,
                service_name TEXT NOT NULL,
                decision TEXT NOT NULL,
                engineer_id TEXT NOT NULL,
                notes TEXT,
                decided_at TEXT NOT NULL
            );
            """
        )

        # Idempotent seed of 3 realistic production microservices
        cur = conn.execute("SELECT COUNT(*) FROM services")
        if cur.fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO services VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("auth-api", "Identity-SRE", "v2.14.1", 34.5, 52.0, "HEALTHY"),
                    ("payment-gateway", "Core-FinTech-SRE", "v4.8.0", 41.2, 61.5, "HEALTHY"),
                    ("search-index", "Discovery-SRE", "v1.19.3", 28.0, 48.0, "HEALTHY"),
                ],
            )


def get_service_health(service_name: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM services WHERE service_name = ?", (service_name,)
        ).fetchone()
        return dict(row) if row else None


def get_recent_service_logs(service_name: str, limit: int = 5) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT log_id, level, latency_ms, message, timestamp, status
            FROM logs
            WHERE service_name = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (service_name, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def save_log_event(event: dict, status: str, rca_report: dict | None = None) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO logs
            (log_id, service_name, level, latency_ms, message, timestamp, status, rca_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["log_id"],
                event["service_name"],
                event["level"],
                event["latency_ms"],
                event["message"],
                event["timestamp"],
                status,
                json.dumps(rca_report) if rca_report else None,
            ),
        )
        if status == "PENDING_REVIEW":
            conn.execute(
                "UPDATE services SET status = 'DEGRADED', cpu_percent = 92.4 WHERE service_name = ?",
                (event["service_name"],),
            )


def apply_engineer_decision(log_id: str, decision: str, engineer_id: str, notes: str = "") -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT service_name FROM logs WHERE log_id = ?", (log_id,)).fetchone()
        if not row:
            raise ValueError(f"Log ID {log_id} not found.")
        service_name = row["service_name"]

        conn.execute("UPDATE logs SET status = ? WHERE log_id = ?", (decision, log_id))
        if decision == "RESTART_APPROVED":
            conn.execute(
                "UPDATE services SET status = 'HEALTHY', cpu_percent = 32.0 WHERE service_name = ?",
                (service_name,),
            )

        conn.execute(
            """
            INSERT INTO audit_logs (log_id, service_name, decision, engineer_id, notes, decided_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (log_id, service_name, decision, engineer_id, notes, now_iso),
        )
    return {"log_id": log_id, "service_name": service_name, "decision": decision, "decided_at": now_iso}