from app.config import settings
from app.database import get_service_health
from app.schemas import LogEvent

CRITICAL_KEYWORDS = (
    "timeout",
    "oomkilled",
    "exit code 137",
    "too many clients",
    "connection refused",
    "deadlock",
    "503",
    "500 internal server error",
)


def evaluate_log_triage(event: LogEvent) -> tuple[bool, list[str]]:
    """
    Tier-1 Sub-millisecond Deterministic Log Filter (Chain of Responsibility).
    Returns (is_anomaly, triggered_reasons).
    """
    reasons: list[str] = []

    # Check 1: Explicit ERROR or CRITICAL severity level
    if event.level in {"ERROR", "CRITICAL"}:
        reasons.append(f"HIGH_SEVERITY_LOG ({event.level})")

    # Check 2: Latency SLA violation (> 800ms)
    if event.latency_ms > settings.LATENCY_THRESHOLD_MS:
        reasons.append(
            f"LATENCY_SPIKE ({event.latency_ms:.0f}ms > {settings.LATENCY_THRESHOLD_MS:.0f}ms SLA)"
        )

    # Check 3: Critical infrastructure failure signatures in message
    msg_lower = event.message.lower()
    matched_kw = [kw for kw in CRITICAL_KEYWORDS if kw in msg_lower]
    if matched_kw:
        reasons.append(f"FAILURE_SIGNATURE ({', '.join(matched_kw)})")

    # Check 4: Service already marked DEGRADED in SQLite registry
    service = get_service_health(event.service_name)
    if service and service["status"] != "HEALTHY":
        reasons.append(f"SERVICE_ALREADY_{service['status']}")

    return len(reasons) > 0, reasons