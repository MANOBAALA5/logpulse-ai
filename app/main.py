import asyncio
import json
import random
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from app.config import BASE_DIR
from app.database import (
    apply_engineer_decision,
    get_connection,
    init_db,
    reset_demo_data,
    save_log_event,
)
from app.rca_agent import investigate_incident
from app.schemas import EngineerDecision, LogEvent
from app.triage_engine import evaluate_log_triage

subscribers: list[asyncio.Queue] = []
stream_running: bool = False

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="LogPulse AI — Autonomous Real-Time SRE & RCA Engineer",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

@app.post("/api/reset")
async def reset_state():
    reset_demo_data()
    await broadcast_event("state_reset", {"status": "clean"})
    return {"status": "reset_complete"}


async def broadcast_event(event_type: str, payload: dict) -> None:
    frame = f"event: {event_type}\ndata: {json.dumps(payload)}\n\n"
    for queue in list(subscribers):
        await queue.put(frame)


async def process_log_event(event: LogEvent) -> dict:
    is_anomaly, reasons = evaluate_log_triage(event)

    if not is_anomaly:
        save_log_event(event.model_dump(), status="CLEARED", rca_report=None)
        payload = {
            "log": event.model_dump(),
            "status": "CLEARED",
            "triage_reasons": [],
            "rca_report": None,
            "telemetry": None,
        }
        await broadcast_event("log_processed", payload)
        return payload

    # Run Tier-2 SRE Investigator off the main event loop
    agent_out = await asyncio.to_thread(investigate_incident, event, reasons)
    report = agent_out["report"]
    telemetry = agent_out["telemetry"]

    status = "PENDING_REVIEW" if report.severity in {"SEV-1", "SEV-2"} else "CLEARED"
    save_log_event(event.model_dump(), status=status, rca_report=report.model_dump())

    payload = {
        "log": event.model_dump(),
        "status": status,
        "triage_reasons": reasons,
        "rca_report": report.model_dump(),
        "telemetry": telemetry,
    }
    await broadcast_event("log_processed", payload)
    return payload


def _generate_sample_log(force_incident: bool = False) -> LogEvent:
    routine_samples = [
        ("auth-api", "INFO", 38.0, "POST /v1/auth/verify 200 OK — token validated"),
        ("payment-gateway", "INFO", 64.0, "POST /v2/charges/capture 200 OK — settled"),
        ("search-index", "DEBUG", 19.5, "GET /v1/search/query 200 OK — Redis cache hit"),
    ]
    incident_samples = [
        (
            "auth-api",
            "CRITICAL",
            2480.0,
            "psycopg2.OperationalError: FATAL: too many clients already on primary DB pool",
        ),
        (
            "payment-gateway",
            "ERROR",
            1920.0,
            "HTTP 500 Internal Server Error: NullPointerException in CheckoutController after v4.8.0 deploy",
        ),
        (
            "search-index",
            "CRITICAL",
            3150.0,
            "RedisConnectionError: connection refused & container memory limit exceeded (Exit Code 137 OOMKilled)",
        ),
    ]
    pool = incident_samples if force_incident else routine_samples
    svc, lvl, lat, msg = random.choice(pool)
    return LogEvent(
        log_id=f"LOG_{uuid.uuid4().hex[:6].upper()}",
        service_name=svc,
        level=lvl,
        latency_ms=lat,
        message=msg,
        timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


async def _background_log_stream():
    global stream_running
    while stream_running:
        ev = _generate_sample_log(force_incident=(random.random() < 0.25))
        await process_log_event(ev)
        await asyncio.sleep(5)


@app.get("/")
def serve_dashboard():
    return FileResponse(str(BASE_DIR / "static" / "index.html"))


@app.get("/api/state")
def get_dashboard_state():
    with get_connection() as conn:
        logs = [
            dict(r)
            for r in conn.execute("SELECT * FROM logs ORDER BY timestamp DESC LIMIT 25").fetchall()
        ]
        services = [dict(r) for r in conn.execute("SELECT * FROM services").fetchall()]
        audits = [
            dict(r)
            for r in conn.execute("SELECT * FROM audit_logs ORDER BY audit_id DESC LIMIT 15").fetchall()
        ]
    return {
        "logs": logs,
        "services": services,
        "audit_logs": audits,
        "stream_running": stream_running,
    }


@app.get("/api/stream")
async def sse_stream():
    queue: asyncio.Queue = asyncio.Queue()
    subscribers.append(queue)

    async def event_generator():
        try:
            while True:
                yield await queue.get()
        except asyncio.CancelledError:
            if queue in subscribers:
                subscribers.remove(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/stream/toggle")
async def toggle_stream():
    global stream_running
    stream_running = not stream_running
    if stream_running:
        asyncio.create_task(_background_log_stream())
    return {"stream_running": stream_running}


@app.post("/api/logs/simulate")
async def simulate_log(incident: bool = False):
    ev = _generate_sample_log(force_incident=incident)
    return await process_log_event(ev)


@app.post("/api/decisions")
async def submit_engineer_decision(decision: EngineerDecision):
    try:
        result = apply_engineer_decision(
            log_id=decision.log_id,
            decision=decision.decision,
            engineer_id=decision.engineer_id,
            notes=decision.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    await broadcast_event("decision_applied", result)
    return result