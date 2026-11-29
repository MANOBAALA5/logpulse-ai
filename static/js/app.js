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
  banner.className = `toast ${isError ? "toast-error" : "toast-success"}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    banner.className = "hidden";
  }, 4000);
}

function setButtonBusy(btn, busy) {
  btn.disabled = busy;
  btn.classList.toggle("is-loading", busy);
  btn.setAttribute("aria-busy", String(busy));
}

function updateConnectionStatus(status, label) {
  const indicator = document.getElementById("connectionStatus");
  indicator.dataset.state = status;
  document.getElementById("connectionLabel").textContent = label;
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
  setButtonBusy(btn, true);
  notify(isIncident ? "Injecting CRITICAL failure & waking SRE Agent..." : "Ingesting routine INFO log via <1ms Tier-1 filter...");
  try {
    await postSimulateLog(isIncident);
    await syncState();
    notify(isIncident ? "RCA report generated and escalated for HITL sign-off." : "Routine log cleared in <1ms ($0 LLM cost).");
  } catch {
    notify("Simulation failed.", true);
  } finally {
    setButtonBusy(btn, false);
  }
}

async function onToggleStream(btn) {
  setButtonBusy(btn, true);
  try {
    const res = await postToggleStream();
    state.stream_running = res.stream_running;
    renderDashboard(state);
    notify(state.stream_running ? "Background log stream active (5s interval)." : "Background log stream paused.");
  } catch {
    notify("Stream toggle failed.", true);
  } finally {
    setButtonBusy(btn, false);
  }
}

async function onDecision(logId, decision, btn) {
  setButtonBusy(btn, true);
  try {
    await postEngineerDecision(logId, decision, "SRE_ONCALL_MANO");
    await syncState();
    notify(`Audit recorded: ${logId} -> ${decision}`);
  } catch {
    notify("Failed to apply engineer decision.", true);
  } finally {
    setButtonBusy(btn, false);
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

const eventSource = subscribeToLogStream(() => syncState());
eventSource.addEventListener("open", () => updateConnectionStatus("connected", "SSE Connected"));
eventSource.addEventListener("error", () => updateConnectionStatus("reconnecting", "SSE Reconnecting"));
syncState();