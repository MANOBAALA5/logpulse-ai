import {
  fetchDashboardState,
  postEngineerDecision,
  postSimulateLog,
  postToggleStream,
} from "./api.js";
import { renderDashboard } from "./render.js";
import { subscribeToLogStream } from "./stream.js";

let state = { logs: [], services: [], audit_logs: [], stream_running: false };
let toastTimer = null;

function notify(msg, isError = false) {
  const banner = document.getElementById("statusToast");
  banner.textContent = msg;
  banner.className = isError
    ? "text-xs px-3 py-2 rounded-lg bg-rose-950 border border-rose-700 text-rose-200"
    : "text-xs px-3 py-2 rounded-lg bg-slate-900 border border-emerald-700 text-emerald-200";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    banner.className = "hidden";
  }, 4000);
}

async function syncState() {
  try {
    state = await fetchDashboardState();
    renderDashboard(state);
  } catch {
    notify("Sync failed — check FastAPI server status.", true);
  }
}

async function onSimulate(isIncident, btn) {
  btn.disabled = true;
  notify(isIncident ? "Injecting CRITICAL failure & waking SRE Agent..." : "Ingesting routine INFO log via <1ms Tier-1 filter...");
  try {
    await postSimulateLog(isIncident);
    await syncState();
    notify(isIncident ? "RCA report generated and escalated for HITL sign-off." : "Routine log cleared in <1ms ($0 LLM cost).");
  } catch {
    notify("Simulation failed.", true);
  } finally {
    btn.disabled = false;
  }
}

async function onToggleStream(btn) {
  btn.disabled = true;
  try {
    const res = await postToggleStream();
    state.stream_running = res.stream_running;
    renderDashboard(state);
    notify(state.stream_running ? "Background log stream active (5s interval)." : "Background log stream paused.");
  } catch {
    notify("Stream toggle failed.", true);
  } finally {
    btn.disabled = false;
  }
}

async function onDecision(logId, decision, btn) {
  btn.disabled = true;
  try {
    await postEngineerDecision(logId, decision, "SRE_ONCALL_MANO");
    await syncState();
    notify(`Audit recorded: ${logId} -> ${decision}`);
  } catch {
    notify("Failed to apply engineer decision.", true);
    btn.disabled = false;
  }
}

document.getElementById("btnSimRoutine").addEventListener("click", (e) => onSimulate(false, e.currentTarget));
document.getElementById("btnSimCrash").addEventListener("click", (e) => onSimulate(true, e.currentTarget));
document.getElementById("streamBtn").addEventListener("click", (e) => onToggleStream(e.currentTarget));

document.getElementById("alertsContainer").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-action='decide']");
  if (!btn) return;
  onDecision(btn.dataset.logId, btn.dataset.decision, btn);
});

subscribeToLogStream(() => syncState());
syncState();