import { api, categoryLabels, jsonPost, node, routeLabels, setText, showText } from "./common.js";

const { uploadLimit, uploadLabel } = node("scan-form").dataset;
const upload = node("image-input");
const camera = node("camera-input");
const drop = node("drop-area");
const analyzeButton = node("analyze-photo");
const demoButtons = [...document.querySelectorAll("[data-demo-case]")];
const samplePhotos = [...document.querySelectorAll("[data-sample-photo]")];
const requestControls = [
  "choose-photo", "capture-photo", "replace-photo", "remove-photo",
  "offline-demo", "complete-action",
].map(node).concat(demoButtons);
let selectedFile;
let previewUrl;
let currentResult;
let busy = false;
let uploadState = "ready";

function setBusy(state) {
  busy = state;
  analyzeButton.disabled = state || !selectedFile || uploadState === "complete";
  requestControls.forEach((button) => { button.disabled = state; });
  document.querySelectorAll("#options button, #comparison-options button").forEach((button) => { button.disabled = state; });
}

function loading(area, message = "") {
  setText(`${area}-status`, message);
  node(`${area}-spinner`).hidden = !message;
}

function selectPhoto(file) {
  if (busy) return;
  showText("scan-error", "");
  if (file && file.size > Number(uploadLimit)) {
    showText("scan-error", `Choose an image up to ${uploadLabel}.`);
    return;
  }
  if (file && !/\.(jpe?g|png|webp)$/i.test(file.name) && !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    showText("scan-error", "Choose a JPEG, PNG, or WebP photo.");
    return;
  }
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = file ? URL.createObjectURL(file) : null;
  selectedFile = file;
  currentResult = null;
  uploadState = "ready";
  node("result").hidden = true;
  node("result-image").removeAttribute("src");
  node("pick-state").hidden = Boolean(file);
  node("preview-state").hidden = !file;
  analyzeButton.disabled = !file;
  setText("analyze-label", "Analyze photo");
  if (file) {
    node("input-preview").src = previewUrl;
    setText("filename", file.name);
    analyzeButton.focus();
  } else {
    node("input-preview").removeAttribute("src");
    node("choose-photo").focus();
  }
}

node("scan-cta").addEventListener("click", () => {
  requestAnimationFrame(() => {
    const target = selectedFile ? node("replace-photo") : node("choose-photo");
    (target.disabled ? node("scan") : target).focus({ preventScroll: true });
  });
});
node("choose-photo").addEventListener("click", () => upload.click());
node("replace-photo").addEventListener("click", () => upload.click());
node("capture-photo").addEventListener("click", () => camera.click());
node("remove-photo").addEventListener("click", () => selectPhoto(null));
for (const picker of [upload, camera]) {
  picker.addEventListener("change", () => {
    if (picker.files[0]) selectPhoto(picker.files[0]);
    picker.value = "";
  });
}
drop.addEventListener("dragover", (event) => {
  event.preventDefault();
  if (!busy) drop.classList.add("dragging");
});
drop.addEventListener("dragleave", (event) => {
  if (!drop.contains(event.relatedTarget)) drop.classList.remove("dragging");
});
drop.addEventListener("drop", (event) => {
  event.preventDefault();
  drop.classList.remove("dragging");
  if (event.dataTransfer.files[0]) selectPhoto(event.dataTransfer.files[0]);
});
node("input-preview").addEventListener("error", () => { node("input-preview").hidden = true; });
node("input-preview").addEventListener("load", () => { node("input-preview").hidden = false; });

node("scan-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy || !selectedFile || uploadState === "complete") return;
  const form = new FormData();
  form.set("image", selectedFile);
  setBusy(true);
  node("scan-form").setAttribute("aria-busy", "true");
  setText("analyze-label", "Analyzing photo…");
  loading("scan", "Gemini is examining the item. Unbin will check the suggested route.");
  showText("scan-error", "");
  try {
    const result = await api("/api/analyze", { method: "POST", body: form });
    uploadState = "complete";
    renderResult(result, previewUrl);
  } catch (error) {
    uploadState = "retry";
    showText("scan-error", error.message);
  } finally {
    loading("scan");
    node("scan-form").removeAttribute("aria-busy");
    setBusy(false);
    setText("analyze-label", uploadState === "complete" ? "Photo analyzed" : "Retry analysis");
    if (uploadState === "retry") analyzeButton.focus();
  }
});

function renderList(id, values, checklist = false) {
  node(id).replaceChildren(...values.map((value) => {
    const item = document.createElement("li");
    if (checklist) {
      const label = document.createElement("label");
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      label.append(checkbox, document.createTextNode(value));
      item.append(label);
    } else {
      item.textContent = value;
    }
    return item;
  }));
}

function pathwayRow(label, names, status) {
  const row = document.createElement("li");
  const title = document.createElement("span");
  const text = document.createElement("strong");
  row.className = `pathway ${status}`;
  title.textContent = label;
  text.textContent = names.join(" · ");
  row.append(title, text);
  return row;
}

function renderDecision(result) {
  const { analysis, decision, recovery } = result;
  const override = recovery.safety_override;
  const batterySample = result.sample_case === "battery" && Boolean(override);
  setText("route-title", routeLabels[decision.route]);
  setText("route-reason", decision.reason);
  showText("override-reason", recovery.safety_override ? "" : decision.override_reason);
  node("recommendation").classList.toggle("is-hazard", Boolean(decision.hazards.length));

  const evidence = [];
  if (batterySample) {
    evidence.push(
      ["Simulated AI recommendation", `${routeLabels[override.rejected_route]} (rejected)`],
      ["Detected condition", analysis.visible_condition],
      ["Independent safety check", "Failed"],
    );
  } else if (recovery.reported_condition) {
    evidence.push(
      [result.mode === "demo" ? "Simulated AI observation" : "AI observation", analysis.visible_condition || "Unclear from the photo."],
      ["User clarification", recovery.reported_condition],
      ["Final assessment", decision.warnings[0] || decision.uncertainty],
    );
  }
  const evidenceRows = node("evidence-rows");
  evidenceRows.replaceChildren(...evidence.map(([label, value]) => {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const detail = document.createElement("dd");
    term.textContent = label;
    detail.textContent = value;
    row.append(term, detail);
    return row;
  }));
  evidenceRows.hidden = !evidence.length;
  const pathways = [];
  if (decision.alternatives.length) {
    pathways.push(pathwayRow("Suitable alternatives", decision.alternatives.map((route) => routeLabels[route]), "pathway-alternative"));
  }
  if (recovery.ruled_out_routes.length) {
    pathways.push(pathwayRow("Ruled out", recovery.ruled_out_routes.map((route) => routeLabels[route]), "pathway-rejected"));
  }
  node("pathways").replaceChildren(...pathways);
  node("pathways").hidden = !pathways.length;
  node("decision-evidence").hidden = !evidence.length && !pathways.length;
  node("visible-condition-label").hidden = Boolean(evidence.length);
  node("condition").hidden = Boolean(evidence.length);

  const warningBox = node("warnings");
  const warnings = recovery.reported_condition ? decision.warnings.slice(1) : decision.warnings;
  warningBox.hidden = !override && !warnings.length;
  warningBox.classList.toggle("is-override", Boolean(override));
  setText("warnings-title", override ? "Safety override activated" : "Safety warning");
  showText("safety-rule", batterySample
    ? "Unbin rejected the simulated AI recommendation because it identified a potential battery hazard."
    : override?.rule);
  const rejected = override?.rejected_route;
  showText("rejected-suggestion", rejected && !batterySample ? `Rejected Gemini suggestion: ${routeLabels[rejected]}` : "");
  renderList("warnings-list", warnings);
  node("warnings-list").hidden = !warnings.length;
}

function renderResult(result, photo, refined = false) {
  currentResult = result;
  const { analysis, decision, recovery } = result;
  const isSample = result.mode === "demo";
  const recognized = analysis.is_waste_item && analysis.category !== "unknown";
  setText("result-kicker", isSample ? "Sample analysis" : "Item scan");
  setText("result-title", recognized ? analysis.item_name || "Household item" : "Item not recognized");
  setText("result-category", categoryLabels[analysis.category]);
  setText("item-detail-title", isSample ? "Sample observations" : "Gemini observations");
  setText("condition", analysis.visible_condition || "Unclear from this photo");
  setText("materials", analysis.materials.join(", ") || "Unclear from this photo");
  setText("uncertainty", decision.uncertainty);
  setText("disposal-note", decision.disposal_note);
  setText("scan-meta", isSample ? "" : `${result.model} · ${(result.latency_ms / 1000).toFixed(1)} s`);
  renderList("observations", analysis.visual_observations.length ? analysis.visual_observations : ["No reliable visual observations."]);
  renderList("checklist", decision.steps, true);
  renderList("prohibited", decision.prohibited_actions);
  node("demo-notice").hidden = !isSample;
  demoButtons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.demoCase === result.sample_case)));
  samplePhotos.forEach((figure) => { figure.hidden = figure.dataset.samplePhoto !== result.sample_case; });
  showText("sample-error", "");
  const resultImage = node("result-image");
  resultImage.hidden = !photo;
  if (photo) resultImage.src = photo;
  else resultImage.removeAttribute("src");
  node("next-steps").hidden = Boolean(decision.clarification_options.length);
  renderDecision(result);
  renderClarification(decision, isSample);
  renderComparison(result);
  renderActionForm(result);
  node("result").hidden = false;
  node(refined ? "route-title" : "result-title").focus({ preventScroll: true });
  node(refined ? "recommendation" : "result").scrollIntoView({ block: "start" });
}

function renderClarification(decision, isSample) {
  node("clarification").hidden = isSample || !decision.clarification_options.length;
  setText("question", decision.clarification_question);
  loading("refine");
  showText("refine-error", "");
  node("options").replaceChildren(...decision.clarification_options.map((option) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button option clarification-option";
    button.textContent = option.label;
    button.addEventListener("click", () => refine(option.id, button));
    return button;
  }));
}

function renderComparison(result) {
  const options = result.comparison ?? [];
  node("demo-comparison").hidden = !options.length;
  loading("compare");
  showText("compare-error", "");
  node("comparison-options").replaceChildren(...options.map((option) => {
    const button = document.createElement("button");
    const condition = document.createElement("span");
    const outcome = document.createElement("strong");
    button.type = "button";
    button.className = "comparison-option";
    button.setAttribute("aria-pressed", String(option.id === result.decision.clarification_answer));
    condition.textContent = option.label;
    outcome.textContent = routeLabels[option.route];
    button.append(condition, outcome);
    if (option.hazard_warning) {
      const warning = document.createElement("small");
      warning.className = "hazard-tag";
      warning.textContent = "Hazard warning";
      button.append(warning);
    }
    button.addEventListener("click", () => refine(option.id, button));
    return button;
  }));
}

async function refine(optionId, trigger) {
  if (busy) return;
  const result = currentResult;
  const isSample = result.mode === "demo";
  const area = isSample ? "compare" : "refine";
  const group = node(isSample ? "comparison-options" : "options");
  setBusy(true);
  group.setAttribute("aria-busy", "true");
  showText(`${area}-error`, "");
  loading(area, "Updating your recovery recommendation…");
  try {
    const body = isSample ? { option_id: optionId, case: result.sample_case } : { scan_id: result.scan_id, option_id: optionId };
    const updated = await api(isSample ? "/api/demo" : "/api/refine", jsonPost(body));
    const shownPhoto = node("result-image").getAttribute("src");
    renderResult(updated, shownPhoto, true);
  } catch (error) {
    showText(`${area}-error`, error.message);
  } finally {
    loading(area);
    group.removeAttribute("aria-busy");
    setBusy(false);
    if (!node(`${area}-error`).hidden) trigger.focus();
  }
}

function renderActionForm(result) {
  const allowed = result.mode === "live" && result.decision.can_complete;
  node("completion-panel").hidden = !allowed;
  if (!allowed) return;
  const routes = [result.decision.route, ...result.decision.alternatives];
  node("completed-route").replaceChildren(...routes.map((route) => new Option(routeLabels[route], route)));
  node("action-form").reset();
  node("action-form").hidden = Boolean(result.completed_route);
  node("impact-link").hidden = !result.completed_route;
  showText("action-error", "");
  showText("action-total", "");
  setText("action-status", result.completed_route ? `Recovery logged · ${routeLabels[result.completed_route]}` : "");
}

async function updateActionTotal(result) {
  try {
    const { metrics } = await api("/api/impact");
    if (currentResult !== result) return;
    const noun = metrics.completed === 1 ? "recovery" : "recoveries";
    showText("action-total", `${metrics.completed} completed ${noun} in My Impact.`);
  } catch {
    // The confirmation can still be shown if the follow-up read is unavailable.
  }
}

node("action-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const result = currentResult;
  if (busy || result?.mode !== "live" || !result.decision.can_complete || result.completed_route) return;
  setBusy(true);
  setText("action-status", "Saving your recovery…");
  showText("action-error", "");
  try {
    const saved = await api("/api/actions", jsonPost({
      scan_id: result.scan_id,
      route: node("completed-route").value,
      value_inr: node("value").value || null,
      weight_kg: node("weight").value || null,
    }));
    result.completed_route = saved.route;
    renderActionForm(result);
    node("impact-link").focus();
    updateActionTotal(result);
  } catch (error) {
    setText("action-status", "");
    showText("action-error", error.message);
  } finally {
    setBusy(false);
    if (!node("action-error").hidden) node("complete-action").focus();
  }
});

async function loadSample(caseName, trigger) {
  if (busy) return;
  setBusy(true);
  const switchCase = trigger !== node("offline-demo");
  const errorId = switchCase ? "sample-error" : "scan-error";
  showText(errorId, "");
  if (switchCase) setText("sample-status", "Loading sample…");
  else loading("scan", "Loading the sample analysis…");
  try {
    renderResult(await api(`/api/demo?case=${encodeURIComponent(caseName)}`), null);
  } catch (error) {
    showText(errorId, error.message);
  } finally {
    setText("sample-status", "");
    loading("scan");
    setBusy(false);
    if (!node(errorId).hidden) trigger.focus();
  }
}

node("offline-demo").addEventListener("click", (event) => loadSample("charger", event.currentTarget));
demoButtons.forEach((button) => button.addEventListener("click", () => loadSample(button.dataset.demoCase, button)));

async function openSavedScan(id) {
  setBusy(true);
  loading("scan", "Loading the saved scan…");
  try {
    renderResult(await api(`/api/scans/${id}`), null);
  } catch (error) {
    showText("scan-error", error.message);
  } finally {
    loading("scan");
    setBusy(false);
  }
}

const savedScan = new URLSearchParams(location.search).get("scan");
if (/^[0-9a-f]{32}$/.test(savedScan ?? "")) openSavedScan(savedScan);
