from app.database import apply_engineer_decision, get_service_health, init_db, save_log_event
from app.schemas import LogEvent, RCAReport
from app.triage_engine import evaluate_log_triage


def test_routine_log_cleared_fast():
    init_db()
    ev = LogEvent(
        log_id="UNIT_OK_01",
        service_name="auth-api",
        level="INFO",
        latency_ms=45.0,
        message="GET /v1/health 200 OK",
        timestamp="2026-11-29T17:10:00Z",
    )
    is_anomaly, reasons = evaluate_log_triage(ev)
    assert is_anomaly is False
    assert reasons == []


def test_critical_log_and_latency_flagged():
    init_db()
    ev = LogEvent(
        log_id="UNIT_ERR_01",
        service_name="payment-gateway",
        level="CRITICAL",
        latency_ms=2100.0,
        message="psycopg2.OperationalError: too many clients already",
        timestamp="2026-11-29T17:11:00Z",
    )
    is_anomaly, reasons = evaluate_log_triage(ev)
    assert is_anomaly is True
    assert len(reasons) >= 2


def test_hitl_decision_restores_service_and_audits():
    init_db()
    ev = {
        "log_id": "UNIT_HITL_01",
        "service_name": "search-index",
        "level": "CRITICAL",
        "latency_ms": 3000.0,
        "message": "Exit Code 137 OOMKilled",
        "timestamp": "2026-11-29T17:12:00Z",
    }
    report = RCAReport(
        severity="SEV-1",
        root_cause_summary="Container OOMKilled due to heap exhaustion.",
        cited_runbook="RB-MEM-02",
        impacted_service="search-index",
        recommended_action="RESTART_SERVICE",
        confidence_score=96,
    )
    save_log_event(ev, status="PENDING_REVIEW", rca_report=report.model_dump())
    assert get_service_health("search-index")["status"] == "DEGRADED"

    res = apply_engineer_decision("UNIT_HITL_01", "RESTART_APPROVED", "SRE_TESTER")
    assert res["decision"] == "RESTART_APPROVED"
    assert get_service_health("search-index")["status"] == "HEALTHY"