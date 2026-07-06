"use strict";

const FIELD_ORDER = ["phone", "address", "accepting_new_patients", "medicaid"];
const MILESTONE_TITLES = {
  1: "Complaint received", 2: "Evidence found", 3: "Confidence updated",
  4: "Provider page updated", 5: "Needs human review", 6: "Complete",
};
const M_ONELINER = {
  1: "The family's report kicks off a verification.",
  2: "The society checks trusted evidence sources.",
  3: "The trust score is recomputed from the evidence.",
  4: "Safe, corroborated fixes are published to OpenPanels.",
  5: "High-impact fields route to Escalation Room Live.",
  6: "The provider page is up to date.",
};
const SOURCE_LABEL = { "Profile Agent": "Psychology Today", "Directory Agent": "NPI Registry", "History Agent": "History", "Phone Verification Agent": "Direct phone verification" };
const SOURCE_VERB = { "Profile Agent": "verified", "Directory Agent": "verified", "History Agent": "previous verification found", "Phone Verification Agent": "office confirmed directly" };

const TRUST = {
  verified:    { dot: "tdot-green",  badge: "badge-green" },
  in_progress: { dot: "tdot-amber",  badge: "badge-amber",  label: "Verification in progress" },
  review:      { dot: "tdot-orange", badge: "badge-orange", label: "Human review" },
  unverified:  { dot: "tdot-grey",   badge: "badge-grey",   label: "Never verified" },
};

const FILTERS = [
  { key: "medicaid", label: "Medicaid", match: () => true },
  { key: "teens", label: "Teens", match: () => true },
  { key: "in-person", label: "In-person", match: (r) => r.modality === "in-person" || r.modality === "both" },
  { key: "online", label: "Online", match: (r) => r.modality === "online" || r.modality === "both" },
  { key: "verified", label: "Verified today", match: (r) => r.status === "verified" && r.verified_date === todayStr() },
  { key: "review", label: "Needs review", match: (r) => r.status === "in_progress" || r.status === "review" },
];

let ALL_ROWS = [];
let ACTIVE = new Set();
let CURRENT = null;
let evtSource = null;

const el = (id) => document.getElementById(id);
function todayStr() { return new Date().toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }); }

// ------------------------------------------------------------ init
async function init() {
  try {
    const mode = await (await fetch("/api/mode")).json();
    const badge = el("mode-badge");
    badge.textContent = (mode.mock ? "MOCK MODE · no credits" : "LIVE · Qwen on Alibaba Cloud")
      + (mode.twilio ? " · ☎ real call armed" : "");
    badge.title = mode.mode;
  } catch (e) { /* keep */ }

  el("brand").addEventListener("click", showDirectory);
  el("back-btn").addEventListener("click", showDirectory);
  el("start-btn").addEventListener("click", startInvestigation);
  el("reset-btn").addEventListener("click", () => startInvestigation());
  el("done-btn").addEventListener("click", showDirectory);
  el("issue-form").addEventListener("change", () => {
    const other = document.querySelector('input[name="issue"]:checked').value === "__other__";
    el("other-input").classList.toggle("hidden", !other);
    if (other) el("other-input").focus();
  });
  await showDirectory();
}

function selectedComplaint() {
  const v = document.querySelector('input[name="issue"]:checked').value;
  if (v === "__other__") return el("other-input").value.trim() || "The information on this page looks wrong.";
  return v;
}

// ------------------------------------------------------------ directory
async function showDirectory() {
  if (evtSource) { evtSource.close(); evtSource = null; }
  el("provider-view").classList.add("hidden");
  el("directory-view").classList.remove("hidden");
  const data = await (await fetch("/api/providers")).json();
  ALL_ROWS = data.providers;
  renderStats(data.stats);
  renderFilters();
  renderGrid();
}

function renderStats(s) {
  el("dir-stats").innerHTML =
    `<span><span class="live-dot"></span><strong>${s.total}</strong> providers</span>` +
    `<span class="sep">•</span><span><strong>${s.verified_today}</strong> verified today</span>` +
    `<span class="sep">•</span><span><strong>${s.under_review}</strong> under review</span>`;
}

function renderFilters() {
  const c = el("dir-filters");
  c.innerHTML = "";
  FILTERS.forEach((f) => {
    const b = document.createElement("button");
    b.className = "chip-filter" + (ACTIVE.has(f.key) ? " active" : "");
    b.textContent = f.label;
    b.addEventListener("click", () => {
      ACTIVE.has(f.key) ? ACTIVE.delete(f.key) : ACTIVE.add(f.key);
      renderFilters(); renderGrid();
    });
    c.appendChild(b);
  });
}

function renderGrid() {
  const grid = el("provider-grid");
  grid.innerHTML = "";
  const active = [...ACTIVE].map((k) => FILTERS.find((f) => f.key === k));
  ALL_ROWS.filter((r) => active.every((f) => f.match(r))).forEach((r) => grid.appendChild(renderCard(r)));
}

function trustLabel(r) {
  if (r.status === "verified") return r.verified_date === todayStr() ? "Verified today" : "Verified";
  return (TRUST[r.status] || TRUST.unverified).label;
}

function renderCard(r) {
  const t = TRUST[r.status] || TRUST.unverified;
  const touched = r.status !== "unverified";
  const conf = touched ? ` <span class="pcard-conf">• ${Math.round(r.confidence * 100)}%</span>` : "";
  const lastv = r.verified_date ? `Last verified ${r.verified_date}`
    : (r.status === "in_progress" ? "Being verified now" : r.status === "review" ? "Awaiting human review" : "Not yet verified");
  const card = document.createElement("div");
  card.className = "pcard";
  card.innerHTML = `
    <div class="pcard-name">${r.name}</div>
    <div class="pcard-badge ${t.badge}"><span class="tdot ${t.dot}"></span>${trustLabel(r)}${conf}</div>
    <div class="pcard-sub">${r.specialty} • ${r.area}</div>
    <div class="pcard-foot"><span class="pcard-lastv">${lastv}</span><span class="pcard-open">View →</span></div>`;
  card.addEventListener("click", () => openProvider(r.id));
  return card;
}

// ------------------------------------------------------------ provider view
async function openProvider(id) {
  CURRENT = id;
  if (evtSource) { evtSource.close(); evtSource = null; }
  const page = await (await fetch(`/api/provider/${id}`)).json();  // current (persisted or seed)
  renderPage(page);
  resetJourney();
  el("directory-view").classList.add("hidden");
  el("provider-view").classList.remove("hidden");
  window.scrollTo(0, 0);
  watchLiveDecision(id);
}

// While any field sits in "Human review · Live", poll the page so the human
// decision made in Escalation Room Live flips the row to Verified on screen —
// the Society → Live loop closing visibly, no refresh needed.
let liveWatch = null;
function watchLiveDecision(id) {
  if (liveWatch) { clearInterval(liveWatch); liveWatch = null; }
  liveWatch = setInterval(async () => {
    if (CURRENT !== id) { clearInterval(liveWatch); liveWatch = null; return; }
    let page;
    try { page = await (await fetch(`/api/provider/${id}`)).json(); } catch { return; }
    const fields = page.fields || {};
    const routed = Object.values(fields).filter((f) => f.status === "routed_to_live");
    const flipped = Object.values(fields).filter((f) => {
      const row = el(`field-${f.name}`);
      return f.status === "published" && row && row.classList.contains("routed");
    });
    flipped.forEach((f) => {
      paintFieldStatus(f.name, f.status, f.confidence);
      el(`val-${f.name}`).innerHTML = `<span class="new">${f.current_value ?? "—"}</span>`;
      flash(el(`field-${f.name}`));
    });
    if (flipped.length) {
      el("history").innerHTML = "";
      (page.history || []).forEach(addHistory);
      flash(el("history").lastElementChild);
    }
    if (!routed.length) { clearInterval(liveWatch); liveWatch = null; }
  }, 3000);
}

function renderPage(p) {
  el("p-name").textContent = p.name;
  el("p-cred").textContent = p.credentials || "";
  const npi = el("p-npi");
  if (p.npi) { npi.textContent = "NPI " + p.npi; npi.classList.remove("hidden"); }
  else npi.classList.add("hidden");
  el("p-location").textContent = p.location || "";
  setStatus(p.status, p.verified_date);
  setConfidence(p.overall_confidence, false);
  renderFields(p.fields);
  el("evidence").innerHTML = "";
  (p.evidence || []).forEach(addEvidence);
  el("history").innerHTML = "";
  (p.history || []).forEach(addHistory);
  const tasks = (p.tasks || []).filter((t) => t.routed_to);
  el("handoff-list").innerHTML = "";
  if (tasks.length) { el("handoff").classList.remove("hidden"); tasks.forEach(addHandoff); }
  else el("handoff").classList.add("hidden");
}

function renderFields(fields) {
  const c = el("fields");
  c.innerHTML = "";
  FIELD_ORDER.forEach((name) => {
    const f = fields[name];
    if (!f) return;
    const row = document.createElement("div");
    row.className = "field-row";
    row.id = `field-${name}`;
    row.innerHTML = `
      <div>
        <div class="field-label">${f.label}</div>
        <div class="field-value" id="val-${name}"><span class="new">${f.current_value ?? "—"}</span></div>
      </div>
      <span class="chip" id="chip-${name}"></span>`;
    c.appendChild(row);
    paintFieldStatus(name, f.status, f.confidence);
  });
}

function paintFieldStatus(name, status, conf) {
  const chip = el(`chip-${name}`), row = el(`field-${name}`);
  if (!chip) return;
  row.classList.remove("published", "routed");
  if (status === "published") {
    chip.className = "chip chip-published";
    chip.textContent = conf ? `Verified · ${conf.toFixed(2)}` : "Verified";
    row.classList.add("published");
  } else if (status === "routed_to_live") {
    chip.className = "chip chip-live"; chip.textContent = "Human review · Live"; row.classList.add("routed");
  } else if (status === "in_progress") {
    chip.className = "chip chip-checking"; chip.textContent = "Checking…";
  } else { chip.className = "chip"; chip.textContent = ""; }
}

function setStatus(status, date) {
  const pill = el("status-pill");
  pill.className = "pill";
  if (status === "in_progress") { pill.classList.add("pill-progress"); pill.textContent = "Verification in progress"; }
  else if (status === "verified") { pill.classList.add("pill-verified"); pill.textContent = "Verified today ✓"; }
  else { pill.classList.add("pill-neutral"); pill.textContent = "Not yet verified"; }
  el("verified-date").textContent = date ? `Last verified ${date}` : "";
}

function setConfidence(target, animate = true) {
  const num = el("conf-num"), fill = el("conf-fill");
  fill.style.width = (target * 100).toFixed(0) + "%";
  if (!animate) { num.textContent = target.toFixed(2); return; }
  const start = parseFloat(num.textContent) || 0.41, t0 = performance.now(), dur = 800;
  (function frame(t) {
    const k = Math.min(1, (t - t0) / dur);
    num.textContent = (start + (target - start) * k).toFixed(2);
    if (k < 1) requestAnimationFrame(frame); else num.textContent = target.toFixed(2);
  })(performance.now());
}

function addEvidence(ev) {
  const item = document.createElement("div");
  item.className = "ev-item";
  item.innerHTML = `
    <div class="ev-top">
      <span class="ev-source">${ev.source}</span>
      <span class="ev-summary">${ev.summary}</span>
      <button class="ev-why">Why do I trust this?</button>
    </div>
    <div class="ev-detail">Found by <span class="ev-agent">${ev.agent}</span>. ${ev.detail || ""}</div>`;
  const detail = item.querySelector(".ev-detail");
  item.querySelector(".ev-why").addEventListener("click", () => detail.classList.toggle("open"));
  el("evidence").appendChild(item);
}

function addHistory(h) {
  const li = document.createElement("li");
  if (h.source === "prior") li.className = "prior";
  li.innerHTML = `<div>${h.text}</div><div class="h-date">${h.date}</div>`;
  el("history").appendChild(li);
  return li;
}

function addHandoff(t) {
  el("handoff").classList.remove("hidden");
  const li = document.createElement("li");
  li.textContent = t.title;
  el("handoff-list").appendChild(li);
}

// ------------------------------------------------------------ change highlights
function flash(elem) { if (!elem) return; elem.classList.remove("flash"); void elem.offsetWidth; elem.classList.add("flash"); }
function pulseNum() { const n = el("conf-num"); n.classList.remove("num-pulse"); void n.offsetWidth; n.classList.add("num-pulse"); }
function popPill() { const p = el("status-pill"); p.classList.remove("pill-pop"); void p.offsetWidth; p.classList.add("pill-pop"); }

// ------------------------------------------------------------ guided journey
function railItem(m) { return document.querySelector(`.milestone[data-m="${m}"]`); }
function activateMilestone(m) {
  document.querySelectorAll(".milestone").forEach((li) => {
    const n = +li.dataset.m;
    li.classList.toggle("active", n === m);
    li.classList.toggle("done", n < m);
  });
  el("detail-head").innerHTML =
    `<div class="dh-title"><span class="dh-num">${m}</span>${MILESTONE_TITLES[m]}</div>` +
    `<div class="dh-sub">${M_ONELINER[m]}</div>`;
  el("detail-body").innerHTML = "";
}
function completeMilestone(m) { const li = railItem(m); li.classList.remove("active"); li.classList.add("done"); }
function detailLine(text, strong = false) {
  const body = el("detail-body");
  if (body.lastElementChild && body.lastElementChild.textContent === text) return; // no repeats
  const li = document.createElement("li");
  if (strong) li.className = "strong";
  li.innerHTML = `<span>${text}</span>`;
  body.appendChild(li);
}
function resetJourney() {
  document.querySelectorAll(".milestone").forEach((li) => li.classList.remove("active", "done"));
  el("detail-head").innerHTML =
    `<div class="dh-title">Ready to investigate</div>` +
    `<div class="dh-sub">Pick an issue and press “Report this problem”.</div>`;
  el("detail-body").innerHTML = "";
  el("start-btn").disabled = false;
  el("start-btn").textContent = "Report this problem ▶";
  el("reset-btn").classList.add("hidden");
  el("report-block").classList.remove("hidden");
  el("resolved-block").classList.add("hidden");
  el("done-btn").classList.add("hidden");
  el("back-btn").classList.remove("hidden");
}

// ------------------------------------------------------------ run
async function startInvestigation() {
  const complaint = selectedComplaint();
  await fetch(`/api/provider/${CURRENT}/reset`, { method: "POST" });
  renderPage(await (await fetch(`/api/provider/${CURRENT}`)).json());
  resetJourney();

  const btn = el("start-btn");
  btn.disabled = true; btn.textContent = "Investigating…";

  const url = `/api/provider/${CURRENT}/stream?complaint=${encodeURIComponent(complaint)}`;
  evtSource = new EventSource(url);
  const on = (type, fn) => evtSource.addEventListener(type, (e) => fn(JSON.parse(e.data)));

  on("milestone_started", (d) => activateMilestone(d.milestone));
  on("milestone_complete", (d) => completeMilestone(d.milestone));

  on("investigation_started", (d) => {
    detailLine(`Family reported: “${d.complaint}”`, true);
    detailLine(`Provider: ${d.provider_name}`);
  });

  on("status_changed", (d) => {
    setStatus(d.status, d.verified_date);
    if (d.status === "in_progress") {
      detailLine('Provider page → "Verification in progress"');
      FIELD_ORDER.forEach((n) => paintFieldStatus(n, "in_progress"));
    } else if (d.status === "verified") {
      popPill(); flash(el("status-pill"));
      detailLine(`Status → "Verified today"`, true);
    }
  });

  // In M2 evidence cards land on the page; the panel narrates one source at a time.
  on("evidence_added", (d) => addEvidence(d.evidence));

  // The verification call is a decisive evidence step: dialing → connected →
  // verification complete, narrated as short lines in the shared panel.
  on("call_state_changed", (d) => detailLine(d.label, d.state === "dialing" || d.state === "complete"));

  on("agent_started", (d) => { if (d.milestone === 3) detailLine("Reconciling all evidence…"); });

  on("confidence_changed", (d) => {
    setConfidence(d.confidence); pulseNum();
    if (d.milestone === 2) {
      detailLine(`${SOURCE_LABEL[d.from_source] || d.from_source} → ${SOURCE_VERB[d.from_source] || "checked"}`, true);
      detailLine(`Confidence ↑ ${d.confidence.toFixed(2)}`);
    } else {
      const perField = d.fields ? Object.entries(d.fields).filter(([, c]) => c > 0)
        .map(([n, c]) => `${n.replace(/_/g, " ")} ${c.toFixed(2)}`).join(" · ") : "";
      detailLine(`Trust score confirmed at ${d.confidence.toFixed(2)}`, true);
      if (perField) detailLine(perField);
    }
  });

  on("field_proposed", (d) => {
    const val = el(`val-${d.field}`);
    if (val) val.innerHTML = `<span class="old">${d.old}</span><span class="new">${d.new}</span>`;
    flash(el(`field-${d.field}`));
    detailLine(`${d.label}: ${d.old} → ${d.new}`, true);
  });

  on("field_published", (d) => {
    paintFieldStatus(d.field, "published", d.confidence);
    if (!d.corrected) {
      const val = el(`val-${d.field}`);
      if (val) val.innerHTML = `<span class="new">${d.value}</span>`;
    }
    flash(el(`field-${d.field}`));
    detailLine(`${d.label} published to OpenPanels`);
  });

  on("history_added", (d) => { flash(addHistory(d.entry)); detailLine("Verification history written"); });

  on("task_created", (d) => detailLine(`Task → ${d.task.routed_to}`));

  on("field_routed_to_live", (d) => {
    paintFieldStatus(d.field, "routed_to_live");
    flash(el(`field-${d.field}`));
    detailLine(`${d.label} (risk: ${d.risk}) → Escalation Room Live`, true);
  });

  on("investigation_complete", (d) => {
    completeMilestone(d.milestone);
    detailLine("Verified today ✓", true);
    if (evtSource) { evtSource.close(); evtSource = null; }
    watchLiveDecision(CURRENT);  // catch the human decision arriving from Live
    // Stay on the completed provider page — the hero artifact. Swap the escalation
    // form for a clean "resolved" summary and a single, clear way back to the
    // directory. The page persists so the user (or demo audience) can inspect the
    // updated fields, evidence, confidence, and history before leaving.
    detailLine("Investigation complete — review the updated page, then return when ready.");
    el("report-block").classList.add("hidden");
    el("resolved-block").classList.remove("hidden");
    el("done-btn").classList.remove("hidden");
    // One back control per state: the completed page uses the prominent, sticky
    // button below, so retire the duplicate top-left link until we reset.
    el("back-btn").classList.add("hidden");
  });

  evtSource.onerror = () => {
    if (evtSource) { evtSource.close(); evtSource = null; }
    if (btn.textContent === "Investigating…") { btn.disabled = false; btn.textContent = "Report this problem ▶"; }
  };
}

init();
