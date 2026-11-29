export function subscribeToLogStream(onEvent) {
  const evtSource = new EventSource("api/stream");
  evtSource.addEventListener("log_processed", () => onEvent("log_processed"));
  evtSource.addEventListener("decision_applied", () => onEvent("decision_applied"));
  return evtSource;
}