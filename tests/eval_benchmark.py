import time
from app.database import init_db
from app.rca_agent import investigate_incident
from app.schemas import LogEvent
from app.triage_engine import evaluate_log_triage

EVAL_CASES = [
    {
        "expected_incident": False,
        "label": "Routine Auth Token Verify (INFO)",
        "event": LogEvent(
            log_id="EVAL_01",
            service_name="auth-api",
            level="INFO",
            latency_ms=42.0,
            message="POST /v1/auth/verify 200 OK",
            timestamp="2026-11-29T17:20:00Z",
        ),
    },
    {
        "expected_incident": False,
        "label": "Routine Search Cache Hit (DEBUG)",
        "event": LogEvent(
            log_id="EVAL_02",
            service_name="search-index",
            level="DEBUG",
            latency_ms=18.5,
            message="GET /v1/search/query 200 OK — cache hit",
            timestamp="2026-11-29T17:21:00Z",
        ),
    },
    {
        "expected_incident": True,
        "label": "PostgreSQL Pool Exhaustion (auth-api)",
        "event": LogEvent(
            log_id="EVAL_03",
            service_name="auth-api",
            level="CRITICAL",
            latency_ms=2450.0,
            message="psycopg2.OperationalError: FATAL: too many clients already",
            timestamp="2026-11-29T17:22:00Z",
        ),
    },
    {
        "expected_incident": True,
        "label": "Bad Deploy HTTP 500 Spike (payment-gateway)",
        "event": LogEvent(
            log_id="EVAL_04",
            service_name="payment-gateway",
            level="ERROR",
            latency_ms=1890.0,
            message="HTTP 500 Internal Server Error: NullPointerException after v4.8.0 deploy",
            timestamp="2026-11-29T17:23:00Z",
        ),
    },
    {
        "expected_incident": True,
        "label": "Container OOMKilled Exit 137 (search-index)",
        "event": LogEvent(
            log_id="EVAL_05",
            service_name="search-index",
            level="CRITICAL",
            latency_ms=3200.0,
            message="Worker process terminated: Exit Code 137 OOMKilled",
            timestamp="2026-11-29T17:24:00Z",
        ),
    },
    {
        "expected_incident": True,
        "label": "Redis Cache Stampede Latency (search-index)",
        "event": LogEvent(
            log_id="EVAL_06",
            service_name="search-index",
            level="WARN",
            latency_ms=2150.0,
            message="RedisConnectionError: connection refused during peak query burst",
            timestamp="2026-11-29T17:25:00Z",
        ),
    },
]


def run_benchmark() -> None:
    init_db()
    tp = fp = tn = fn = 0
    latencies: list[float] = []

    print("=== LogPulse AI — Automated SRE Evaluation & Latency Benchmark ===\n")

    for case in EVAL_CASES:
        t0 = time.perf_counter()
        ev: LogEvent = case["event"]
        is_anomaly, reasons = evaluate_log_triage(ev)

        if not is_anomaly:
            predicted_incident = False
            path = "TIER-1 FAST-PATH (<1ms)"
        else:
            res = investigate_incident(ev, reasons)
            rep = res["report"]
            predicted_incident = rep.severity in {"SEV-1", "SEV-2"}
            path = f"TIER-2 AGENT ({rep.severity} | {rep.cited_runbook})"

        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        latencies.append(elapsed_ms)

        expected = case["expected_incident"]
        if predicted_incident and expected:
            tp += 1
        elif predicted_incident and not expected:
            fp += 1
        elif not predicted_incident and not expected:
            tn += 1
        else:
            fn += 1

        badge = "PASS" if predicted_incident == expected else "FAIL"
        print(f"[{badge}] {case['label']:<44} | {path:<32} | {elapsed_ms} ms")

    precision = (tp / (tp + fp) * 100) if (tp + fp) else 0.0
    recall = (tp / (tp + fn) * 100) if (tp + fn) else 0.0
    fpr = (fp / (fp + tn) * 100) if (fp + tn) else 0.0
    mean_latency = round(sum(latencies) / len(latencies), 1)

    print("\n=== Final Benchmark Metrics (Portfolio & Interview Summary) ===")
    print(f"TP={tp}, FP={fp}, TN={tn}, FN={fn}")
    print(f"Incident Precision   : {precision:.1f}%")
    print(f"Incident Recall      : {recall:.1f}%")
    print(f"False-Positive Rate  : {fpr:.1f}%")
    print(f"Mean End-to-End Lag  : {mean_latency} ms")


if __name__ == "__main__":
    run_benchmark()