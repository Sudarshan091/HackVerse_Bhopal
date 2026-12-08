import { api, categoryLabels, jsonPost, node, routeLabels, setText, showText } from "./common.js";

const dialog = node("reset-dialog");
const resetButton = node("reset-journal");
const clearButton = node("confirm-reset");
const cancelButton = node("cancel-reset");
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const weight = new Intl.NumberFormat("en-IN", { style: "unit", unit: "kilogram", maximumFractionDigits: 3 });
let loading = false;

function element(tag, text, className) {
  const newElement = document.createElement(tag);
  if (text) newElement.textContent = text;
  if (className) newElement.className = className;
  return newElement;
}

function scanRow(scan) {
  const row = element("li", "", "history-row");
  const detail = element("div");
  const itemName = scan.is_waste_item && scan.category !== "unknown" ? scan.item_name || "Household item" : "Unidentified item";
  const time = element("time", dateFormat.format(new Date(scan.created_at)));
  time.dateTime = scan.created_at;
  const metadata = element("p", "", "micro");
  metadata.append(document.createTextNode(`${categoryLabels[scan.category]} · `), time);
  const scanLink = element("a", itemName, "history-link");
  scanLink.href = `/?scan=${scan.scan_id}`;
  detail.append(scanLink, metadata);
  if (scan.hazard_flagged) detail.append(element("span", "Hazard flagged", "hazard-tag"));
  const recovery = element("div", "", "history-recovery");
  const route = scan.completed_route || scan.recommended_route;
  const status = scan.completed_at ? "Completed" : route === "needs_confirmation" ? "Needs confirmation" : "Pending";
  if (route !== "needs_confirmation") recovery.append(element("strong", routeLabels[route]));
  recovery.append(element("span", status, scan.completed_at ? "tag completed-tag" : "tag"));
  row.append(detail, recovery);
  return row;
}

function routeRow(route, total) {
  const row = element("li");
  const name = routeLabels[route.route];
  const label = element("div", "", "breakdown-label");
  label.append(element("span", name), element("strong", String(route.count)));
  const meter = element("progress");
  meter.max = total;
  meter.value = route.count;
  meter.setAttribute("aria-label", `${name}: ${route.count} of ${total} completed actions`);
  row.append(label, meter);
  return row;
}

function render(data) {
  const { metrics, routes, history } = data;
  setText("scanned-count", metrics.scanned);
  setText("completed-count", metrics.completed);
  setText("pending-count", metrics.pending);
  setText("hazard-count", metrics.hazards);
  setText("safety-override-count", metrics.safety_overrides ?? 0);
  const total = metrics.completed + metrics.pending;
  const meter = node("completion-meter");
  meter.hidden = total === 0;
  meter.max = total || 1;
  meter.value = metrics.completed;
  setText("completion-caption", total ? `${metrics.completed} of ${total} tracked actions completed` : "Your first tracked action will appear here.");
  const hasValue = metrics.value_inr !== null;
  const hasWeight = metrics.weight_kg !== null;
  node("reported-values").hidden = !hasValue && !hasWeight;
  node("reported-value").hidden = !hasValue;
  node("reported-weight").hidden = !hasWeight;
  if (hasValue) setText("value-total", rupees.format(metrics.value_inr));
  if (hasWeight) setText("weight-total", weight.format(metrics.weight_kg));
  node("history-list").replaceChildren(...history.map(scanRow));
  node("history-empty").hidden = Boolean(metrics.scanned);
  node("journal-data").hidden = !metrics.scanned;
  node("route-breakdown").replaceChildren(...routes.map((route) => routeRow(route, metrics.completed)));
  node("route-breakdown").hidden = !routes.length;
  node("routes-empty").hidden = Boolean(routes.length);
  resetButton.hidden = !metrics.scanned;
  node("impact-scan").hidden = !metrics.scanned;
  node("journal").hidden = false;
}

async function load(successMessage = "") {
  if (loading) return;
  loading = true;
  node("retry-journal").disabled = true;
  setText("journal-status", "Loading your journal…");
  try {
    render(await api("/api/impact"));
    node("journal-error-state").hidden = true;
  } catch (error) {
    setText("journal-error", error.message);
    node("journal-error-state").hidden = false;
  } finally {
    setText("journal-status", successMessage);
    node("retry-journal").disabled = false;
    loading = false;
  }
}

resetButton.addEventListener("click", () => {
  showText("reset-error", "");
  setText("reset-status", "");
  dialog.showModal();
});
cancelButton.addEventListener("click", () => dialog.close());
dialog.addEventListener("cancel", (event) => {
  if (clearButton.disabled) event.preventDefault();
});
clearButton.addEventListener("click", async () => {
  if (clearButton.disabled) return;
  clearButton.disabled = true;
  cancelButton.disabled = true;
  showText("reset-error", "");
  setText("reset-status", "Clearing your journal…");
  try {
    await api("/api/reset", jsonPost({ confirmed: true }));
    dialog.close();
    await load("Your journal was cleared.");
    if (!node("history-empty").hidden) node("first-scan").focus();
  } catch (error) {
    showText("reset-error", error.message);
    setText("reset-status", "");
  } finally {
    clearButton.disabled = false;
    cancelButton.disabled = false;
    if (dialog.open) clearButton.focus();
  }
});
node("retry-journal").addEventListener("click", () => load());
window.addEventListener("pageshow", (event) => { if (event.persisted) load(); });
load();
