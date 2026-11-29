import time
from google import genai
from google.genai import errors, types
from app.config import settings
from app.database import get_recent_service_logs, get_service_health
from app.rag_engine import search_runbooks
from app.schemas import LogEvent, RCAReport

_client = genai.Client(api_key=settings.GEMINI_API_KEY)


# --- Read-Only Investigation Tools Exposed to the SRE Agent ---
def inspect_service_health(service_name: str) -> dict:
    """Fetches current CPU, memory, version, and status of a microservice from SQLite."""
    return get_service_health(service_name) or {"error": f"Service '{service_name}' not found."}


def fetch_recent_service_logs(service_name: str, limit: int = 5) -> list[dict]:
    """Fetches the most recent log events for a microservice to detect recurring error patterns."""
    return get_recent_service_logs(service_name, limit=limit)


def lookup_sre_runbook(incident_query: str) -> list[dict]:
    """Searches internal SRE Runbooks and SEV-1/2/3 SLAs in ChromaDB for matching recovery playbooks."""
    return search_runbooks(incident_query, top_k=2)


AGENT_TOOLS = [inspect_service_health, fetch_recent_service_logs, lookup_sre_runbook]
TOOL_MAP = {fn.__name__: fn for fn in AGENT_TOOLS}


def _generate_with_fallback(contents, config: types.GenerateContentConfig):
    last_err = None
    for model_name in settings.CHAT_MODELS:
        try:
            return _client.models.generate_content(
                model=model_name, contents=contents, config=config
            )
        except errors.APIError as exc:
            last_err = exc
            if exc.code in {404, 429, 500, 503}:
                continue
            raise
    raise RuntimeError(f"All fallback Gemini models failed: {last_err}")


def investigate_incident(event: LogEvent, triage_reasons: list[str], max_steps: int = 5) -> dict:
    """
    Two-phase autonomous SRE Investigator:
    Phase 1: Tool-calling loop gathering SQLite telemetry & ChromaDB runbooks.
    Phase 2: Constrained Pydantic RCAReport JSON synthesis.
    """
    start_time = time.perf_counter()
    tools_used: list[str] = []
    steps_taken = 0

    system_prompt = (
        "You are an elite Principal Site Reliability Engineer (SRE) investigating a live production alert. "
        "Before concluding, ALWAYS call inspect_service_health, fetch_recent_service_logs, and lookup_sre_runbook "
        "to verify infrastructure state, recent error history, and the exact official Runbook ID + SLA."
    )

    messages: list = [
        (
            f"ALERT TRIGGERED:\n"
            f"- Log ID: {event.log_id}\n"
            f"- Service: {event.service_name}\n"
            f"- Level: {event.level} | Latency: {event.latency_ms} ms\n"
            f"- Message: {event.message}\n"
            f"- Triage Flags: {', '.join(triage_reasons)}\n\n"
            f"Investigate using your tools and summarize your technical findings."
        )
    ]

    phase1_config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        tools=AGENT_TOOLS,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.1,
    )

    findings_text = ""
    while steps_taken < max_steps:
        steps_taken += 1
        response = _generate_with_fallback(messages, phase1_config)
        candidate = response.candidates[0].content
        messages.append(candidate)

        if not response.function_calls:
            findings_text = response.text or ""
            break

        tool_response_parts = []
        for call in response.function_calls:
            fn_name = call.name
            fn_args = dict(call.args or {})
            tools_used.append(f"{fn_name}({fn_args})")

            tool_fn = TOOL_MAP.get(fn_name)
            result = tool_fn(**fn_args) if tool_fn else {"error": f"Unknown tool {fn_name}"}

            tool_response_parts.append(
                types.Part.from_function_response(name=fn_name, response={"result": result})
            )
        messages.append(types.Content(role="user", parts=tool_response_parts))

    # Phase 2: Constrained Pydantic JSON Synthesis
    synthesis_prompt = (
        f"Convert these SRE investigation findings into a structured RCAReport JSON.\n"
        f"Impacted Service: {event.service_name}\n"
        f"Original Error: {event.message}\n"
        f"Triage Flags: {triage_reasons}\n"
        f"Investigation Findings:\n{findings_text}"
    )
    phase2_config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=RCAReport,
        temperature=0.0,
    )
    final_res = _generate_with_fallback(synthesis_prompt, phase2_config)
    report = RCAReport.model_validate_json(final_res.text)

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 1)
    return {
        "report": report,
        "telemetry": {
            "latency_ms": elapsed_ms,
            "steps_taken": steps_taken,
            "tools_used": tools_used,
        },
    }