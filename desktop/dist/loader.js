/* The bundled setup page talks only to the narrowly scoped Rust IPC commands. */
(function () {
  "use strict";
  function gb(bytes) { return typeof bytes === "number" && Number.isFinite(bytes) ? (bytes / 1e9).toFixed(1) + " GB" : "Unknown"; }
  function candidates(models) { return (Array.isArray(models) ? models : []).filter(m => m && m.fits === true && m.kind === "text"); }
  function defaultModel(models, preferred) { const fit = candidates(models); return fit.find(m => m.id === preferred) || fit.find(m => m.recommended) || fit[0] || null; }
  function progress(p) {
    if (!p) return { phase: "Preparing engine…", percent: null, detail: "Checking local files and the available runtime." };
    if (p.phase === "download" && Number.isFinite(p.total) && p.total > 0) {
      const done = Number.isFinite(p.done) ? Math.max(0, p.done) : 0;
      return { phase: "Downloading model", percent: Math.min(100, Math.max(0, done / p.total * 100)), detail: gb(done) + " / " + gb(p.total) + (p.rate > 0 ? " · " + (p.rate / 1e6).toFixed(1) + " MB/s" : "") };
    }
    return { phase: ({build:"Preparing inference engine",starting:"Checking requirements",ready:"Configuration saved",error:"Setup error",interrupted:"Setup paused"})[p.phase] || "Preparing model…", percent: null, detail: [p.backend, p.engine, p.message].filter(Boolean).join(" · ") };
  }
  if (typeof module !== "undefined" && module.exports) { module.exports = {gb, candidates, defaultModel, progress}; return; }
  const $ = id => document.getElementById(id);
  const text = (id, value) => { $(id).textContent = value == null ? "—" : String(value); };
  const show = (id, visible) => { $(id).hidden = !visible; };
  const invoke = (cmd, args) => window.__TAURI_INTERNALS__ ? window.__TAURI_INTERNALS__.invoke(cmd, args) : Promise.reject(new Error("Colibri desktop runtime is unavailable"));
  let preview = null, statusKey = "", initialScan = false, dirty = false, wizardSeen = false, selectedId = "";
  function report(error) { text("action-error", String(error)); show("action-error", true); }
  function clearError() { show("action-error", false); }
  function selected() { return candidates(preview && preview.models).find(m => m.id === $("model").value); }
  function syncControls() {
    const ready = ["setup_ready", "setup_failed", "setup_cancelled"].includes(statusKey);
    const busy = ["setup_scanning", "setup_installing", "setup_cancelling"].includes(statusKey);
    ["storage","backend","ctx"].forEach(id => { $(id).disabled = busy; });
    $("scan").disabled = busy;
    $("model").disabled = !ready || dirty || !selected();
    $("agree").disabled = !ready || dirty || !selected();
    $("install").disabled = !ready || dirty || !selected() || !$("agree").checked;
    show("cancel", statusKey === "setup_installing" || statusKey === "setup_cancelling");
    $("cancel").disabled = statusKey === "setup_cancelling";
    show("connect", ["setup_scan_failed", "setup_failed", "setup_cancelled"].includes(statusKey));
    text("scan-hint", dirty ? "Detect again to validate changed settings." : "");
  }
  function showModel() {
    const m = selected(); show("model-info", !!m); $("agree").checked = false;
    if (m) {
      selectedId = m.id;
      text("model-name", m.name + (m.recommended ? " · Recommended" : "")); text("model-summary", m.summary || "");
      text("size", Number.isFinite(m.download_gb) ? m.download_gb + " GB" : "Unknown");
      text("speed", Number.isFinite(m.estimate?.tok_s) ? "~" + m.estimate.tok_s + " t/s" : "Not measured");
      text("estimate", m.estimate?.backend ? m.estimate.backend.toUpperCase() : "Automatic");
      text("placement", m.estimate?.where || m.runs || "");
      text("source", m.repo ? "Source: huggingface.co/" + m.repo + (m.revision ? " @ " + m.revision : "") : "");
      text("license", m.license_note || "Check the model repository for its license and use restrictions.");
      const warning = [m.status === "tight" ? m.reason || "Limited memory: performance may be reduced." : "", m.runs?.includes("streams") ? "This model streams from disk and may be slow." : ""].filter(Boolean).join(" ");
      text("model-warning", warning); show("model-warning", !!warning);
      text("consent-text", "I approve installing " + m.name + " (up to " + m.download_gb + " GB) in " + preview.storage + ". I will comply with the model's license.");
    } else { text("consent-text", "Select a compatible model before approving a download."); }
    syncControls();
  }
  function renderPreview(p) {
    preview = p; dirty = false; $("storage").value = p.storage; $("backend").value = p.backend;
    const hw = p.hardware || {}, os = hw.os || {}, cpu = hw.cpu || {}, mem = hw.memory || {}, gpu = hw.gpu || {}, disk = hw.disk || {};
    text("system", [os.pretty_name || os.platform, os.machine].filter(Boolean).join(" · ") || "Unknown");
    text("cpu", [cpu.name || cpu.arch, cpu.logical_cores ? cpu.logical_cores + " threads" : ""].filter(Boolean).join(" · ") || "Unknown");
    text("ram", gb(mem.total) + " total · " + gb(mem.available) + " available");
    const nvidia = (gpu.nvidia || []).map(card => card.name + (card.total_bytes ? " · " + gb(card.total_bytes) : ""));
    const isMac = (os.platform || "").toLowerCase().includes("darwin") || (os.pretty_name || "").toLowerCase().includes("macos");
    const metal = isMac ? "Apple graphics — Metal not probed by setup" : "";
    const vulkan = gpu.vulkan?.name ? gpu.vulkan.name + " · " + gb(gpu.vulkan.budget_bytes || gpu.vulkan.device_local_bytes) : "";
    text("gpu", nvidia.join("; ") || vulkan || (hw.windows_video || []).map(v=>v.name).join("; ") || metal || "No CUDA/Vulkan device detected");
    text("free", gb(disk.free_bytes)); show("metal-note", isMac);
    const warnings = (disk.warnings || []).slice();
    if (mem.total && mem.available < mem.total * .6) warnings.push("Less than 60% of system memory is available. Close other applications before loading a model.");
    text("warnings", warnings.join("\n")); show("warnings", warnings.length > 0);
    const models = candidates(p.models); text("fit-count", models.length + " compatible"); $("model").replaceChildren();
    for (const m of models) { const opt = document.createElement("option"); opt.value = m.id; opt.textContent = m.name + " · " + m.download_gb + " GB" + (m.recommended ? " · Recommended" : ""); $("model").appendChild(opt); }
    const pick = defaultModel(p.models, selectedId || p.preferred);
    if (pick) $("model").value = pick.id; else { const opt = document.createElement("option"); opt.textContent = "No compatible text model"; opt.value = ""; $("model").appendChild(opt); }
    showModel(); if (!models.length) report("No text model fits the reported memory and disk capacity. Try another storage folder or use a machine with more memory.");
  }
  async function scan(storage = $("storage").value, backend = $("backend").value) {
    clearError(); $("agree").checked = false; statusKey = "setup_scanning"; syncControls();
    try { await invoke("setup_scan", {storage: storage.trim(), backend}); } catch (e) { statusKey = "setup_scan_failed"; report(e); syncControls(); }
  }
  const labels = {python:"Looking for Python…",checking:"Checking Colibri…",starting:"Starting the inference server…",loading:"Loading model…",waiting:"Waiting for configured server…",page:"Opening chat…",no_python:"Python 3.10 or newer is required",no_coli:"Colibri runtime not found",no_ui:"Chat interface not found",no_port:"No free local UI port",start_failed:"The server did not start",ui_failed:"The chat page did not start"};
  const hints = {no_python:"Install Python 3.10+ from python.org or your distribution's package manager, then Retry.",no_coli:"Open the desktop executable from the Colibri release folder, with the coli launcher beside it.",no_ui:"Reinstall the release with its ui folder.",start_failed:"Review the log below and retry. Your model files are retained."};
  async function render(st) {
    const key = st.key || "python", previous = statusKey;
    const wizard = key === "not_set_up" || key.startsWith("setup_");
    statusKey = key;
    show("wizard", wizard); show("startup", !wizard);
    if (!wizard) {
      text("status", (labels[key] || key) + (key === "loading" && st.detail ? " " + st.detail + " s" : ""));
      text("hint", hints[key] || (key === "waiting" ? st.detail : "")); show("hint", !!hints[key] || key === "waiting");
      text("startup-detail", st.detail); show("startup-detail", !!st.bad && !!st.detail && key !== "waiting"); show("retry", !!st.bad && key !== "waiting"); show("startup-bar", !st.bad);
      return;
    }
    wizardSeen = true;
    if (key === "not_set_up" && !initialScan) { initialScan = true; await scan("", "auto"); return; }
    if (["setup_ready","setup_failed","setup_cancelled"].includes(key) && (previous !== key || !preview)) {
      const snap = await invoke("setup_snapshot"); if (snap.preview && (!preview || key === "setup_ready")) renderPreview(snap.preview);
    }
    const messages = {not_set_up:"No configured model. Detect your machine to begin.",setup_scanning:"Detecting hardware and estimating compatible models…",setup_ready:"Review the model and download size, then approve installation.",setup_installing:"Installing with automatic resource planning. This can take a while.",setup_cancelling:"Pausing setup and preserving downloaded files…",setup_failed:"Setup stopped. Review the details and retry to resume.",setup_scan_failed:"Detection could not complete. Check the details or retry.",setup_cancelled:"Setup paused. Reinstall the same model to resume."};
    text("message", messages[key] || ""); $("message").classList.toggle("bad", !!st.bad); text("detail", st.detail || ""); show("detail", !!st.bad && !!st.detail);
    const running = ["setup_installing", "setup_cancelling"].includes(key); show("setup-progress", running);
    if (running) {
      const snap = await invoke("setup_snapshot"); const p = progress(snap.progress);
      text("phase", p.phase); text("percent", p.percent == null ? "" : p.percent.toFixed(1) + "%"); text("progress-detail", p.detail);
      $("progress-track").classList.toggle("indeterminate", p.percent == null);
      $("progress-fill").style.width = p.percent == null ? "" : p.percent + "%";
      if (p.percent == null) $("progress-track").removeAttribute("aria-valuenow"); else $("progress-track").setAttribute("aria-valuenow", p.percent.toFixed(1));
    }
    syncControls();
  }
  $("scan").onclick = () => scan();
  ["storage","backend"].forEach(id => { $(id).oninput = () => { dirty = true; $("agree").checked = false; syncControls(); }; });
  $("ctx").onchange = () => { $("agree").checked = false; syncControls(); };
  $("model").onchange = showModel; $("agree").onchange = syncControls;
  $("install").onclick = async () => {
    clearError(); const m = selected(); if (!m || !$("agree").checked || dirty) return;
    statusKey = "setup_installing"; syncControls();
    try { await invoke("setup_install", {model: m.id, ctx: Number($("ctx").value), consent: true}); } catch(e) { statusKey = "setup_ready"; report(e); syncControls(); }
  };
  $("cancel").onclick = async () => { try { await invoke("setup_cancel"); $("cancel").disabled = true; } catch(e) { report(e); }};
  $("connect").onclick = $("retry").onclick = async () => { try { await invoke("retry"); } catch(e) { if (wizardSeen) report(e); }};
  async function poll() { try { await render(await invoke("status")); } catch (e) { if (wizardSeen) report(e); else text("status", String(e)); } finally { setTimeout(poll, 600); } }
  poll();
})();
