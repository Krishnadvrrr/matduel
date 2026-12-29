/* MatDuel Stitch Frontend Controller
   Talks directly to FastAPI backend (server.py -> core/*.py) */

const state = {
  init: null,
  materials: [],
  customMaterials: [],
  selectedNames: new Set(),
  rules: [],
  presets: {},
  activeView: "material-selection",
  cadView: "isometric",
  cadMode: "geometry",
  cadZoom: 1,
  cadRotate: 0,
  seed: 42,
  survivalThreshold: 0.80,
  useLlm: false,
  gemini: null,
  lastResult: null,
  lastBenchmark: null,
  history: [],
};

const VIEW_META = {
  "material-selection": { section: "Engineering", title: "Material selection", id: "MAT-0241" },
  "agent-debate": { section: "Engineering", title: "Agent debate", id: "SIM-LIVE" },
  "charts": { section: "Engineering", title: "Trade-off charts", id: "ANL-01" },
  "overview": { section: "Workspace", title: "Overview", id: "HOME" },
  "projects": { section: "Workspace", title: "Projects", id: "PRJ-03" },
  "history": { section: "Workspace", title: "Analysis history", id: "LOG" },
  "verification": { section: "Governance", title: "Human verification", id: "QA" },
  "reports": { section: "Governance", title: "Reports", id: "RPT" },
  "database": { section: "Governance", title: "Material database", id: "DB" },
  "ai-usage": { section: "System", title: "AI usage", id: "SYS" },
  "settings": { section: "System", title: "Settings", id: "CFG" },
};

const $ = (id) => document.getElementById(id);

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 2600);
}

function formatINR(n) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return "—";
  return "₹" + Math.round(Number(n)).toLocaleString("en-IN");
}

function formatBeta(beta) {
  if (beta === "inf") return "∞";
  if (beta === "-inf") return "-∞";
  if (typeof beta === "number") return beta.toFixed(2);
  return String(beta ?? "—");
}

function getAllMaterials() {
  return [...state.materials, ...state.customMaterials];
}

function getNormalizedWeights() {
  const w = Number($("slider-w-weight").value) || 0;
  const c = Number($("slider-w-cost").value) || 0;
  const j = Number($("slider-w-jr").value) || 0;
  const sum = w + c + j;
  if (sum <= 1e-9) return { weight: 1 / 3, cost: 1 / 3, joining_repair: 1 / 3 };
  return { weight: w / sum, cost: c / sum, joining_repair: j / sum };
}

function updateWeightLabels() {
  const wn = getNormalizedWeights();
  $("lbl-w-weight").textContent = `${Math.round(wn.weight * 100)}%`;
  $("lbl-w-cost").textContent = `${Math.round(wn.cost * 100)}%`;
  $("lbl-w-jr").textContent = `${Math.round(wn.joining_repair * 100)}%`;
}

function updateDerivedPreviews() {
  const lengthM = (Number($("inp-length-mm").value) || 1600) / 1000;
  const widthM = (Number($("inp-width-mm").value) || 1200) / 1000;
  const S = Math.max(Number($("inp-stiffness").value) || 20000, 1);
  const F = Math.max(Number($("inp-load-n").value) || 0, 0);
  const al = getAllMaterials().find((m) => m.name.includes("6061")) || getAllMaterials()[0];
  if (al) {
    const tM = Math.pow((S * Math.pow(lengthM, 3)) / (4 * (al.E_GPa * 1e9) * widthM), 1 / 3);
    const tMm = (tM * 1000).toFixed(2);
    $("inp-thickness-preview").value = `t ${tMm}`;
    if ($("preview-badge")) $("preview-badge").textContent = `t ≈ ${tMm} mm`;
  }
  $("inp-deflection-preview").value = `δ ${((F / S) * 1000).toFixed(1)}`;

  const galA = Number($("inp-gal-a").value) || 10;
  const galD = Number($("inp-gal-de0").value) || 0.5;
  $("summary-galvanic").textContent = `a=${galA} · dE₀=${galD.toFixed(2)}V`;
  updateToolbarInfo();
  renderCAD();
}

function updateToolbarInfo() {
  let mode = "Offline rule-based";
  if (state.useLlm && state.gemini?.configured) {
    mode = `Gemini RR (${state.gemini.active_keys}/${state.gemini.total_keys} active)`;
  } else if (state.useLlm) {
    mode = "LLM mode (no keys)";
  }
  $("toolbar-mode-info").textContent = `${mode} · Seed ${state.seed}`;
  $("footer-selected-count").textContent = `${state.selectedNames.size} candidate${state.selectedNames.size === 1 ? "" : "s"} selected`;
}

// --------------------------------------------------------------------------
// Navigation
// --------------------------------------------------------------------------
function navigate(viewId) {
  if (!VIEW_META[viewId]) return;
  state.activeView = viewId;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  $(`view-${viewId}`).classList.add("active");

  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.nav === viewId);
  });

  const meta = VIEW_META[viewId];
  $("breadcrumb").innerHTML = `<span>${esc(meta.section)}</span><span>›</span><span class="current">${esc(meta.title)}</span><span>›</span><span class="mono">${esc(meta.id)}</span>`;
  $("header-title").textContent = meta.title;

  if (viewId === "overview") renderOverview();
  if (viewId === "projects") renderProjects();
  if (viewId === "history") renderHistory();
  if (viewId === "verification") renderVerification();
  if (viewId === "reports") renderReports();
  if (viewId === "database") renderDatabase();
  if (viewId === "ai-usage") renderAiUsage();
  if (viewId === "settings") renderSettings();
  if (viewId === "charts" && state.lastResult) renderCharts(state.lastResult);
  if (viewId === "agent-debate" && state.lastResult) renderDebate(state.lastResult);
}

// --------------------------------------------------------------------------
// Presets & Candidates
// --------------------------------------------------------------------------
function applyPreset(presetName) {
  const p = state.presets[presetName];
  if (!p) return;
  $("inp-part-type").value = presetName;
  $("inp-component-name").value = p.name;
  $("inp-length-mm").value = Math.round(p.length_m * 1000);
  $("inp-width-mm").value = Math.round(p.width_m * 1000);
  $("inp-stiffness").value = p.stiffness_n_per_m;
  $("inp-load-n").value = p.load_n;
  $("inp-max-mass").value = p.max_mass_kg;
  $("inp-max-cost").value = p.max_cost_inr;
  $("inp-volume").value = p.annual_volume;
  $("inp-joined-to").value = p.joined_to;
  $("header-project").textContent = `Project: EV-2026 · ${p.name}`;
  updateDerivedPreviews();
}

function renderCandidates() {
  const q = ($("cand-filter").value || "").trim().toLowerCase();
  const list = $("cand-list");
  const all = getAllMaterials().filter((m) => !q || m.name.toLowerCase().includes(q));
  if (!all.length) {
    list.innerHTML = `<div class="cad-status-note" style="padding:8px">No materials match "${esc(q)}".</div>`;
    return;
  }

  list.innerHTML = all
    .map((m) => {
      const checked = state.selectedNames.has(m.name);
      const chipCls = m.is_anisotropic
        ? "chip-warning"
        : m.is_placeholder
          ? "chip-warning"
          : "chip-success";
      const badgeText = m.is_anisotropic
        ? "Aniso"
        : m.is_placeholder
          ? "Est."
          : "Custom";
      const density = (m.density_kg_m3 / 1000).toFixed(2);
      return `
        <label class="cand-card ${checked ? "selected" : ""}">
          <input type="checkbox" data-mat="${esc(m.name)}" ${checked ? "checked" : ""} />
          <div class="cand-info">
            <div class="cand-top">
              <span class="cand-name">${esc(m.name)}</span>
              <span class="chip ${chipCls}" title="${esc(m.source_note)}">${badgeText}</span>
            </div>
            <div class="cand-specs">${density}&nbsp;g/cm³ · ${m.yield_MPa}&nbsp;MPa<br>${m.E_GPa}&nbsp;GPa · ${formatINR(m.price_inr_per_kg)}/kg</div>
          </div>
        </label>
      `;
    })
    .join("");

  list.querySelectorAll('input[type="checkbox"]').forEach((chk) => {
    chk.addEventListener("change", (e) => {
      const name = e.target.dataset.mat;
      if (e.target.checked) state.selectedNames.add(name);
      else state.selectedNames.delete(name);
      e.target.closest(".cand-card").classList.toggle("selected", e.target.checked);
      updateToolbarInfo();
    });
  });

  $("badge-verify-count").textContent = String(
    getAllMaterials().filter((m) => m.is_placeholder).length
  );
  updateToolbarInfo();
}

// --------------------------------------------------------------------------
// Interactive CAD SVG Viewport
// --------------------------------------------------------------------------
function renderCAD() {
  const L = Math.round(Number($("inp-length-mm").value) || 1600);
  const W = Math.round(Number($("inp-width-mm").value) || 1200);
  const tRaw = ($("inp-thickness-preview").value || "—").replace(/^t\s*/, "");
  const tStr = tRaw;
  const part = $("inp-part-type").value || "Battery Tray";
  const mode = state.cadMode;
  const view = state.cadView;
  const winner = state.lastResult?.winner || null;

  const fileSlug = part.toUpperCase().replace(/\s+/g, "_");
  const modeLabel = mode.charAt(0).toUpperCase() + mode.slice(1);
  $("cad-file-label").textContent = `${fileSlug}_REV4.STEP · ${modeLabel} Mode`;
  $("cad-scale-label").textContent = `Scale ${part === "Bracket" ? "1:3" : "1:12"} · mm`;

  // Fill color based on selected overlay mode
  let topFill = "var(--cad-top)";
  let accentStroke = "var(--primary)";
  let statusText = "Run simulation to populate stress & risk fields";
  let extraDef = "";
  let bannerHtml = "";

  if (mode === "material") {
    topFill = winner ? "#DCE7FA" : "var(--cad-top)";
    statusText = winner
      ? `Winner material: ${winner.name} (${winner.join_method})`
      : "Run simulation to assign winning material";
  } else if (mode === "stress") {
    if (winner) {
      extraDef = `<linearGradient id="stressGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#18794E" stop-opacity="0.30"/>
        <stop offset="50%" stop-color="#D97706" stop-opacity="0.58"/>
        <stop offset="100%" stop-color="#18794E" stop-opacity="0.30"/>
      </linearGradient>`;
      topFill = "url(#stressGrad)";
      accentStroke = "#C03434";
      statusText = `Peak central bending stress σ = ${winner.sigma_applied_MPa} MPa · β = ${formatBeta(winner.reliability.beta)}`;
    }
  } else if (mode === "deformation") {
    if (winner) {
      extraDef = `<linearGradient id="defGrad" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#2357D9" stop-opacity="0.18"/>
        <stop offset="100%" stop-color="#2357D9" stop-opacity="0.55"/>
      </linearGradient>`;
      topFill = "url(#defGrad)";
      statusText = `Mid-span deflection δ = ${state.lastResult.spec.est_deflection_mm} mm (simplified beam)`;
    }
  } else if (mode === "risk") {
    if (winner) {
      const surv = winner.critic.survival;
      topFill = surv >= 0.8 ? "rgba(24,121,78,0.18)" : "rgba(192,52,52,0.22)";
      accentStroke = surv >= 0.8 ? "#18794E" : "#C03434";
      statusText = `Critic survival Surv = ${surv.toFixed(3)} · |ΔE| = ${winner.critic.galvanic_diff_V} V`;
    }
  }

  $("cad-status-note").textContent = statusText;

  if (winner && mode !== "geometry") {
    $("cad-field-metrics").style.display = "flex";
    $("cad-field-metrics").innerHTML = `
      <span><b>Winner:</b> ${esc(winner.name)}</span>
      <span><b>t:</b> ${winner.thickness_mm} mm</span>
      <span><b>Mass:</b> ${winner.mass_kg} kg</span>
      <span><b>σ:</b> ${winner.sigma_applied_MPa} MPa</span>
      <span><b>β:</b> ${formatBeta(winner.reliability.beta)}</span>
      <span><b>Surv:</b> ${winner.critic.survival.toFixed(3)}</span>
    `;
  } else {
    $("cad-field-metrics").style.display = "none";
  }

  const hVal = part === "Battery Tray" ? 142 : part === "Door Beam" ? 45 : 62;
  let geometrySvg = "";

  if (view === "isometric") {
    const bayLines =
      part === "Door Beam"
        ? `<line x1="170" y1="120" x2="450" y2="120" stroke="${accentStroke}" stroke-width="1.4" />
           <line x1="170" y1="145" x2="450" y2="145" stroke="var(--on-surface-2)" stroke-width="1.1" stroke-dasharray="4 3" />`
        : `<line x1="213" y1="107" x2="353" y2="187" stroke="${accentStroke}" stroke-width="1.4"/>
           <line x1="306" y1="83" x2="446" y2="163" stroke="${accentStroke}" stroke-width="1.4"/>
           <line x1="190" y1="170" x2="470" y2="100" stroke="var(--on-surface-2)" stroke-width="1.2" stroke-dasharray="4 3"/>`;

    geometrySvg = `
      <polygon points="120,130 400,60 540,140 260,210" fill="${topFill}" stroke="var(--cad-stroke)" stroke-width="1.5"/>
      <polygon points="120,130 260,210 260,248 120,168" fill="var(--cad-left)" stroke="var(--cad-stroke)" stroke-width="1.5"/>
      <polygon points="260,210 540,140 540,178 260,248" fill="var(--cad-right)" stroke="var(--cad-stroke)" stroke-width="1.5"/>
      ${bayLines}
      <circle cx="145" cy="144" r="3.5" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="245" cy="201" r="3.5" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="405" cy="72" r="3.5" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="515" cy="135" r="3.5" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <line x1="260" y1="268" x2="540" y2="198" stroke="var(--primary)" stroke-width="1"/>
      <text x="405" y="253" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">L = ${L} mm</text>
      <line x1="102" y1="178" x2="242" y2="258" stroke="var(--primary)" stroke-width="1"/>
      <text x="150" y="238" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">W = ${W} mm</text>
      <line x1="556" y1="140" x2="556" y2="178" stroke="var(--cad-stroke)" stroke-width="1"/>
      <text x="588" y="163" fill="var(--on-surface)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">H = ${hVal}</text>
      ${mode === "deformation" && winner ? `<path d="M 210 152 Q 330 176 450 118" fill="none" stroke="#C03434" stroke-width="1.8" stroke-dasharray="5 3"/>` : ""}
    `;
  } else if (view === "top") {
    geometrySvg = `
      <rect x="130" y="65" width="380" height="200" rx="3" fill="${topFill}" stroke="var(--cad-stroke)" stroke-width="1.6"/>
      <line x1="256" y1="65" x2="256" y2="265" stroke="${accentStroke}" stroke-width="1.4"/>
      <line x1="383" y1="65" x2="383" y2="265" stroke="${accentStroke}" stroke-width="1.4"/>
      <line x1="130" y1="165" x2="510" y2="165" stroke="var(--on-surface-2)" stroke-width="1.1" stroke-dasharray="4 3"/>
      <circle cx="148" cy="83" r="4" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="492" cy="83" r="4" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="148" cy="247" r="4" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <circle cx="492" cy="247" r="4" fill="var(--surface)" stroke="${accentStroke}" stroke-width="1.5"/>
      <line x1="130" y1="286" x2="510" y2="286" stroke="var(--primary)" stroke-width="1"/>
      <text x="320" y="304" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">L = ${L} mm (Plan View)</text>
      <line x1="108" y1="65" x2="108" y2="265" stroke="var(--primary)" stroke-width="1"/>
      <text x="72" y="168" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">W = ${W}</text>
    `;
  } else if (view === "front") {
    geometrySvg = `
      <rect x="120" y="155" width="400" height="32" fill="${topFill}" stroke="var(--cad-stroke)" stroke-width="1.6"/>
      <polygon points="105,187 135,187 120,214" fill="none" stroke="var(--primary)" stroke-width="1.5"/>
      <polygon points="505,187 535,187 520,214" fill="none" stroke="var(--primary)" stroke-width="1.5"/>
      <line x1="320" y1="78" x2="320" y2="148" stroke="#C03434" stroke-width="2.2"/>
      <polygon points="320,154 314,142 326,142" fill="#C03434"/>
      <text x="320" y="68" fill="#C03434" font-family="IBM Plex Mono, monospace" font-size="11.5" text-anchor="middle">Central Load F = ${Number($("inp-load-n").value || 0).toLocaleString()} N</text>
      ${mode === "deformation" ? `<path d="M 120 171 Q 320 218 520 171" fill="none" stroke="var(--primary)" stroke-width="1.6" stroke-dasharray="5 3"/>` : ""}
      <text x="320" y="248" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">Simply Supported Beam · Span L = ${L} mm · t ≈ ${tStr} mm</text>
    `;
  } else {
    geometrySvg = `
      <rect x="140" y="120" width="360" height="90" fill="none" stroke="var(--cad-stroke)" stroke-width="1.4" stroke-dasharray="5 4"/>
      <rect x="140" y="182" width="360" height="28" fill="${topFill}" stroke="var(--cad-stroke)" stroke-width="1.7"/>
      <rect x="140" y="120" width="22" height="90" fill="var(--cad-left)" stroke="var(--cad-stroke)" stroke-width="1.5"/>
      <rect x="478" y="120" width="22" height="90" fill="var(--cad-left)" stroke="var(--cad-stroke)" stroke-width="1.5"/>
      <line x1="260" y1="182" x2="260" y2="210" stroke="${accentStroke}" stroke-width="2"/>
      <line x1="380" y1="182" x2="380" y2="210" stroke="${accentStroke}" stroke-width="2"/>
      <text x="320" y="96" fill="var(--on-surface)" font-family="IBM Plex Mono, monospace" font-size="11.5" text-anchor="middle">Section A–A · Wall Thickness t ≈ ${tStr} mm</text>
      <text x="320" y="246" fill="var(--on-primary-tint)" font-family="IBM Plex Mono, monospace" font-size="11" text-anchor="middle">Joined-to: ${esc($("inp-joined-to").value || "Mild Steel")}</text>
    `;
  }

  $("cad-svg-wrap").style.transform = `scale(${state.cadZoom}) rotate(${state.cadRotate}deg)`;
  $("cad-svg-wrap").innerHTML = `
    <svg viewBox="0 0 640 340" style="width:100%;height:auto;display:block" role="img" aria-label="Technical CAD preview">
      <defs>
        <pattern id="cad-grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M 24 0 L 0 0 0 24" fill="none" stroke="var(--cad-grid)" stroke-width="0.7"></path>
        </pattern>
        ${extraDef}
      </defs>
      <rect x="10" y="10" width="620" height="320" fill="url(#cad-grid)" rx="4"></rect>
      ${geometrySvg}
    </svg>
  `;
}

// --------------------------------------------------------------------------
// Simulation Run
// --------------------------------------------------------------------------
function buildRunPayload() {
  const weights = getNormalizedWeights();
  const useCritic =
    $("inp-sim-mode").value !== "baseline" && $("chk-use-critic").checked;
  return {
    part_type: $("inp-part-type").value,
    component_name: $("inp-component-name").value || $("inp-part-type").value,
    width_m: Number($("inp-width-mm").value) / 1000,
    length_m: Number($("inp-length-mm").value) / 1000,
    stiffness_n_per_m: Number($("inp-stiffness").value),
    load_n: Number($("inp-load-n").value),
    max_mass_kg: Number($("inp-max-mass").value),
    max_cost_inr: Number($("inp-max-cost").value),
    annual_volume: Math.max(1, Math.round(Number($("inp-volume").value) || 100000)),
    joined_to: $("inp-joined-to").value,
    weights,
    selected_materials: Array.from(state.selectedNames),
    custom_materials: state.customMaterials.map((m) => ({
      name: m.name,
      density_kg_m3: m.density_kg_m3,
      E_GPa: m.E_GPa,
      yield_MPa: m.yield_MPa,
      yield_cov: m.yield_cov,
      price_inr_per_kg: m.price_inr_per_kg,
      scrap_fraction: m.scrap_fraction,
      weld_knockdown: m.weld_knockdown,
      weld_cov: m.weld_cov,
      galvanic_potential_V: m.galvanic_potential_V,
      repair_cost_factor: m.repair_cost_factor,
      p_damage: m.p_damage,
      source_note: m.source_note,
    })),
    mc_runs: Math.min(50000, Math.max(500, Math.round(Number($("inp-mc-runs").value) || 10000))),
    seed: state.seed,
    use_critic: useCritic,
    run_baseline_compare: $("chk-compare-baseline").checked,
    use_llm: state.useLlm,
    survival_threshold: state.survivalThreshold,
    galvanic_a: Number($("inp-gal-a").value) || 10,
    galvanic_dE0: Number($("inp-gal-de0").value) || 0.5,
  };
}

async function triggerSimulation() {
  if (state.selectedNames.size === 0) {
    showToast("Select at least one material candidate.");
    return;
  }
  const btnTop = $("btn-run-top");
  const btnBot = $("btn-run-bottom");
  btnTop.disabled = true;
  btnBot.disabled = true;
  btnBot.textContent = "Running simulation…";

  try {
    const payload = buildRunPayload();
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Simulation error" }));
      throw new Error(err.detail || "Simulation error");
    }
    const data = await res.json();
    state.lastResult = data;
    if (data.gemini) state.gemini = data.gemini;
    updateToolbarInfo();
    state.history.unshift({
      time: new Date().toLocaleTimeString(),
      part: payload.component_name,
      winner: data.winner ? data.winner.name : "None",
      score: data.winner ? data.winner.final_score.toFixed(4) : "0.0000",
      surv: data.winner ? data.winner.critic.survival.toFixed(3) : "0.000",
      pBest: data.winner ? `${(data.winner.p_best * 100).toFixed(1)}%` : "—",
      mode: data.mode.use_critic ? "Two-Agent" : "Baseline",
      result: data,
    });
    $("draft-status").textContent = "Simulation complete";
    $("draft-status").className = "chip chip-success";

    renderCAD();
    renderDebate(data);
    renderCharts(data);
    navigate("agent-debate");
    showToast(
      data.winner
        ? `Winner: ${data.winner.name} (P(best) ${(data.winner.p_best * 100).toFixed(1)}%)`
        : "All candidates rejected by mass/cost limits"
    );
  } catch (err) {
    showToast(`Error: ${err.message}`);
  } finally {
    btnTop.disabled = false;
    btnBot.disabled = false;
    btnBot.textContent = "Run simulation";
  }
}

// --------------------------------------------------------------------------
// Renderers: Debate, Charts, Reports, DB, Overview, Settings
// --------------------------------------------------------------------------
function renderDebate(data) {
  const w = data.winner;
  const kpiHtml = w
    ? `
      <div class="kpi-grid">
        <div class="kpi-card kpi-winner">
          <div class="kpi-label">Recommended Material</div>
          <div class="kpi-val">${esc(w.name)}</div>
          <div class="kpi-sub">${esc(w.join_method)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Mass / Thickness</div>
          <div class="kpi-val mono">${w.mass_kg.toFixed(2)} kg</div>
          <div class="kpi-sub">t = ${w.thickness_mm} mm · Ashby ${w.ashby_index}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Total Cost / Part</div>
          <div class="kpi-val mono">${formatINR(w.cost.total_inr)}</div>
          <div class="kpi-sub">Mitigation: ${formatINR(w.cost.mitigation_inr)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Reliability / Survival</div>
          <div class="kpi-val mono">β = ${formatBeta(w.reliability.beta)}</div>
          <div class="kpi-sub">Surv = ${w.critic.survival.toFixed(3)} · Rel = ${w.reliability.reliability.toFixed(4)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Confidence P(best)</div>
          <div class="kpi-val mono" style="color:var(--success)">${(w.p_best * 100).toFixed(1)}%</div>
          <div class="kpi-sub">${data.spec.mc_runs.toLocaleString()} MC runs</div>
        </div>
      </div>`
    : `<div class="alert-banner warning"><b>No feasible winner:</b> All selected candidates exceed mass (${data.spec.max_mass_kg} kg) or cost (${formatINR(data.spec.max_cost_inr)}) constraints.</div>`;

  let compareNote = "";
  if (data.baseline && data.baseline.winner_name) {
    if (data.baseline.flipped_by_critic) {
      compareNote = ` · <b>Critic flipped winner:</b> Baseline picked <code>${esc(data.baseline.winner_name)}</code> → Two-agent picked <code>${esc(w?.name)}</code>`;
    } else {
      compareNote = ` · Baseline also picked <code>${esc(data.baseline.winner_name)}</code>`;
    }
  }

  const roundsHtml = data.rounds
    .map((r) => {
      const bars = r.leader
        ? `
          <div class="score-bars">
            <div>
              <div class="bar-label"><span>Weight (norm)</span><span>${r.leader.norm_mass.toFixed(2)}</span></div>
              <div class="bar-track"><div class="bar-fill" style="width:${Math.round(r.leader.norm_mass * 100)}%"></div></div>
            </div>
            <div>
              <div class="bar-label"><span>Cost (norm)</span><span>${r.leader.norm_cost.toFixed(2)}</span></div>
              <div class="bar-track"><div class="bar-fill success" style="width:${Math.round(r.leader.norm_cost * 100)}%"></div></div>
            </div>
            <div>
              <div class="bar-label"><span>Risk health (Rel×Surv)</span><span>${r.leader.risk_health.toFixed(2)}</span></div>
              <div class="bar-track"><div class="bar-fill ${r.leader.risk_health >= 0.78 ? "success" : r.leader.risk_health >= 0.55 ? "warning" : "critical"}" style="width:${Math.round(r.leader.risk_health * 100)}%"></div></div>
            </div>
          </div>`
        : "";
      const mit = r.mitigation_action
        ? `<div class="judge-strip"><b>Judge mitigation step:</b> ${esc(r.mitigation_action)}</div>`
        : "";
      const stop = r.stopped_reason
        ? `<div class="judge-strip verdict"><b>Judge verdict:</b> ${esc(r.stopped_reason)}</div>`
        : "";
      return `
        <div>
          <div class="battle-row">
            <div class="msg-card proposer">
              <div class="msg-head">
                <span>Round ${r.round_num} — ${esc(r.proposer.leader_name)}</span>
                <span style="display:flex;gap:4px;align-items:center">
                  <span class="chip chip-muted mono" style="font-size:10px">${esc(r.proposer.source_key || "Rule-based")}</span>
                  <span class="chip chip-primary">Proposer</span>
                </span>
              </div>
              <div>${esc(r.proposer.text)}</div>
            </div>
            <div class="msg-card critic">
              <div class="msg-head">
                <span>Round ${r.round_num} — Rule Audit</span>
                <span style="display:flex;gap:4px;align-items:center">
                  <span class="chip chip-muted mono" style="font-size:10px">${esc(r.critic.source_key || "Rule-based")}</span>
                  <span class="chip chip-critical">${r.critic.challenged_rule_id ? esc(r.critic.challenged_rule_id) : "Closed"}</span>
                </span>
              </div>
              <div>${esc(r.critic.text)}</div>
            </div>
          </div>
          ${bars}
          ${mit}
          ${stop}
        </div>`;
    })
    .join("");

  const rowsHtml = data.evaluations
    .map((e) => {
      const chipCls =
        e.verdict === "Recommended"
          ? "chip-success"
          : e.verdict === "Eligible"
            ? "chip-primary"
            : "chip-critical";
      const pfMc =
        typeof e.reliability.pf_mc === "number"
          ? e.reliability.pf_mc.toFixed(4)
          : String(e.reliability.pf_mc);
      const subParts = [];
      if (e.status === "rejected" && e.rejection_reason) {
        subParts.push(`<span style="color:var(--on-critical-tint)">${esc(e.rejection_reason)}</span>`);
      } else {
        subParts.push(`Join: ${esc(e.join_method)}`);
      }
      if (e.critic.main_risk && e.critic.main_risk !== "None") {
        subParts.push(`Risk: ${esc(e.critic.main_risk)}`);
      }
      return `
        <tr class="${e.verdict === "Recommended" ? "row-winner" : ""}">
          <td class="mono" style="font-weight:700">${e.rank}</td>
          <td>
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <strong>${esc(e.name)}</strong>
              ${e.is_pareto ? '<span class="chip chip-success">Pareto</span>' : ""}
            </div>
            <div class="mat-sub">${subParts.join(" · ")}</div>
          </td>
          <td><span class="chip ${chipCls}">${esc(e.verdict)}</span></td>
          <td class="mono num-col">${e.mass_kg.toFixed(2)} kg</td>
          <td class="mono num-col">${formatINR(e.cost.total_inr)}</td>
          <td class="mono num-col">${formatBeta(e.reliability.beta)}</td>
          <td class="mono num-col">${pfMc}</td>
          <td class="mono num-col">${e.critic.survival.toFixed(3)}</td>
          <td class="mono num-col"><strong>${e.final_score.toFixed(4)}</strong></td>
          <td class="mono num-col" style="font-weight:${e.p_best > 0.5 ? "700" : "400"};color:${e.p_best > 0.5 ? "var(--success)" : "inherit"}">${(e.p_best * 100).toFixed(1)}%</td>
        </tr>`;
    })
    .join("");

  $("debate-content").innerHTML = `
    ${kpiHtml}
    <div class="alert-banner">
      <b>Mode:</b> ${data.mode.use_critic ? "Two-agent (Proposer vs Critic)" : "Single-agent baseline"}
      · <b>Text engine:</b> ${esc(data.mode.llm_status)}
      · <b>Judge:</b> ${esc(data.mode.stopped_reason)}${compareNote}
    </div>
    <div class="card" style="display:flex;flex-direction:column;gap:12px">
      <div class="card-head-row" style="margin-bottom:0">
        <h2 class="card-title">Adversarial Battle Log</h2>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn btn-sm" onclick="navigate('charts')">View Charts</button>
          <button type="button" class="btn btn-sm" onclick="downloadExport('csv')">Download CSV</button>
          <button type="button" class="btn btn-sm btn-primary" onclick="downloadExport('markdown')">Download Report (.md)</button>
        </div>
      </div>
      <div class="battle-headers">
        <div class="battle-col-head proposer">Proposer Agent</div>
        <div class="battle-col-head critic">Critic Agent</div>
      </div>
      ${roundsHtml}
    </div>
    <div class="card">
      <div class="card-head-row">
        <div>
          <h2 class="card-title">Final Ranked Shortlist</h2>
          <p class="card-sub">Full audit breakdown (zero horizontal scrolling — join method &amp; top risk shown under each material).</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>Material &amp; Key Details</th><th>Verdict</th><th class="num-col">Mass</th><th class="num-col">Cost</th>
              <th class="num-col"><span style="text-transform:none">β</span></th><th class="num-col">Pf (MC)</th><th class="num-col">Surv</th>
              <th class="num-col">Score</th><th class="num-col">P(best)</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `;
}

// --------------------------------------------------------------------------
// Publication-Grade Offline SVG Charts (Zero Overlap + Interactive Tooltips)
// --------------------------------------------------------------------------
function _shortMatName(name) {
  return name
    .replace("Aluminium ", "Al ")
    .replace("High-Strength Steel", "HS Steel")
    .replace("Titanium Ti-6Al-4V", "Ti-6Al-4V")
    .replace("Magnesium ", "Mg ");
}

function _rectsOverlap(a, b, pad = 4) {
  return !(
    a.x + a.w + pad < b.x ||
    b.x + b.w + pad < a.x ||
    a.y + a.h + pad < b.y ||
    b.y + b.h + pad < a.y
  );
}

function _showChartTooltip(ev, html) {
  const tip = $("chart-tooltip");
  if (!tip) return;
  tip.innerHTML = html;
  tip.hidden = false;
  const x = Math.min(window.innerWidth - 295, ev.clientX + 14);
  const y = Math.min(window.innerHeight - 135, ev.clientY - 12);
  tip.style.left = `${Math.max(10, x)}px`;
  tip.style.top = `${Math.max(10, y)}px`;
}

function _hideChartTooltip() {
  const tip = $("chart-tooltip");
  if (tip) tip.hidden = true;
}

function buildParetoSvg(evals, spec, useLog = true) {
  const W = 940, H = 400, pad = { l: 72, r: 44, t: 28, b: 50 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;

  const minM = Math.max(0, Math.min(...evals.map((e) => e.mass_kg), spec.max_mass_kg) * 0.72);
  const maxM = Math.max(...evals.map((e) => e.mass_kg), spec.max_mass_kg) * 1.12;
  const sx = (m) => pad.l + ((m - minM) / Math.max(maxM - minM, 1)) * innerW;

  const rawCosts = evals.map((e) => Math.max(e.cost.total_inr, 1));
  const minC = Math.min(...rawCosts, spec.max_cost_inr) * 0.72;
  const maxC = Math.max(...rawCosts, spec.max_cost_inr) * 1.32;
  const sy = (c) => {
    const cv = Math.max(c, 1);
    if (useLog) {
      const lo = Math.log10(Math.max(minC, 1));
      const hi = Math.log10(Math.max(maxC, 10));
      return pad.t + innerH - ((Math.log10(cv) - lo) / Math.max(hi - lo, 0.1)) * innerH;
    }
    return pad.t + innerH - (cv / maxC) * innerH;
  };

  // Y ticks
  const yTickVals = useLog
    ? [5000, 10000, 20000, 50000, 100000, 250000].filter((v) => v >= minC * 0.9 && v <= maxC * 1.05)
    : [0, 0.25, 0.5, 0.75, 1].map((t) => maxC * t);

  const yGrid = yTickVals
    .map((v) => {
      const y = sy(Math.max(v, 1));
      const lbl = v >= 1000 ? `₹${Math.round(v / 1000)}k` : `₹${Math.round(v)}`;
      return `<line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${W - pad.r}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-width="0.9"/>
              <text x="${pad.l - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="var(--on-surface-2)" font-family="IBM Plex Mono, monospace">${lbl}</text>`;
    })
    .join("");

  // X ticks
  const xCount = 6;
  const xGrid = Array.from({ length: xCount + 1 }, (_, i) => {
    const val = minM + ((maxM - minM) * i) / xCount;
    const x = sx(val);
    return `<line x1="${x.toFixed(1)}" y1="${pad.t}" x2="${x.toFixed(1)}" y2="${H - pad.b}" stroke="var(--border)" stroke-width="0.6" opacity="0.6"/>
            <text x="${x.toFixed(1)}" y="${H - pad.b + 18}" text-anchor="middle" font-size="11" fill="var(--on-surface-2)" font-family="IBM Plex Mono, monospace">${val.toFixed(0)} kg</text>`;
  }).join("");

  // Feasible Zone rectangle
  const fx2 = Math.max(pad.l, Math.min(W - pad.r, sx(spec.max_mass_kg)));
  const fy1 = Math.max(pad.t, Math.min(H - pad.b, sy(spec.max_cost_inr)));
  const feasibleRect = `
    <rect x="${pad.l}" y="${fy1.toFixed(1)}" width="${Math.max(0, fx2 - pad.l).toFixed(1)}" height="${Math.max(0, H - pad.b - fy1).toFixed(1)}" fill="var(--success)" opacity="0.07"/>
    <text x="${pad.l + 10}" y="${(H - pad.b - 10).toFixed(1)}" font-size="10.5" font-weight="600" fill="var(--success)" opacity="0.78" font-family="Inter, sans-serif">FEASIBLE ZONE</text>
  `;

  // Pareto dashed curve
  const paretoPts = evals
    .filter((e) => e.is_pareto)
    .sort((a, b) => a.mass_kg - b.mass_kg)
    .map((e) => `${sx(e.mass_kg).toFixed(1)},${sy(e.cost.total_inr).toFixed(1)}`)
    .join(" ");

  // Reserve bounding boxes for limit labels + all dots so labels NEVER collide
  const occupied = [
    { x: fx2 - 86, y: pad.t + 2, w: 86, h: 20 },       // "Max X kg"
    { x: W - pad.r - 92, y: fy1 - 20, w: 92, h: 20 },  // "Max ₹Y k"
  ];
  const winnerName = evals[0]?.verdict === "Recommended" ? evals[0].name : null;

  const nodes = evals.map((e) => ({
    e,
    cx: sx(e.mass_kg),
    cy: sy(e.cost.total_inr),
    short: _shortMatName(e.name) + (e.name === winnerName ? " ★" : ""),
    isWinner: e.name === winnerName,
    r: e.name === winnerName ? 8 : e.is_pareto ? 6.5 : 5.5,
  }));
  nodes.forEach((n) => occupied.push({ x: n.cx - n.r, y: n.cy - n.r, w: n.r * 2, h: n.r * 2 }));

  const offsets = [
    [18, -10], [-18, -10],
    [20, -34], [20, 18],
    [-20, -34], [-20, 18],
    [0, -40], [0, 26],
    [42, -52], [-42, -52],
    [42, 34], [-42, 34],
    [68, -28], [-68, -28],
    [68, 20], [-68, 20],
    [0, -64], [0, 48],
    [92, -46], [-92, -46],
    [92, 24], [-92, 24],
    [118, -18], [-118, -18],
  ];

  const placedLabels = [];
  const labelOrder = [...nodes].sort((a, b) => (b.isWinner ? 1 : 0) - (a.isWinner ? 1 : 0) || a.cy - b.cy);
  for (const n of labelOrder) {
    const bw = Math.round(n.short.length * 6.9 + 16);
    const bh = 20;
    let bestBox = null;
    for (const [dx, dy] of offsets) {
      const x = dx < 0 ? n.cx + dx - bw : dx === 0 ? n.cx - bw / 2 : n.cx + dx;
      const y = n.cy + dy;
      const box = { x, y, w: bw, h: bh };
      if (box.x < pad.l + 4 || box.x + box.w > W - pad.r - 4 || box.y < pad.t + 4 || box.y + box.h > H - pad.b - 4) {
        continue;
      }
      if (!occupied.some((o) => _rectsOverlap(box, o, 4))) {
        bestBox = box;
        break;
      }
    }
    if (!bestBox) {
      bestBox = {
        x: Math.max(pad.l + 4, Math.min(W - pad.r - bw - 4, n.cx + 14)),
        y: Math.max(pad.t + 4, Math.min(H - pad.b - bh - 4, n.cy - 10)),
        w: bw,
        h: bh,
      };
    }
    occupied.push(bestBox);
    placedLabels.push({ n, box: bestBox });
  }

  const leadersSvg = placedLabels
    .map(({ n, box }) => {
      const tx = Math.max(box.x, Math.min(box.x + box.w, n.cx));
      const ty = Math.max(box.y, Math.min(box.y + box.h, n.cy));
      return `<line x1="${n.cx.toFixed(1)}" y1="${n.cy.toFixed(1)}" x2="${tx.toFixed(1)}" y2="${ty.toFixed(1)}" stroke="var(--on-surface-2)" stroke-width="1" opacity="0.5"/>`;
    })
    .join("");

  const pillsSvg = placedLabels
    .map(({ n, box }) => {
      const stroke = n.isWinner ? "var(--success)" : "var(--border)";
      const textFill = n.isWinner ? "var(--on-success-tint)" : "var(--on-surface)";
      const fill = n.isWinner ? "var(--success-tint)" : "var(--surface)";
      const fw = n.isWinner ? "700" : "600";
      return `<g pointer-events="none">
        <rect x="${box.x.toFixed(1)}" y="${box.y.toFixed(1)}" width="${box.w}" height="${box.h}" rx="5" fill="${fill}" fill-opacity="0.96" stroke="${stroke}" stroke-width="${n.isWinner ? "1.3" : "0.9"}"/>
        <text x="${(box.x + box.w / 2).toFixed(1)}" y="${(box.y + 13.5).toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="${fw}" fill="${textFill}" font-family="Inter, sans-serif">${esc(n.short)}</text>
      </g>`;
    })
    .join("");

  const dotsSvg = nodes
    .map((n, idx) => {
      const fill = n.isWinner ? "var(--success)" : n.e.status === "eligible" ? "var(--primary)" : "var(--muted)";
      return `<circle class="pareto-dot" data-idx="${idx}" cx="${n.cx.toFixed(1)}" cy="${n.cy.toFixed(1)}" r="${n.r}" fill="${fill}" stroke="var(--surface)" stroke-width="2"/>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${W} ${H}" id="pareto-svg">
    ${feasibleRect}
    ${yGrid}${xGrid}
    <line x1="${pad.l}" y1="${H - pad.b}" x2="${W - pad.r}" y2="${H - pad.b}" stroke="var(--border)" stroke-width="1.3"/>
    <line x1="${pad.l}" y1="${pad.t}" x2="${pad.l}" y2="${H - pad.b}" stroke="var(--border)" stroke-width="1.3"/>
    <line x1="${fx2.toFixed(1)}" y1="${pad.t}" x2="${fx2.toFixed(1)}" y2="${H - pad.b}" stroke="var(--critical)" stroke-dasharray="5 4" stroke-width="1.3"/>
    <rect x="${(fx2 - 84).toFixed(1)}" y="${(pad.t + 3).toFixed(1)}" width="80" height="17" rx="4" fill="var(--critical-tint)" stroke="var(--critical)" stroke-width="0.6"/>
    <text x="${(fx2 - 44).toFixed(1)}" y="${(pad.t + 15).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="600" fill="var(--on-critical-tint)" font-family="IBM Plex Mono, monospace">Max ${spec.max_mass_kg} kg</text>
    <line x1="${pad.l}" y1="${fy1.toFixed(1)}" x2="${W - pad.r}" y2="${fy1.toFixed(1)}" stroke="var(--warning)" stroke-dasharray="5 4" stroke-width="1.3"/>
    <rect x="${(W - pad.r - 88).toFixed(1)}" y="${(fy1 - 20).toFixed(1)}" width="86" height="17" rx="4" fill="var(--warning-tint)" stroke="var(--warning)" stroke-width="0.6"/>
    <text x="${(W - pad.r - 45).toFixed(1)}" y="${(fy1 - 8).toFixed(1)}" text-anchor="middle" font-size="10" font-weight="600" fill="var(--on-warning-tint)" font-family="IBM Plex Mono, monospace">Max ₹${Math.round(spec.max_cost_inr / 1000)}k</text>
    ${paretoPts ? `<polyline points="${paretoPts}" fill="none" stroke="var(--success)" stroke-width="2.2" stroke-dasharray="6 4" opacity="0.85"/>` : ""}
    ${leadersSvg}
    ${pillsSvg}
    ${dotsSvg}
    <text x="${pad.l + innerW / 2}" y="${H - 12}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--on-surface-2)">Panel Mass (kg)</text>
    <text x="18" y="${pad.t + innerH / 2}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--on-surface-2)" transform="rotate(-90 18 ${pad.t + innerH / 2})">Total Cost per Part (INR${useLog ? ", log scale" : ""})</text>
  </svg>`;
}

function buildPBestSvg(evals) {
  const ordered = [...evals].sort((a, b) => b.p_best - a.p_best);
  const W = 520, H = 315, pad = { l: 146, r: 58, t: 14, b: 36 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const rowH = innerH / Math.max(ordered.length, 1);

  const bars = ordered
    .map((e, i) => {
      const y = pad.t + i * rowH + rowH * 0.22;
      const h = Math.max(rowH * 0.56, 13);
      const isTop = i === 0 && e.p_best > 0;
      const w = e.p_best > 0 ? Math.max(e.p_best * innerW, 4) : 0;
      const fill = isTop ? "var(--success)" : "var(--primary)";
      return `<g>
        <text x="${pad.l - 10}" y="${(y + h * 0.72).toFixed(1)}" text-anchor="end" font-size="11.5" font-weight="${isTop ? "700" : "500"}" fill="var(--on-surface)">${esc(e.name)}</text>
        <rect x="${pad.l}" y="${y.toFixed(1)}" width="${innerW}" height="${h.toFixed(1)}" rx="4" fill="var(--surface-2)"/>
        ${w > 0 ? `<rect x="${pad.l}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${fill}"><title>${esc(e.name)}: ${(e.p_best * 100).toFixed(1)}%</title></rect>` : ""}
        <text x="${W - pad.r + 10}" y="${(y + h * 0.72).toFixed(1)}" font-size="11" font-weight="${isTop ? "700" : "500"}" fill="${isTop ? "var(--success)" : "var(--on-surface-2)"}" font-family="IBM Plex Mono, monospace">${(e.p_best * 100).toFixed(1)}%</text>
      </g>`;
    })
    .join("");

  return `<svg viewBox="0 0 ${W} ${H}">
    ${bars}
    <text x="${pad.l + innerW / 2}" y="${H - 10}" text-anchor="middle" font-size="11" fill="var(--on-surface-2)">Win share across 10,000 randomized trials</text>
  </svg>`;
}

function buildHistogramSvg(hist) {
  if (!hist) return `<div class="empty-state">No eligible winner to plot strength vs. load histogram.</div>`;
  const W = 560, H = 315, pad = { l: 52, r: 22, t: 30, b: 48 };
  const innerW = W - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const n = hist.bin_centers.length;
  const maxCount = Math.max(...hist.r_counts, ...hist.s_counts, 1);
  const bw = innerW / n;
  const spanX = Math.max(hist.x_max - hist.x_min, 1);
  const sx = (val) => pad.l + ((val - hist.x_min) / spanX) * innerW;

  const yGrid = [0, 0.25, 0.5, 0.75, 1]
    .map((t) => {
      const y = pad.t + innerH * (1 - t);
      const count = Math.round(maxCount * t);
      return `<line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${W - pad.r}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-width="0.7"/>
              <text x="${pad.l - 7}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="10" fill="var(--on-surface-2)" font-family="IBM Plex Mono, monospace">${count}</text>`;
    })
    .join("");

  const rBars = hist.r_counts
    .map((c, i) => {
      const bh = (c / maxCount) * innerH;
      return `<rect x="${(pad.l + i * bw).toFixed(1)}" y="${(pad.t + innerH - bh).toFixed(1)}" width="${Math.max(1, bw - 1).toFixed(1)}" height="${bh.toFixed(1)}" fill="#059669" opacity="0.62"/>`;
    })
    .join("");
  const sBars = hist.s_counts
    .map((c, i) => {
      const bh = (c / maxCount) * innerH;
      return `<rect x="${(pad.l + i * bw).toFixed(1)}" y="${(pad.t + innerH - bh).toFixed(1)}" width="${Math.max(1, bw - 1).toFixed(1)}" height="${bh.toFixed(1)}" fill="#DC2626" opacity="0.58"/>`;
    })
    .join("");

  const xTicks = [0, 0.25, 0.5, 0.75, 1]
    .map((t) => {
      const x = pad.l + innerW * t;
      const v = (hist.x_min + spanX * t).toFixed(0);
      return `<text x="${x.toFixed(1)}" y="${H - pad.b + 16}" text-anchor="middle" font-size="10" fill="var(--on-surface-2)" font-family="IBM Plex Mono, monospace">${v}</text>`;
    })
    .join("");

  const muSX = sx(hist.mu_S_MPa);
  const muRX = sx(hist.mu_R_MPa);

  return `<svg viewBox="0 0 ${W} ${H}">
    ${yGrid}
    ${sBars}${rBars}
    <line x1="${muSX.toFixed(1)}" y1="${pad.t}" x2="${muSX.toFixed(1)}" y2="${H - pad.b}" stroke="#DC2626" stroke-width="1.4" stroke-dasharray="4 3"/>
    <text x="${muSX.toFixed(1)}" y="${pad.t - 6}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#DC2626" font-family="IBM Plex Mono, monospace">μS=${hist.mu_S_MPa}</text>
    <line x1="${muRX.toFixed(1)}" y1="${pad.t}" x2="${muRX.toFixed(1)}" y2="${H - pad.b}" stroke="#059669" stroke-width="1.4" stroke-dasharray="4 3"/>
    <text x="${muRX.toFixed(1)}" y="${pad.t - 6}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#059669" font-family="IBM Plex Mono, monospace">μR=${hist.mu_R_MPa}</text>
    <line x1="${pad.l}" y1="${pad.t + innerH}" x2="${W - pad.r}" y2="${pad.t + innerH}" stroke="var(--border)" stroke-width="1.2"/>
    ${xTicks}
    <text x="${pad.l + innerW / 2}" y="${H - 10}" text-anchor="middle" font-size="11" fill="var(--on-surface-2)">MPa  ·  ${hist.sample_count.toLocaleString()} samples  ·  Pf(MC)=${hist.pf_mc.toFixed(4)}  ·  β=${formatBeta(hist.beta)}</text>
  </svg>`;
}

function renderCharts(data) {
  const useLog = state.paretoLog !== false;
  $("charts-content").innerHTML = `
    <div class="charts-stack">
      <div class="card">
        <div class="card-head-row">
          <div>
            <h2 class="card-title">Mass vs. Total Cost (Pareto Front)</h2>
            <p class="card-sub">Hover any dot for exact specs. Lower-left inside the green zone is lighter and cheaper.</p>
          </div>
          <button type="button" class="btn btn-sm" id="btn-toggle-log">${useLog ? "Switch to Linear Scale" : "Switch to Log Scale"}</button>
        </div>
        <div class="chart-box">${buildParetoSvg(data.evaluations, data.spec, useLog)}</div>
        <div class="chart-legend">
          <span class="legend-item"><span class="legend-dot" style="background:var(--success)"></span> Winner ★</span>
          <span class="legend-item"><span class="legend-dot" style="background:var(--primary)"></span> Eligible candidate</span>
          <span class="legend-item"><span class="legend-dot" style="background:var(--muted)"></span> Rejected (mass/cost limit)</span>
          <span class="legend-item"><span class="legend-line"></span> Pareto front</span>
          <span class="legend-item"><span class="legend-box"></span> Feasible zone</span>
        </div>
      </div>
      <div class="charts-2">
        <div class="card">
          <h2 class="card-title">Ranking Confidence: P(best)</h2>
          <div class="chart-box">${buildPBestSvg(data.evaluations)}</div>
        </div>
        <div class="card">
          <h2 class="card-title">Strength vs. Load Stress — ${esc(data.winner?.name || "None")}</h2>
          <div class="chart-box">${buildHistogramSvg(data.histogram)}</div>
          <div class="chart-legend">
            <span class="legend-item"><span class="legend-dot" style="background:#059669"></span> Strength R (μ=${data.histogram?.mu_R_MPa ?? "—"} MPa)</span>
            <span class="legend-item"><span class="legend-dot" style="background:#DC2626"></span> Load S (μ=${data.histogram?.mu_S_MPa ?? "—"} MPa)</span>
            <span class="legend-item">Overlap = failure probability Pf</span>
          </div>
        </div>
      </div>
    </div>
  `;

  $("btn-toggle-log").addEventListener("click", () => {
    state.paretoLog = !useLog;
    renderCharts(data);
  });

  const svg = $("pareto-svg");
  if (svg) {
    const winnerName = data.evaluations[0]?.verdict === "Recommended" ? data.evaluations[0].name : null;
    svg.querySelectorAll(".pareto-dot").forEach((dot) => {
      const idx = Number(dot.dataset.idx);
      const ev = data.evaluations[idx];
      if (!ev) return;
      dot.addEventListener("mouseenter", (e) => {
        const badge = ev.name === winnerName ? "★ Winner" : ev.verdict;
        const tipHtml = `
          <div style="font-weight:700;font-size:13px;margin-bottom:4px">${esc(ev.name)} <span style="opacity:0.75;font-weight:500">(${badge})</span></div>
          <div>Mass: <b>${ev.mass_kg.toFixed(2)} kg</b> &nbsp;|&nbsp; Cost: <b>${formatINR(ev.cost.total_inr)}</b></div>
          <div>β: <b>${formatBeta(ev.reliability.beta)}</b> &nbsp;|&nbsp; Surv: <b>${ev.critic.survival.toFixed(3)}</b> &nbsp;|&nbsp; P(best): <b>${(ev.p_best * 100).toFixed(1)}%</b></div>
          ${ev.rejection_reason ? `<div style="color:#FCA5A5;margin-top:4px">${esc(ev.rejection_reason)}</div>` : `<div style="color:#6EE7B7;margin-top:4px">Score: ${ev.final_score.toFixed(4)}</div>`}
        `;
        _showChartTooltip(e, tipHtml);
      });
      dot.addEventListener("mousemove", (e) => {
        const tip = $("chart-tooltip");
        if (tip && !tip.hidden) {
          tip.style.left = `${Math.max(10, Math.min(window.innerWidth - 295, e.clientX + 14))}px`;
          tip.style.top = `${Math.max(10, Math.min(window.innerHeight - 135, e.clientY - 12))}px`;
        }
      });
      dot.addEventListener("mouseleave", _hideChartTooltip);
    });
  }
}

function renderReports() {
  if (!state.lastResult) {
    $("reports-content").innerHTML = `<div class="empty-state">Run a simulation first to generate the "Why Not the Others" audit, CSV export, and Markdown report.</div>`;
    return;
  }
  const d = state.lastResult;
  const winnerName = d.winner?.name;
  const others = d.evaluations.filter((e) => e.name !== winnerName);
  const cards = others
    .map((e) => {
      if (e.status === "rejected") {
        return `<div class="why-item rejected">
          <strong>${esc(e.name)}</strong> <span class="chip chip-critical">Rejected</span>
          <div style="margin-top:4px;font-size:12px">${esc(e.rejection_reason)}</div>
          <div class="mono" style="margin-top:4px;font-size:11px;color:var(--on-surface-2)">Risk: ${esc(e.critic.main_risk)}</div>
        </div>`;
      }
      const gap = d.winner ? (d.winner.final_score - e.final_score).toFixed(4) : "0.0000";
      return `<div class="why-item runner">
        <strong>${esc(e.name)}</strong> <span class="chip chip-muted">Runner-up</span>
        <div style="margin-top:4px;font-size:12px">Score ${e.final_score.toFixed(4)} (gap −${gap}) · Mass ${e.mass_kg} kg · Cost ${formatINR(e.cost.total_inr)}</div>
        <div class="mono" style="margin-top:4px;font-size:11px;color:var(--on-surface-2)">Surv ${e.critic.survival.toFixed(3)} · Risk: ${esc(e.critic.main_risk)}</div>
      </div>`;
    })
    .join("");

  $("reports-content").innerHTML = `
    <div class="card">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <h2 class="card-title" style="margin:0">Why Not the Others?</h2>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn btn-sm" onclick="downloadExport('csv')">Download CSV</button>
          <button type="button" class="btn btn-sm btn-primary" onclick="downloadExport('markdown')">Download One-Page Report (.md)</button>
        </div>
      </div>
      <div class="why-grid">${cards}</div>
    </div>
    <div class="card">
      <h2 class="card-title">One-Page Markdown Report Preview</h2>
      <div class="markdown-pre">${esc(d.exports.markdown)}</div>
    </div>
  `;
}

function downloadExport(kind) {
  if (!state.lastResult) return;
  const content = kind === "csv" ? state.lastResult.exports.csv : state.lastResult.exports.markdown;
  const mime = kind === "csv" ? "text/csv;charset=utf-8" : "text/markdown;charset=utf-8";
  const ext = kind === "csv" ? "csv" : "md";
  const slug = (state.lastResult.spec.part_type || "matduel").toLowerCase().replace(/\s+/g, "_");
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `matduel_${slug}.${ext}`;
  a.click();
  URL.revokeObjectURL(url);
  showToast(`Downloaded matduel_${slug}.${ext}`);
}

function renderOverview() {
  const d = state.lastResult;
  const benchHtml = state.lastBenchmark
    ? `<div class="kpi-grid" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px">
        <div class="kpi-card"><div class="kpi-label">Cases Evaluated</div><div class="kpi-val mono">${state.lastBenchmark.total}</div></div>
        <div class="kpi-card"><div class="kpi-label">Single-Agent Baseline</div><div class="kpi-val mono">${state.lastBenchmark.baseline_hits}/${state.lastBenchmark.total} (${state.lastBenchmark.baseline_accuracy_pct}%)</div></div>
        <div class="kpi-card"><div class="kpi-label">Two-Agent MatDuel</div><div class="kpi-val mono" style="color:var(--success)">${state.lastBenchmark.duel_hits}/${state.lastBenchmark.total} (${state.lastBenchmark.duel_accuracy_pct}%)</div></div>
      </div>
      <div class="table-wrap"><table><thead><tr><th>Case</th><th>Scenario</th><th>Expected (Placeholder)</th><th>Baseline</th><th>MatDuel</th><th>Surv</th></tr></thead><tbody>
        ${state.lastBenchmark.cases.map((c) => `<tr>
          <td class="mono">${c.Case}</td>
          <td>${esc(c["Part Scenario"])}</td>
          <td>${esc(c["Expected (Placeholder)"])}</td>
          <td>${esc(c["Single-Agent Pick"])} ${c["Baseline OK"] ? '<span class="chip chip-success">OK</span>' : '<span class="chip chip-muted">Miss</span>'}</td>
          <td>${esc(c["Two-Agent Pick"])} ${c["MatDuel OK"] ? '<span class="chip chip-success">OK</span>' : '<span class="chip chip-muted">Miss</span>'}</td>
          <td class="mono">${c["Final Surv"]}</td>
        </tr>`).join("")}
      </tbody></table></div>`
    : `<div class="cad-status-note">Click <b>Run 10-case benchmark</b> to compare single-agent baseline vs. two-agent MatDuel accuracy against placeholder benchmark cases.</div>`;

  $("overview-content").innerHTML = `
    <div class="alert-banner warning"><b>Mandatory notice:</b> Pre-screening decision support only. Not a safety certification. Replace all PLACEHOLDER parameters before production use.</div>
    <div class="kpi-grid" style="grid-template-columns:repeat(4,1fr)">
      <div class="kpi-card"><div class="kpi-label">Loaded Materials</div><div class="kpi-val mono">${getAllMaterials().length}</div><div class="kpi-sub">data/materials.csv</div></div>
      <div class="kpi-card"><div class="kpi-label">Active Critic Rules</div><div class="kpi-val mono">${state.rules.length + 1}</div><div class="kpi-sub">JSON + logistic galvanic</div></div>
      <div class="kpi-card"><div class="kpi-label">Session Runs</div><div class="kpi-val mono">${state.history.length}</div><div class="kpi-sub">${d ? `Last: ${d.winner?.name || "None"}` : "No runs yet"}</div></div>
      <div class="kpi-card"><div class="kpi-label">LLM Mode</div><div class="kpi-val">${state.useLlm ? "Enabled" : "Offline"}</div><div class="kpi-sub">${state.init?.defaults.llm_key_present ? "API key detected" : "Rule-based templates"}</div></div>
    </div>
    <div class="card">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
        <h2 class="card-title" style="margin:0">Benchmark Suite (eval.py — 10 Cases)</h2>
        <button type="button" class="btn btn-primary btn-sm" id="btn-run-bench">Run 10-case benchmark</button>
      </div>
      ${benchHtml}
    </div>
  `;
  $("btn-run-bench").addEventListener("click", runBenchmarkFromUI);
}

async function runBenchmarkFromUI() {
  const btn = $("btn-run-bench");
  btn.disabled = true;
  btn.textContent = "Running…";
  try {
    const res = await fetch("/api/benchmark", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mc_runs: 1000, seed: state.seed }),
    });
    if (!res.ok) throw new Error("Benchmark failed");
    state.lastBenchmark = await res.json();
    renderOverview();
    showToast(`Benchmark complete: MatDuel ${state.lastBenchmark.duel_hits}/${state.lastBenchmark.total}`);
  } catch (err) {
    showToast(err.message);
  }
}

function renderProjects() {
  const cards = Object.values(state.presets)
    .map(
      (p) => `<div class="card" style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <h3 style="margin:0;font-size:15px">${esc(p.name)}</h3>
          <span class="chip chip-primary mono">${Math.round(p.length_m * 1000)}×${Math.round(p.width_m * 1000)} mm</span>
        </div>
        <div style="color:var(--on-surface-2);font-size:12.5px">${esc(p.description)}</div>
        <div class="mono" style="font-size:11.5px">S=${p.stiffness_n_per_m.toLocaleString()} N/m · F=${p.load_n.toLocaleString()} N · ≤${p.max_mass_kg} kg · ≤${formatINR(p.max_cost_inr)} · Joined to ${esc(p.joined_to)}</div>
        <div><button type="button" class="btn btn-primary btn-sm" data-load-preset="${esc(p.name)}">Load into workspace</button></div>
      </div>`
    )
    .join("");
  $("projects-content").innerHTML = `<div class="why-grid" style="grid-template-columns:repeat(auto-fill,minmax(320px,1fr))">${cards}</div>`;
  $("projects-content").querySelectorAll("[data-load-preset]").forEach((b) => {
    b.addEventListener("click", () => {
      applyPreset(b.dataset.loadPreset);
      navigate("material-selection");
      showToast(`Loaded preset: ${b.dataset.loadPreset}`);
    });
  });
}

function renderHistory() {
  if (!state.history.length) {
    $("history-content").innerHTML = `<div class="empty-state">No simulations recorded in this session yet.</div>`;
    return;
  }
  $("history-content").innerHTML = `
    <div class="card"><h2 class="card-title">Session Analysis History</h2>
      <div class="table-wrap"><table><thead><tr><th>Time</th><th>Component</th><th>Mode</th><th>Winner</th><th>Score</th><th>Surv</th><th>P(best)</th><th></th></tr></thead><tbody>
        ${state.history.map((h, i) => `<tr>
          <td class="mono">${esc(h.time)}</td><td>${esc(h.part)}</td><td>${esc(h.mode)}</td>
          <td><strong>${esc(h.winner)}</strong></td><td class="mono">${h.score}</td><td class="mono">${h.surv}</td><td class="mono">${h.pBest}</td>
          <td><button type="button" class="btn btn-sm" data-restore-hist="${i}">Open</button></td>
        </tr>`).join("")}
      </tbody></table></div>
    </div>`;
  $("history-content").querySelectorAll("[data-restore-hist]").forEach((b) => {
    b.addEventListener("click", () => {
      const h = state.history[Number(b.dataset.restoreHist)];
      state.lastResult = h.result;
      renderDebate(h.result);
      renderCharts(h.result);
      navigate("agent-debate");
    });
  });
}

function renderVerification() {
  const placeholders = getAllMaterials().filter((m) => m.is_placeholder);
  $("verification-content").innerHTML = `
    <div class="alert-banner warning"><b>Human Verification Queue:</b> ${placeholders.length} material records and all ${state.rules.length} critic rules currently contain <code>PLACEHOLDER</code> hackathon values. Replace with cited MMPDS/MatWeb/OEM FMEA values before certification or design freeze.</div>
    <div class="card"><h2 class="card-title">Unverified Material Records</h2>
      <div class="table-wrap"><table><thead><tr><th>Material</th><th>Status</th><th>Source Note</th></tr></thead><tbody>
        ${placeholders.map((m) => `<tr><td><strong>${esc(m.name)}</strong></td><td><span class="chip chip-warning">Pending verification</span></td><td class="mono">${esc(m.source_note)}</td></tr>`).join("")}
      </tbody></table></div>
    </div>
  `;
}

function renderDatabase() {
  const matRows = getAllMaterials()
    .map(
      (m) => `<tr>
        <td><strong>${esc(m.name)}</strong></td>
        <td class="mono">${m.density_kg_m3}</td>
        <td class="mono">${m.E_GPa}</td>
        <td class="mono">${m.yield_MPa}</td>
        <td class="mono">${m.yield_cov}</td>
        <td class="mono">${formatINR(m.price_inr_per_kg)}</td>
        <td class="mono">${(m.scrap_fraction * 100).toFixed(0)}%</td>
        <td class="mono">${m.weld_knockdown}</td>
        <td class="mono">${m.galvanic_potential_V} V</td>
        <td class="mono">${m.repair_cost_factor}</td>
        <td class="mono">${m.p_damage}</td>
        <td class="wrap" style="font-size:11px;color:var(--on-surface-2)">${esc(m.source_note)}</td>
      </tr>`
    )
    .join("");

  const ruleRows = state.rules
    .map(
      (r) => `<tr>
        <td class="mono">${esc(r.id)}</td>
        <td><strong>${esc(r.name)}</strong></td>
        <td class="mono" style="font-size:11px">${esc(r.condition)}</td>
        <td class="mono">${r.p_k}</td>
        <td class="wrap">${esc(r.mitigation)}</td>
        <td class="mono">+${formatINR(r.mitigation_cost_inr)}</td>
      </tr>`
    )
    .join("");

  $("database-content").innerHTML = `
    <div class="card"><h2 class="card-title">Materials Library (data/materials.csv)</h2>
      <div class="table-wrap"><table><thead><tr>
        <th>Name</th><th>ρ (kg/m³)</th><th>E (GPa)</th><th>Yield (MPa)</th><th>yCOV</th>
        <th>Price/kg</th><th>Scrap</th><th>k_weld</th><th>E_gal</th><th>Repair×</th><th>p_dmg</th><th>Source</th>
      </tr></thead><tbody>${matRows}</tbody></table></div>
    </div>
    <div class="card"><h2 class="card-title">Critic Flaw Rules (data/critic_rules.json)</h2>
      <div class="table-wrap"><table><thead><tr>
        <th>Rule ID</th><th>Name</th><th>Condition (Safe AST)</th><th>p_k</th><th>Mitigation</th><th>Cost</th>
      </tr></thead><tbody>${ruleRows}</tbody></table></div>
    </div>
  `;
}

async function refreshGeminiStatus() {
  try {
    const res = await fetch("/api/gemini/status");
    if (res.ok) {
      state.gemini = await res.json();
      updateToolbarInfo();
    }
  } catch {
    // ignore transient UI refresh errors
  }
}

function renderAiUsage() {
  const g = state.gemini || {
    configured: false,
    total_keys: 0,
    active_keys: 0,
    model: "gemini-2.5-flash",
    available_models: ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-pro"],
    next_slot_id: null,
    total_requests: 0,
    total_failovers: 0,
    keys: [],
  };

  const statusRows = g.keys.length
    ? g.keys
        .map((k) => {
          const chipCls =
            k.status === "active"
              ? "chip-success"
              : k.status === "cooldown"
                ? "chip-warning"
                : "chip-critical";
          const nextTag = g.next_slot_id === k.slot_id ? ' <span class="chip chip-primary">Next in RR</span>' : "";
          const cd = k.cooldown_remaining_s > 0 ? ` (${k.cooldown_remaining_s}s)` : "";
          return `<tr>
            <td class="mono"><strong>Key ${k.slot_id}</strong>${nextTag}</td>
            <td class="mono">${esc(k.masked)}</td>
            <td><span class="chip ${chipCls}">${esc(k.status)}${cd}</span></td>
            <td class="mono">${k.requests_ok}</td>
            <td class="mono">${k.requests_failed}</td>
            <td>${esc(k.last_role || "—")}</td>
            <td class="wrap" style="font-size:11.5px;color:var(--on-surface-2)">${esc(k.last_error || "Healthy")}</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="7" style="text-align:center;color:var(--on-surface-2);padding:16px">No Gemini API keys configured yet. Paste up to 4 keys below (stored locally in git-ignored <code>.env</code>).</td></tr>`;

  const modelOpts = (g.available_models || ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-pro"])
    .map((m) => `<option value="${esc(m)}" ${m === g.model ? "selected" : ""}>${esc(m)}</option>`)
    .join("");

  $("ai-usage-content").innerHTML = `
    <div class="kpi-grid" style="grid-template-columns:repeat(4,1fr)">
      <div class="kpi-card">
        <div class="kpi-label">Round-Robin Pool</div>
        <div class="kpi-val mono">${g.active_keys} / ${g.total_keys} Active</div>
        <div class="kpi-sub">${g.configured ? "Auto-failover armed" : "Offline template fallback"}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Gemini Model</div>
        <div class="kpi-val mono">${esc(g.model)}</div>
        <div class="kpi-sub">OpenAI-compat v1beta endpoint</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Total Calls Served</div>
        <div class="kpi-val mono">${g.total_requests}</div>
        <div class="kpi-sub">Last: ${esc(g.last_used_label || "—")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Automatic Failovers</div>
        <div class="kpi-val mono">${g.total_failovers}</div>
        <div class="kpi-sub">Switches on 429 / quota / 401</div>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <h2 class="card-title" style="margin:0">Gemini 4-Key Round-Robin Status</h2>
        <div style="display:flex;gap:8px">
          <button type="button" class="btn btn-sm" id="btn-gem-refresh">Refresh</button>
          <button type="button" class="btn btn-sm" id="btn-gem-reset">Reset Exhausted Keys</button>
          <button type="button" class="btn btn-sm btn-primary" id="btn-gem-test">Test All Keys</button>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Slot</th><th>Masked Key</th><th>Status</th><th>OK</th><th>Fail</th><th>Last Agent</th><th>Notes</th></tr></thead>
          <tbody>${statusRows}</tbody>
        </table>
      </div>
    </div>

    <div class="card" style="max-width:680px;display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
        <h2 class="card-title" style="margin:0">Configure 4 Gemini API Keys (Saved locally to .env)</h2>
        <span class="chip chip-warning">Git-ignored · Never exposed in full</span>
      </div>
      <div class="field-grid-2">
        <label class="field"><span class="field-label">GEMINI_API_KEY_1</span><input id="gk-1" class="input mono" type="password" placeholder="AIza..." /></label>
        <label class="field"><span class="field-label">GEMINI_API_KEY_2</span><input id="gk-2" class="input mono" type="password" placeholder="AIza..." /></label>
        <label class="field"><span class="field-label">GEMINI_API_KEY_3</span><input id="gk-3" class="input mono" type="password" placeholder="AIza..." /></label>
        <label class="field"><span class="field-label">GEMINI_API_KEY_4</span><input id="gk-4" class="input mono" type="password" placeholder="AIza..." /></label>
      </div>
      <div class="field-grid-2" style="align-items:end">
        <label class="field"><span class="field-label">Gemini model</span><select id="gk-model" class="select mono">${modelOpts}</select></label>
        <label class="toolbar-check" style="padding-bottom:6px">
          <input id="gk-enable-llm" type="checkbox" ${state.useLlm ? "checked" : ""} />
          <span>Use Gemini for Proposer &amp; Critic agents</span>
        </label>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button type="button" class="btn btn-primary btn-sm" id="btn-gem-save">Save Keys &amp; Activate Round-Robin</button>
        <span style="font-size:11.5px;color:var(--on-surface-2)">Saving replaces stored slots with the non-empty keys above.</span>
      </div>
      <div id="gem-test-output"></div>
    </div>

    <div class="card">
      <h2 class="card-title">Deterministic Safety Guard</h2>
      <p style="margin:0;color:var(--on-surface-2);line-height:1.55">
        Each Proposer and Critic turn rotates strictly across <b>Key 1 → Key 2 → Key 3 → Key 4 → Key 1</b>.
        If a key hits rate limits (HTTP 429) or quota exhaustion, it is moved to cooldown/exhausted and the call
        immediately retries on the next healthy key. Every numeric token computed by <code>core/*.py</code> is
        verified before rendering so Gemini never alters engineering values.
      </p>
    </div>
  `;

  $("btn-gem-refresh").addEventListener("click", async () => {
    await refreshGeminiStatus();
    renderAiUsage();
  });
  $("btn-gem-reset").addEventListener("click", async () => {
    const res = await fetch("/api/gemini/reset", { method: "POST" });
    if (res.ok) {
      state.gemini = await res.json();
      updateToolbarInfo();
      renderAiUsage();
      showToast("All Gemini keys reset to active.");
    }
  });
  $("btn-gem-save").addEventListener("click", async () => {
    const keys = [$("gk-1").value, $("gk-2").value, $("gk-3").value, $("gk-4").value]
      .map((s) => s.trim())
      .filter(Boolean);
    if (!keys.length) return showToast("Paste at least one Gemini API key.");
    const res = await fetch("/api/gemini/keys", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ keys, model: $("gk-model").value }),
    });
    if (res.ok) {
      state.gemini = await res.json();
      state.useLlm = $("gk-enable-llm").checked;
      updateToolbarInfo();
      renderAiUsage();
      showToast(`Saved ${state.gemini.total_keys} Gemini key(s) for round-robin.`);
    } else {
      showToast("Failed to save keys.");
    }
  });
  $("btn-gem-test").addEventListener("click", async () => {
    const btn = $("btn-gem-test");
    btn.disabled = true;
    btn.textContent = "Testing…";
    try {
      const res = await fetch("/api/gemini/test", { method: "POST" });
      if (!res.ok) {
        const e = await res.json().catch(() => ({ detail: "Test failed" }));
        throw new Error(e.detail || "Test failed");
      }
      const data = await res.json();
      state.gemini = data.status;
      updateToolbarInfo();
      renderAiUsage();
      const summary = data.results
        .map((r) => `${r.label}: ${r.ok ? `OK (${r.latency_ms}ms)` : `FAIL (${r.error})`}`)
        .join(" · ");
      showToast(summary);
    } catch (err) {
      showToast(err.message);
    }
  });
}

function renderSettings() {
  $("settings-content").innerHTML = `
    <div class="card" style="max-width:560px;display:flex;flex-direction:column;gap:12px">
      <h2 class="card-title" style="margin:0">Simulation &amp; Workspace Settings</h2>
      <div class="field-grid-2">
        <label class="field">
          <span class="field-label">Random seed (reproducible demos)</span>
          <input id="set-seed" class="input mono" type="number" min="0" max="999999" value="${state.seed}" />
        </label>
        <label class="field">
          <span class="field-label">Judge survival threshold</span>
          <input id="set-surv" class="input mono" type="number" step="0.05" min="0.1" max="0.99" value="${state.survivalThreshold}" />
        </label>
      </div>
      <label class="toolbar-check">
        <input id="set-llm" type="checkbox" ${state.useLlm ? "checked" : ""} />
        <span>Enable optional LLM prose mode (OpenAI-compatible via <code>OPENAI_API_KEY</code>)</span>
      </label>
      <label class="toolbar-check">
        <input id="set-dark" type="checkbox" ${document.documentElement.classList.contains("dark") ? "checked" : ""} />
        <span>Dark theme</span>
      </label>
      <div>
        <button type="button" class="btn btn-primary btn-sm" id="btn-save-settings">Apply settings</button>
      </div>
    </div>
  `;
  $("btn-save-settings").addEventListener("click", () => {
    state.seed = Math.max(0, Math.round(Number($("set-seed").value) || 42));
    state.survivalThreshold = Math.min(0.99, Math.max(0.1, Number($("set-surv").value) || 0.8));
    state.useLlm = $("set-llm").checked;
    document.documentElement.classList.toggle("dark", $("set-dark").checked);
    updateToolbarInfo();
    showToast("Settings updated.");
  });
}

// --------------------------------------------------------------------------
// Boot & Event Wiring
// --------------------------------------------------------------------------
async function boot() {
  const res = await fetch("/api/init");
  const init = await res.json();
  state.init = init;
  state.materials = init.materials;
  state.rules = init.rules;
  state.presets = init.presets;
  state.seed = init.defaults.seed;
  state.survivalThreshold = init.defaults.survival_threshold;
  state.gemini = init.gemini || null;
  state.useLlm = Boolean(init.gemini?.configured);
  state.selectedNames = new Set(init.materials.map((m) => m.name));

  $("footer-disclaimer").textContent = init.disclaimer;

  const partSel = $("inp-part-type");
  partSel.innerHTML = Object.keys(init.presets)
    .map((k) => `<option value="${esc(k)}">${esc(k)}</option>`)
    .join("");
  const joinSel = $("inp-joined-to");
  joinSel.innerHTML = init.materials
    .map((m) => `<option value="${esc(m.name)}">${esc(m.name)}</option>`)
    .join("");

  applyPreset("Battery Tray");
  renderCandidates();
  updateWeightLabels();

  // Navigation buttons
  document.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", () => navigate(el.dataset.nav));
  });

  // Theme & collapse
  $("btn-theme").addEventListener("click", () => {
    document.documentElement.classList.toggle("dark");
  });
  $("btn-collapse").addEventListener("click", () => {
    $("sidebar").classList.toggle("collapsed");
  });
  $("btn-cycle-preset").addEventListener("click", () => {
    const keys = Object.keys(state.presets);
    const next = keys[(keys.indexOf($("inp-part-type").value) + 1) % keys.length];
    applyPreset(next);
    showToast(`Switched preset: ${next}`);
  });
  $("btn-help").addEventListener("click", () => navigate("database"));

  // Form bindings
  partSel.addEventListener("change", (e) => applyPreset(e.target.value));
  ["inp-length-mm", "inp-width-mm", "inp-stiffness", "inp-load-n", "inp-max-mass", "inp-max-cost", "inp-gal-a", "inp-gal-de0", "inp-joined-to"].forEach((id) => {
    $(id).addEventListener("input", updateDerivedPreviews);
  });
  ["slider-w-weight", "slider-w-cost", "slider-w-jr"].forEach((id) => {
    $(id).addEventListener("input", updateWeightLabels);
  });
  $("cand-filter").addEventListener("input", renderCandidates);
  $("global-search").addEventListener("input", (e) => {
    $("cand-filter").value = e.target.value;
    renderCandidates();
  });
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      $("global-search").focus();
    }
  });

  // CAD view & mode buttons
  $("cad-view-tabs").querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      state.cadView = b.dataset.cadView;
      $("cad-view-tabs").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
      renderCAD();
    });
  });
  $("cad-mode-tabs").querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      state.cadMode = b.dataset.cadMode;
      $("cad-mode-tabs").querySelectorAll("button").forEach((x) => x.classList.toggle("solid-active", x === b));
      renderCAD();
    });
  });
  $("cad-rotate").addEventListener("click", () => {
    state.cadRotate = (state.cadRotate + 15) % 360;
    renderCAD();
  });
  $("cad-zoom-in").addEventListener("click", () => {
    state.cadZoom = state.cadZoom >= 1.5 ? 1 : Number((state.cadZoom + 0.15).toFixed(2));
    renderCAD();
  });
  $("cad-reset").addEventListener("click", () => {
    state.cadZoom = 1;
    state.cadRotate = 0;
    renderCAD();
  });

  // Run buttons
  $("btn-run-top").addEventListener("click", triggerSimulation);
  $("btn-run-bottom").addEventListener("click", triggerSimulation);

  // Draft save & JSON import
  $("btn-save-draft").addEventListener("click", () => {
    localStorage.setItem("matduel_draft", JSON.stringify(buildRunPayload()));
    $("draft-status").textContent = "Draft saved";
    $("draft-status").className = "chip chip-primary";
    showToast("Draft saved locally.");
  });
  $("btn-import").addEventListener("click", () => $("import-file").click());
  $("import-file").addEventListener("change", async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const obj = JSON.parse(await f.text());
      if (obj.length_m) $("inp-length-mm").value = Math.round(obj.length_m * 1000);
      if (obj.width_m) $("inp-width-mm").value = Math.round(obj.width_m * 1000);
      if (obj.stiffness_n_per_m) $("inp-stiffness").value = obj.stiffness_n_per_m;
      if (obj.load_n !== undefined) $("inp-load-n").value = obj.load_n;
      if (obj.max_mass_kg) $("inp-max-mass").value = obj.max_mass_kg;
      if (obj.max_cost_inr) $("inp-max-cost").value = obj.max_cost_inr;
      if (obj.annual_volume) $("inp-volume").value = obj.annual_volume;
      updateDerivedPreviews();
      showToast(`Imported parameters from ${f.name}`);
    } catch {
      showToast("Invalid JSON parameter file.");
    }
    e.target.value = "";
  });

  // Custom Material Modal
  const closeModal = () => $("custom-modal").classList.remove("open");
  $("btn-open-custom").addEventListener("click", () => $("custom-modal").classList.add("open"));
  $("btn-close-custom").addEventListener("click", closeModal);
  $("btn-cancel-custom").addEventListener("click", closeModal);
  $("btn-save-custom").addEventListener("click", () => {
    const name = $("cm-name").value.trim();
    if (!name) return showToast("Enter a material name.");
    const custom = {
      name,
      density_kg_m3: Number($("cm-density").value) || 2700,
      E_GPa: Number($("cm-e").value) || 70,
      yield_MPa: Number($("cm-yield").value) || 250,
      yield_cov: 0.08,
      price_inr_per_kg: Number($("cm-price").value) || 300,
      scrap_fraction: 0.12,
      weld_knockdown: Math.min(1, Math.max(0.1, Number($("cm-wk").value) || 0.72)),
      weld_cov: 0.08,
      galvanic_potential_V: Number($("cm-gal").value) || -0.65,
      repair_cost_factor: Number($("cm-repair").value) || 1.5,
      p_damage: Math.min(1, Math.max(0, Number($("cm-pdmg").value) || 0.07)),
      source_note: "USER_CUSTOM - unverified input",
      is_placeholder: true,
      is_anisotropic: name.toLowerCase().includes("carbon") || name.toLowerCase().includes("cfrp"),
    };
    state.customMaterials.push(custom);
    state.selectedNames.add(name);
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    $("inp-joined-to").appendChild(opt);
    renderCandidates();
    $("cm-name").value = "";
    closeModal();
    showToast(`Added custom candidate: ${name}`);
  });
}

window.addEventListener("DOMContentLoaded", boot);
