const ACTION_UI_MAP = {
  RESTART_SERVICE: { label: "Approve Service Restart", decision: "RESTART_APPROVED" },
  ROLLBACK_DEPLOY: { label: "Approve Deployment Rollback", decision: "ROLLBACK_APPROVED" },
  SCALE_REPLICAS: { label: "Approve Replica Scale-Out (+2)", decision: "SCALE_APPROVED" },
  NO_ACTION: { label: "Approve & Clear Alert", decision: "RESTART_APPROVED" },
};

function el(tag, className = "", text = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== "") node.textContent = text;
  return node;
}

export function renderDashboard(state) {
  const logs = state.logs || [];
  const services = state.services || [];
  const audits = state.audit_logs || [];

  // 1. Update Stream Button State
  const streamBtn = document.getElementById("streamBtn");
  streamBtn.textContent = state.stream_running ? "Stop Live Stream" : "Start Live Stream";
  streamBtn.setAttribute("aria-pressed", String(Boolean(state.stream_running)));

  // 2. KPI Metrics
  const pending = logs.filter((l) => l.status === "PENDING_REVIEW");
  document.getElementById("kpiTotalLogs").textContent = String(logs.length);
  document.getElementById("kpiPendingCount").textContent = String(pending.length);
  document.getElementById("kpiAuditCount").textContent = String(audits.length);

  // 3. Microservice Fleet Health
  const svcList = document.getElementById("servicesList");
  svcList.replaceChildren();
  services.forEach((svc) => {
    const row = el("div", "flex items-center justify-between py-2.5 border-b border-slate-200/80 last:border-0");
    const left = el("div");
    left.append(
      el("div", "font-semibold text-sm", `${svc.service_name} (${svc.version} • ${svc.replicas ?? 2} replicas)`),
      el("div", "text-xs opacity-75 tabular-num", `Team: ${svc.owner_team} | CPU: ${svc.cpu_percent}% | RAM: ${svc.memory_percent}%`)
    );
    const badgeClass = svc.status === "HEALTHY" ? "badge badge-ok" : "badge badge-sev1";
    row.append(left, el("span", badgeClass, svc.status === "HEALTHY" ? "✓ HEALTHY" : "⚠ DEGRADED"));
    svcList.appendChild(row);
  });

  // 4. Human-in-the-Loop Pending RCA Alerts (Action-Aligned)
  const alertsBox = document.getElementById("alertsContainer");
  alertsBox.replaceChildren();
  if (pending.length === 0) {
    alertsBox.appendChild(el("p", "text-sm opacity-75", "No active SEV-1/SEV-2 incidents awaiting engineer approval."));
  } else {
    pending.forEach((item) => {
      const rca = item.rca_json ? JSON.parse(item.rca_json) : {};
      const recAction = rca.recommended_action || "RESTART_SERVICE";
      const mapped = ACTION_UI_MAP[recAction] || ACTION_UI_MAP.RESTART_SERVICE;

      const card = el("div", "p-4 rounded-xl border border-rose-300 bg-rose-50/40 space-y-2.5");

      const top = el("div", "flex flex-wrap items-center justify-between gap-2");
      const sevClass = rca.severity === "SEV-1" ? "badge badge-sev1" : "badge badge-sev2";
      top.append(
        el("span", "font-mono text-xs font-semibold", `${item.log_id} • ${item.service_name}`),
        el("span", sevClass, `${rca.severity || "SEV-2"} • ${rca.cited_runbook || "RUNBOOK"}`)
      );

      const summary = el("p", "text-sm font-medium", rca.root_cause_summary || item.message);
      const meta = el(
        "p",
        "text-xs opacity-80 tabular-num",
        `Recommended: ${recAction} | Confidence: ${rca.confidence_score ?? 90}% | Latency: ${item.latency_ms}ms`
      );

      const actions = el("div", "flex flex-wrap gap-2 pt-1");
      const primaryBtn = el("button", "btn btn-danger text-xs", mapped.label);
      primaryBtn.dataset.action = "decide";
      primaryBtn.dataset.logId = item.log_id;
      primaryBtn.dataset.decision = mapped.decision;

      const escBtn = el("button", "btn btn-secondary text-xs", "Acknowledge & Escalate");
      escBtn.dataset.action = "decide";
      escBtn.dataset.logId = item.log_id;
      escBtn.dataset.decision = "ACKNOWLEDGED_ESCALATED";

      actions.append(primaryBtn, escBtn);
      card.append(top, summary, meta, actions);
      alertsBox.appendChild(card);
    });
  }

  // 5. Live Log Telemetry Stream
  const logStream = document.getElementById("logStreamList");
  logStream.replaceChildren();
  logs.slice(0, 12).forEach((entry) => {
    const row = el("div", "p-2.5 rounded-lg border border-slate-200/80 text-xs space-y-1");
    const hdr = el("div", "flex items-center justify-between gap-2");
    const badgeCls = entry.status === "CLEARED" ? "badge badge-ok" : "badge badge-sev1";
    hdr.append(
      el("span", "font-mono tabular-num", `[${entry.level}] ${entry.service_name} (${entry.latency_ms}ms)`),
      el("span", badgeCls, entry.status)
    );
    row.append(hdr, el("div", "font-mono opacity-80 break-all", entry.message));
    logStream.appendChild(row);
  });

  // 6. Immutable SRE Remediation Audit Log
  const auditList = document.getElementById("auditList");
  auditList.replaceChildren();
  audits.forEach((a) => {
    const row = el("div", "text-xs py-2 border-b border-slate-200/80 last:border-0 space-y-0.5");
    const top = el("div", "flex justify-between gap-2 font-mono font-semibold");
    top.append(
      el("span", "", `${a.log_id} (${a.service_name}) → ${a.decision}`),
      el("span", "opacity-75", a.engineer_id)
    );
    row.append(top);
    if (a.notes) {
      row.append(el("div", "opacity-75", a.notes));
    }
    auditList.appendChild(row);
  });
}