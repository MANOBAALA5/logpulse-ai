from typing import Literal
from pydantic import BaseModel, Field


class LogEvent(BaseModel):
    log_id: str
    service_name: str
    level: Literal["DEBUG", "INFO", "WARN", "ERROR", "CRITICAL"]
    latency_ms: float = Field(..., ge=0)
    message: str
    timestamp: str


class RCAReport(BaseModel):
    severity: Literal["SEV-1", "SEV-2", "SEV-3"]
    root_cause_summary: str = Field(description="Concise technical root cause identified from logs and runbooks.")
    cited_runbook: str = Field(description="Exact Runbook ID and title retrieved from ChromaDB (e.g., RB-DB-01).")
    impacted_service: str = Field(description="Primary failing microservice name.")
    recommended_action: Literal["NO_ACTION", "RESTART_SERVICE", "ROLLBACK_DEPLOY", "SCALE_REPLICAS"]
    confidence_score: int = Field(..., ge=0, le=100, description="0 to 100 confidence in root cause diagnosis.")


class EngineerDecision(BaseModel):
    log_id: str
    decision: Literal[
        "RESTART_APPROVED",
        "ROLLBACK_APPROVED",
        "SCALE_APPROVED",
        "ACKNOWLEDGED_ESCALATED",
    ]
    engineer_id: str = Field(default="SRE_ONCALL_01")
    notes: str = Field(default="")