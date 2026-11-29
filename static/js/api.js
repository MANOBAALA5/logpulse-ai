export async function fetchDashboardState() {
  const res = await fetch("api/state");
  if (!res.ok) throw new Error(`State request failed (${res.status})`);
  return res.json();
}

export async function postSimulateLog(isIncident) {
  const res = await fetch(`api/logs/simulate?incident=${Boolean(isIncident)}`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(`Simulation request failed (${res.status})`);
  return res.json();
}

export async function postToggleStream() {
  const res = await fetch("api/stream/toggle", { method: "POST" });
  if (!res.ok) throw new Error(`Stream toggle failed (${res.status})`);
  return res.json();
}

export async function postEngineerDecision(logId, decision, engineerId = "SRE_ONCALL_MANO") {
  const res = await fetch("api/decisions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ log_id: logId, decision, engineer_id: engineerId }),
  });
  if (!res.ok) throw new Error(`Decision failed (${res.status})`);
  return res.json();
}