# LogPulse AI — Autonomous Real-Time Server Incident & RCA Engineer

**Repository:** [https://github.com/MANOBAALA5/logpulse-ai](https://github.com/MANOBAALA5/logpulse-ai)

LogPulse AI is an event-driven Site Reliability Engineering (SRE) incident triage and Root Cause Analysis (RCA) platform. It combines a sub-millisecond deterministic log filter, relational SQLite service telemetry, persistent ChromaDB SRE runbook RAG, schema-locked Pydantic verdicts, and a Human-in-the-Loop (HITL) web command center streamed over Server-Sent Events (SSE).

---

## System Architecture

```text
Live Microservice Log Stream (POST /api/logs/simulate or Background Stream)
       │
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│ Tier 1: Sub-Millisecond Deterministic Triage (app/triage_engine.py)  │
│ • Evaluates Severity (ERROR/CRITICAL), Latency > 800ms, Signatures   │
│ • Clears routine INFO/DEBUG traffic in <1ms ($0 LLM cost)            │
└──────┬───────────────────────────────────────────────────────┬───────┘
       │ Routine (CLEARED)                                     │ Anomaly Flagged
       ▼                                                       ▼
  SQLite OLTP Store                             ┌──────────────────────────────────────────┐
  & Real-Time SSE Push                          │ Tier 2: Autonomous SRE Investigator Agent│
                                                │ • Tool 1: SQLite Service Health & Logs   │
                                                │ • Tool 2: ChromaDB SRE Runbook RAG       │
                                                │ • Phase 2: Constrained Pydantic RCAReport│
                                                └────────────────────┬─────────────────────┘
                                                                     │
                                                                     ▼
                                                ┌──────────────────────────────────────────┐
                                                │ Tier 3: Human-in-the-Loop Command UI     │
                                                │ • Real-Time SSE Alert Escalation         │
                                                │ • Engineer Approval (Restart / Escalate) │
                                                │ • Immutable SQLite Audit Trail           │
                                                └──────────────────────────────────────────┘