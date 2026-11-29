import sqlite3
from app.config import settings


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.SQLITE_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _decrement_patch_version(version: str) -> str:
    parts = version.lstrip("v").split(".")
    if len(parts) == 3 and parts[2].isdigit() and int(parts[2]) > 0:
        return f"v{parts[0]}.{parts[1]}.{int(parts[2]) - 1}"
    return f"{version}-prev"


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS services (
                service_name TEXT PRIMARY KEY,
                owner_team TEXT NOT NULL,
                version TEXT NOT NULL,
                replicas INTEGER DEFAULT 2,
                cpu_percent REAL NOT NULL,
                memory_percent REAL NOT NULL,
                status TEXT DEFAULT 'HEALTHY'
            );

            CREATE TABLE IF NOT EXISTS logs (
                log_id TEXT PRIMARY KEY,
                service_name TEXT NOT NULL,
                level TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status TEXT DEFAULT 'CLEARED',
                rca_json TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_id TEXT NOT NULL,
                service_name TEXT NOT NULL,
                engineer_id TEXT NOT NULL,
                decision TEXT NOT NULL,
                notes TEXT,
                decided_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # Backfill replicas column if upgrading an existing local SQLite file
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(services)").fetchall()}
        if "replicas" not in cols:
            conn.execute("ALTER TABLE services ADD COLUMN replicas INTEGER DEFAULT 2")

        if conn.execute("SELECT COUNT(*) FROM services").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO services (service_name, owner_team, version, replicas, cpu_percent, memory_percent, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    ("auth-api", "Identity-SRE", "v2.14.1", 3, 34.5, 52.0, "HEALTHY"),
                    ("payment-gateway", "Core-FinTech-SRE", "v4.8.0", 4, 41.2, 61.5, "HEALTHY"),
                    ("search-index", "Discovery-SRE", "v1.19.3", 2, 28.0, 46.0, "HEALTHY"),
                ],
            )


def reset_demo_data() -> None:
    """Clears simulated/test logs and audit entries and restores clean baseline fleet health."""
    with get_connection() as conn:
        conn.execute("DELETE FROM logs")
        conn.execute("DELETE FROM audit_logs")
        conn.execute("DELETE FROM services")
    init_db()


def get_service_health(service_name: str) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM services WHERE service_name = ?", (service_name,)
        ).fetchone()
        return dict(row) if row else None


def get_recent_service_logs(service_name: str, limit: int = 5) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT log_id, level, latency_ms, message, timestamp, status FROM logs WHERE service_name = ? ORDER BY timestamp DESC LIMIT ?",
            (service_name, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def save_log_event(log_data: dict, status: str, rca_report: dict | None = None) -> None:
    import json

    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO logs
            (log_id, service_name, level, latency_ms, message, timestamp, status, rca_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log_data["log_id"],
                log_data["service_name"],
                log_data["level"],
                log_data["latency_ms"],
                log_data["message"],
                log_data["timestamp"],
                status,
                json.dumps(rca_report) if rca_report else None,
            ),
        )
        if status == "PENDING_REVIEW":
            conn.execute(
                "UPDATE services SET status = 'DEGRADED', cpu_percent = 91.5 WHERE service_name = ?",
                (log_data["service_name"],),
            )


def apply_engineer_decision(
    log_id: str, decision: str, engineer_id: str, notes: str = ""
) -> dict:
    with get_connection() as conn:
        log_row = conn.execute(
            "SELECT service_name FROM logs WHERE log_id = ?", (log_id,)
        ).fetchone()
        if not log_row:
            raise ValueError(f"Log ID '{log_id}' not found.")

        service_name = log_row["service_name"]
        svc_row = conn.execute(
            "SELECT version, replicas, cpu_percent FROM services WHERE service_name = ?",
            (service_name,),
        ).fetchone()

        conn.execute("UPDATE logs SET status = ? WHERE log_id = ?", (decision, log_id))

        action_detail = notes
        if decision == "RESTART_APPROVED":
            conn.execute(
                "UPDATE services SET status = 'HEALTHY', cpu_percent = 32.0, memory_percent = 48.0 WHERE service_name = ?",
                (service_name,),
            )
            action_detail = action_detail or "Container pool restarted; CPU/heap reclaimed."
        elif decision == "ROLLBACK_APPROVED" and svc_row:
            prev_ver = _decrement_patch_version(svc_row["version"])
            conn.execute(
                "UPDATE services SET status = 'HEALTHY', version = ?, cpu_percent = 35.0, memory_percent = 50.0 WHERE service_name = ?",
                (prev_ver, service_name),
            )
            action_detail = action_detail or f"Rolled back image {svc_row['version']} -> {prev_ver}."
        elif decision == "SCALE_APPROVED" and svc_row:
            new_replicas = int(svc_row["replicas"] or 2) + 2
            conn.execute(
                "UPDATE services SET status = 'HEALTHY', replicas = ?, cpu_percent = 38.0 WHERE service_name = ?",
                (new_replicas, service_name),
            )
            action_detail = action_detail or f"Scaled fleet {svc_row['replicas']} -> {new_replicas} replicas."
        elif decision == "ACKNOWLEDGED_ESCALATED":
            action_detail = action_detail or "Escalated to Tier-3 infrastructure on-call; service remains DEGRADED."

        conn.execute(
            "INSERT INTO audit_logs (log_id, service_name, engineer_id, decision, notes) VALUES (?, ?, ?, ?, ?)",
            (log_id, service_name, engineer_id, decision, action_detail),
        )
        return {
            "log_id": log_id,
            "service_name": service_name,
            "decision": decision,
            "action_detail": action_detail,
        }
    
def reset_demo_data() -> None:
    """Drops and recreates clean schema tables with baseline fleet health."""
    with get_connection() as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS logs;
            DROP TABLE IF EXISTS audit_logs;
            DROP TABLE IF EXISTS services;
            """
        )
    init_db()