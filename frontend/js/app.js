/* MachinIQ — 9-Page Industrial Predictive Maintenance SaaS Frontend */
const state = {
  page: "overview",
  selectedMachineId: null,
  machineSearch: "",
  alertFilter: "all",
  simRunning: false,
  machinesCache: [],
  liveTickerTimer: null,
  liveTickerPaused: false,
  liveTickerTemp: 62.4,
  liveTickerVib: 2.35,
  liveTickerLoad: 68.0,
  liveTickerUsingReal: false,
};

function stopLiveTicker() {
  if (state.liveTickerTimer) {
    clearInterval(state.liveTickerTimer);
    state.liveTickerTimer = null;
  }
}

function generateInitialSeries(count = 16, base = 62, spread = 2.6, decimals = 1) {
  const now = Date.now();
  const labels = [];
  const data = [];
  let val = base;
  for (let i = count - 1; i >= 0; i--) {
    const t = new Date(now - i * 2500);
    labels.push(t.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    val = Math.max(0.5, val + (Math.random() - 0.48) * spread);
    data.push(Number(val.toFixed(decimals)));
  }
  return { labels, data, last: data[data.length - 1] };
}

const PAGE_TITLES = {
  overview: "Overview Dashboard",
  monitoring: "Live Machine Monitoring",
  predictions: "AI Failure Prediction",
  machines: "Machine Management",
  maintenance: "Maintenance History",
  scheduling: "Inspection Scheduling",
  alerts: "Alerts & Notifications",
  reports: "Reports & Analytics",
  settings: "Settings",
};

const $ = (id) => document.getElementById(id);
const escapeHtml = (s) =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const fmtTime = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
};

const fmtDateTime = (iso) => {
  if (!iso) return "—";
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
};

const sourceBadge = (src) => {
  if (!src) return `<span class="badge badge-neutral">NO DATA</span>`;
  return src === "physical_iot"
    ? `<span class="badge badge-physical_iot"><span class="dot"></span>LIVE IOT</span>`
    : `<span class="badge badge-simulated">SIMULATED</span>`;
};

const riskBadge = (risk) => {
  const r = risk || "unknown";
  if (r === "critical") return `<span class="badge badge-critical"><span class="dot dot-pulse"></span>Critical</span>`;
  if (r === "attention") return `<span class="badge badge-attention"><span class="dot"></span>Attention</span>`;
  if (r === "healthy") return `<span class="badge badge-healthy"><span class="dot"></span>Healthy</span>`;
  return `<span class="badge badge-neutral">Pending</span>`;
};

const probColor = (prob) => (prob >= 0.7 ? "var(--critical)" : prob >= 0.35 ? "var(--warning)" : "var(--healthy)");

function toast(msg, isError = false) {
  const el = document.createElement("div");
  el.className = "toast";
  if (isError) el.style.borderColor = "var(--critical)";
  el.textContent = msg;
  $("toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function openModal(title, html) {
  $("modal-title").textContent = title;
  $("modal-body").innerHTML = html;
  $("modal-backdrop").classList.add("open");
}

function closeModal() {
  $("modal-backdrop").classList.remove("open");
}

function setLoading() {
  $("page-content").innerHTML = `
    <div class="card">
      <div class="skeleton" style="width:35%;margin-bottom:12px;"></div>
      <div class="skeleton" style="width:100%;height:140px;"></div>
    </div>`;
}

function showError(err) {
  $("page-content").innerHTML = `
    <div class="error-banner" style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
      <span>${escapeHtml(err.message || err)}</span>
      <button class="btn btn-secondary btn-sm" onclick="navigate(state.page)">Retry</button>
    </div>`;
}

/* ---------- 1. Overview Dashboard ---------- */
async function renderOverview() {
  const summary = await API.get("/api/v1/dashboard/summary");
  const { kpis, machine_overview, recent_alerts, recent_maintenance } = summary;
  state.machinesCache = machine_overview;

  updateAlertBadge(kpis.open_alerts);

  $("page-content").innerHTML = `
    <section class="hero-banner">
      <div>
        <div class="hero-eyebrow">Smart Industrial Predictive Maintenance</div>
        <h2 class="hero-title">Predict Machine Failure. <span>Prevent Downtime.</span></h2>
        <p class="hero-copy">
          Monitor real-time <span class="mono">physical_iot</span> sensor streams, run live AI4I 2020 Random Forest
          risk checks, and auto-schedule conflict-free technician inspections from one control room.
        </p>
      </div>
      <div class="hero-actions">
        <a href="#predictions" class="btn btn-primary">Test Machine Condition</a>
        <a href="#monitoring" class="btn btn-secondary">Live Monitoring</a>
      </div>
    </section>

    <section class="grid grid-4">
      <div class="card kpi-card" style="--kpi-accent:var(--accent)">
        <div class="kpi-label">Total Machines Monitored</div>
        <div class="kpi-value">${kpis.total_machines}</div>
        <div class="kpi-meta">${kpis.scheduled_inspections} scheduled inspection(s)</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--healthy)">
        <div class="kpi-label">Healthy Machines</div>
        <div class="kpi-value" style="color:var(--healthy)">${kpis.healthy_machines}</div>
        <div class="kpi-meta">Operating within normal range</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--warning)">
        <div class="kpi-label">Requires Attention</div>
        <div class="kpi-value" style="color:var(--warning)">${kpis.attention_machines}</div>
        <div class="kpi-meta">Elevated wear or sensor drift</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--critical)">
        <div class="kpi-label">Critical-Risk Machines</div>
        <div class="kpi-value" style="color:var(--critical)">${kpis.critical_machines}</div>
        <div class="kpi-meta">${kpis.open_alerts} open alert(s)</div>
      </div>
    </section>

    <section class="card" style="padding:12px 18px;">
      <div class="toolbar" style="margin-bottom:0;">
        <div class="toolbar-group" style="font-size:12.5px;">
          <span class="badge badge-healthy" id="ov-stream-badge"><span class="dot dot-pulse"></span> Live Stream Active</span>
          <span class="badge badge-simulated" id="ov-source-badge">SYNTHETIC PREVIEW</span>
          <span style="color:var(--text-muted);" id="ov-last-updated">Updating every 2.5s</span>
        </div>
        <div class="toolbar-group">
          <button class="btn btn-secondary btn-sm" id="ov-pause-btn">Pause Feed</button>
          <a href="#predictions" class="btn btn-secondary btn-sm">Run ML Check</a>
          <a href="#scheduling" class="btn btn-primary btn-sm">Auto-Schedule</a>
        </div>
      </div>
    </section>

    <section class="grid grid-3">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Live Temperature Trend (°C)</h3>
            <p class="card-subtitle">Warning limit: <span class="mono">75.0°C</span> · Latest: <strong class="mono" id="ov-temp-now">—</strong></p>
          </div>
          <span class="badge badge-simulated" id="ov-temp-tag">SIMULATED</span>
        </div>
        <div class="chart-box"><canvas id="overview-temp-chart"></canvas></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Live Vibration Trend (mm/s)</h3>
            <p class="card-subtitle">Warning limit: <span class="mono">4.5 mm/s</span> · Latest: <strong class="mono" id="ov-vib-now">—</strong></p>
          </div>
          <span class="badge badge-simulated" id="ov-vib-tag">SIMULATED</span>
        </div>
        <div class="chart-box"><canvas id="overview-vib-chart"></canvas></div>
      </div>
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Fleet Health Distribution</h3>
            <p class="card-subtitle">${kpis.total_machines} monitored asset(s)</p>
          </div>
          <span class="badge badge-accent">ML TIERS</span>
        </div>
        <div class="chart-box"><canvas id="overview-health-doughnut"></canvas></div>
      </div>
    </section>

    <section class="grid grid-7-5">
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Machine Health Overview</h3>
          <a href="#machines" class="btn btn-secondary btn-sm">Manage</a>
        </div>
        ${machine_overview.length === 0
      ? `<div class="empty-state"><strong>No machines registered yet</strong>Add your first workshop machine in Machine Management to begin live monitoring.</div>`
      : `<div class="table-wrap"><table>
                <thead><tr><th>Machine</th><th>Health</th><th>Failure Risk</th><th>Temp</th><th>Vib</th><th>Source</th></tr></thead>
                <tbody>
                  ${machine_overview
        .map((m) => {
          const pct = m.failure_probability != null ? Math.round(m.failure_probability * 100) : null;
          return `<tr>
                        <td><strong>${escapeHtml(m.machine_code)}</strong><div style="font-size:12px;color:var(--text-muted)">${escapeHtml(m.name)}</div></td>
                        <td>${riskBadge(m.risk_level)}</td>
                        <td class="mono">${pct !== null ? `${pct}%` : "—"}</td>
                        <td class="mono">${m.temperature_c != null ? `${m.temperature_c}°C` : "—"}</td>
                        <td class="mono">${m.vibration_mm_s != null ? `${m.vibration_mm_s}` : "—"}</td>
                        <td>${sourceBadge(m.data_source)}</td>
                      </tr>`;
        })
        .join("")}
                </tbody>
              </table></div>`
    }
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Recent Alerts &amp; Activity</h3>
          <a href="#alerts" class="btn btn-secondary btn-sm">View All</a>
        </div>
        <div class="feed-list">
          ${recent_alerts.length === 0 && recent_maintenance.length === 0
      ? `<div class="empty-state"><strong>All quiet</strong>No recent alerts or maintenance activities logged.</div>`
      : [
        ...recent_alerts.slice(0, 4).map(
          (a) => `<div class="feed-item">
                      <div>
                        <div style="font-weight:600;font-size:13px">${escapeHtml(a.title)}</div>
                        <div style="font-size:11.5px;color:var(--text-muted)">${fmtDateTime(a.created_at)} · ${escapeHtml(a.status)}</div>
                      </div>
                      <span class="badge badge-${escapeHtml(a.severity)}">${escapeHtml(a.severity)}</span>
                    </div>`
        ),
        ...recent_maintenance.slice(0, 3).map(
          (h) => `<div class="feed-item">
                      <div>
                        <div style="font-weight:600;font-size:13px">Maintenance: ${escapeHtml(h.fault_type)}</div>
                        <div style="font-size:11.5px;color:var(--text-muted)">${fmtDateTime(h.performed_at)} · ${h.downtime_hours}h downtime</div>
                      </div>
                      <span class="badge badge-healthy">Logged</span>
                    </div>`
        ),
      ].join("")
    }
        </div>
      </div>
    </section>
    <section class="workflow-strip">
      <div class="workflow-step"><span class="workflow-num">01</span><div><strong>Collect Telemetry</strong><span>Live IoT &amp; tagged synthetic streams</span></div></div>
      <div class="workflow-step"><span class="workflow-num">02</span><div><strong>ML Risk Analysis</strong><span>Trained Random Forest (Azure PdM)</span></div></div>
      <div class="workflow-step"><span class="workflow-num">03</span><div><strong>Alert &amp; Triage</strong><span>Live WebSocket warning notifications</span></div></div>
      <div class="workflow-step"><span class="workflow-num">04</span><div><strong>Plan Maintenance</strong><span>Conflict-free technician scheduling</span></div></div>
    </section>
  `;

  // Seed Overview charts with live-updating synthetic telemetry (auto-switches to real stream when WebSocket data arrives)
  stopLiveTicker();
  state.liveTickerUsingReal = false;
  const c = ChartHelpers.colors();
  const tempSeed = generateInitialSeries(16, 62.5, 2.8, 1);
  const vibSeed = generateInitialSeries(16, 2.4, 0.35, 2);
  state.liveTickerTemp = tempSeed.last;
  state.liveTickerVib = vibSeed.last;

  ChartHelpers.createLineChart("overview-temp-chart", "Temperature", c.red, tempSeed.labels, tempSeed.data, "°C");
  ChartHelpers.createLineChart("overview-vib-chart", "Vibration", c.blue, vibSeed.labels, vibSeed.data, "mm/s");
  if ($("ov-temp-now")) $("ov-temp-now").textContent = `${tempSeed.last}°C`;
  if ($("ov-vib-now")) $("ov-vib-now").textContent = `${vibSeed.last} mm/s`;

  const hVal = kpis.healthy_machines || 0;
  const aVal = kpis.attention_machines || 0;
  const cVal = kpis.critical_machines || 0;
  ChartHelpers.createDoughnutChart(
    "overview-health-doughnut",
    ["Healthy", "Attention", "Critical"],
    hVal + aVal + cVal > 0 ? [hVal, aVal, cVal] : [1, 0, 0],
    [c.green, c.amber, c.red]
  );

  // If real DB readings exist for the first machine, hydrate them immediately
  if (machine_overview.length > 0) {
    API.get(`/api/v1/machines/${machine_overview[0].id}/readings?limit=16`)
      .then((readings) => {
        if (state.page !== "overview" || !readings || readings.length === 0) return;
        readings.reverse();
        const labels = readings.map((r) => fmtTime(r.recorded_at));
        const temps = readings.map((r) => r.temperature_c);
        const vibs = readings.map((r) => r.vibration_mm_s);
        const lastSrc = readings[readings.length - 1].data_source;
        state.liveTickerUsingReal = lastSrc === "physical_iot";
        ChartHelpers.createLineChart("overview-temp-chart", "Temperature", c.red, labels, temps, "°C");
        ChartHelpers.createLineChart("overview-vib-chart", "Vibration", c.blue, labels, vibs, "mm/s");
        if ($("ov-temp-now")) $("ov-temp-now").textContent = `${temps[temps.length - 1]}°C`;
        if ($("ov-vib-now")) $("ov-vib-now").textContent = `${vibs[vibs.length - 1]} mm/s`;
        const srcText = lastSrc === "physical_iot" ? "LIVE IOT" : "SIMULATED";
        const srcClass = lastSrc === "physical_iot" ? "badge badge-physical_iot" : "badge badge-simulated";
        if ($("ov-source-badge")) { $("ov-source-badge").textContent = srcText; $("ov-source-badge").className = srcClass; }
        if ($("ov-temp-tag")) { $("ov-temp-tag").textContent = srcText; $("ov-temp-tag").className = srcClass; }
        if ($("ov-vib-tag")) { $("ov-vib-tag").textContent = srcText; $("ov-vib-tag").className = srcClass; }
      })
      .catch(() => {});
  }

  // Pause / Resume live synthetic feed button
  const pauseBtn = $("ov-pause-btn");
  if (pauseBtn) {
    pauseBtn.textContent = state.liveTickerPaused ? "Resume Feed" : "Pause Feed";
    pauseBtn.onclick = () => {
      state.liveTickerPaused = !state.liveTickerPaused;
      pauseBtn.textContent = state.liveTickerPaused ? "Resume Feed" : "Pause Feed";
      const sb = $("ov-stream-badge");
      if (sb) {
        sb.className = state.liveTickerPaused ? "badge badge-attention" : "badge badge-healthy";
        sb.innerHTML = state.liveTickerPaused
          ? `<span class="dot"></span> Feed Paused`
          : `<span class="dot dot-pulse"></span> Live Stream Active`;
      }
    };
  }

  // Live synthetic ticker (clearly labeled SIMULATED; yields automatically if physical_iot arrives)
  state.liveTickerTimer = setInterval(() => {
    if (state.page !== "overview" || state.liveTickerPaused || state.liveTickerUsingReal) return;
    state.liveTickerTemp = Number(
      Math.max(48, Math.min(92, state.liveTickerTemp + (Math.random() - 0.48) * 2.4)).toFixed(1)
    );
    state.liveTickerVib = Number(
      Math.max(0.8, Math.min(7.8, state.liveTickerVib + (Math.random() - 0.49) * 0.34)).toFixed(2)
    );
    const label = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    ChartHelpers.pushPoint("overview-temp-chart", label, state.liveTickerTemp, 20);
    ChartHelpers.pushPoint("overview-vib-chart", label, state.liveTickerVib, 20);
    if ($("ov-temp-now")) $("ov-temp-now").textContent = `${state.liveTickerTemp}°C`;
    if ($("ov-vib-now")) $("ov-vib-now").textContent = `${state.liveTickerVib} mm/s`;
    if ($("ov-last-updated")) $("ov-last-updated").textContent = `Last update: ${label}`;
  }, 2500);
}

/* ---------- 2. Live Machine Monitoring ---------- */
async function renderMonitoring() {
  const machines = await API.get("/api/v1/machines");
  state.machinesCache = machines;
  if (!machines.length) {
    $("page-content").innerHTML = `<div class="card"><div class="empty-state"><strong>No machines to monitor</strong>Add a machine on the Machine Management page first.</div></div>`;
    return;
  }
  if (!state.selectedMachineId || !machines.some((m) => m.id === state.selectedMachineId)) {
    state.selectedMachineId = machines[0].id;
  }

  const readings = await API.get(
    `/api/v1/machines/${state.selectedMachineId}/readings?limit=25`
  );
  const latest = readings[0] || null;
  const chron = [...readings].reverse();

  $("page-content").innerHTML = `
    <div class="card">
      <div class="toolbar" style="margin-bottom:0">
        <div class="toolbar-group">
          <label class="form-label">Machine</label>
          <select class="select" id="mon-machine-select">
            ${machines.map((m) => `<option value="${m.id}" ${m.id === state.selectedMachineId ? "selected" : ""}>${escapeHtml(m.machine_code)} — ${escapeHtml(m.name)}</option>`).join("")}
          </select>
          ${sourceBadge(latest?.data_source)}
        </div>
        <div class="toolbar-group" style="font-size:12px;color:var(--text-muted)">
          Accepting live <span class="mono">physical_iot</span> &amp; tagged <span class="mono">simulated</span> telemetry
        </div>
      </div>
    </div>

    <section class="grid grid-4">
      <div class="card kpi-card" style="--kpi-accent:var(--critical)">
        <div class="kpi-label">Temperature</div>
        <div class="kpi-value" id="mon-temp-val">${latest ? `${latest.temperature_c}°C` : "—"}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--accent)">
        <div class="kpi-label">Vibration</div>
        <div class="kpi-value" id="mon-vib-val">${latest ? `${latest.vibration_mm_s}` : "—"}</div>
        <div class="kpi-meta">mm/s RMS</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--warning)">
        <div class="kpi-label">Load</div>
        <div class="kpi-value" id="mon-load-val">${latest ? `${latest.load_percent}%` : "—"}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--healthy)">
        <div class="kpi-label">Operating Hours</div>
        <div class="kpi-value" id="mon-hours-val">${latest ? `${latest.operating_hours}` : "—"}</div>
        <div class="kpi-meta">Cumulative hours</div>
      </div>
    </section>

    <section class="grid grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Temperature Trend (°C)</h3></div>
        <div class="chart-box"><canvas id="mon-temp-chart"></canvas></div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Vibration Trend (mm/s)</h3></div>
        <div class="chart-box"><canvas id="mon-vib-chart"></canvas></div>
      </div>
    </section>
  `;

  $("mon-machine-select").onchange = (e) => {
    state.selectedMachineId = Number(e.target.value);
    renderMonitoring();
  };

  const c = ChartHelpers.colors();
  const labels = chron.map((r) => fmtTime(r.recorded_at));
  ChartHelpers.createLineChart("mon-temp-chart", "Temp", c.red, labels, chron.map((r) => r.temperature_c), "°C");
  ChartHelpers.createLineChart("mon-vib-chart", "Vibration", c.blue, labels, chron.map((r) => r.vibration_mm_s), "mm/s");
}

/* ---------- 3. AI Failure Prediction ---------- */
async function renderPredictions() {
  const [preds, metrics, machines] = await Promise.all([
    API.get("/api/v1/predictions/latest?data_source=physical_iot"),
    API.get("/api/v1/predictions/metrics").catch(() => null),
    API.get("/api/v1/machines"),
  ]);
  const mMap = Object.fromEntries(machines.map((m) => [m.id, m]));
  const selectedModel = metrics?.models?.[metrics.selected_model];
  const cm = selectedModel?.confusion_matrix || [[0, 0], [0, 0]];

  $("page-content").innerHTML = `
    <section class="grid grid-7-5" style="margin-bottom:4px;">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Test a Machine (Live ML Inference)</h3>
            <p class="card-subtitle">Enter operating values to query the real trained Random Forest model without saving to live sensor tables</p>
          </div>
          <span class="badge badge-accent">Real ML Model</span>
        </div>
        <form id="ml-test-form" class="form-grid">
          <div class="form-field full">
            <label class="form-label">Machine Name / Label</label>
            <input class="input" name="machine_label" value="CNC Lathe 01" maxlength="80" required />
          </div>
          <div class="form-field">
            <label class="form-label">Temperature (°C)</label>
            <input class="input" type="number" step="0.1" min="-20" max="250" name="temperature_c" value="68" required />
          </div>
          <div class="form-field">
            <label class="form-label">Vibration (mm/s)</label>
            <input class="input" type="number" step="0.1" min="0" max="100" name="vibration_mm_s" value="2.4" required />
          </div>
          <div class="form-field">
            <label class="form-label">Load (%)</label>
            <input class="input" type="number" step="0.1" min="0" max="150" name="load_percent" value="65" required />
          </div>
          <div class="form-field">
            <label class="form-label">Hours Since Maintenance</label>
            <input class="input" type="number" step="1" min="0" name="hours_since_maintenance" value="120" required />
          </div>
          <div class="form-field full">
            <button type="submit" class="btn btn-primary" style="width:100%;">Check Machine Condition</button>
          </div>
        </form>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">ML Risk Result</h3>
          <span class="badge badge-neutral" id="ml-test-model-ver">Pending</span>
        </div>
        <div class="risk-ring-wrap">
          <div style="font-weight:600;font-size:15px;" id="ml-test-machine">CNC Lathe 01</div>
          <div class="risk-ring" id="ml-risk-ring" style="--pct:0;--ring-color:var(--healthy);">
            <div class="risk-ring-inner">
              <strong id="ml-risk-score">—</strong>
              <span>failure risk</span>
            </div>
          </div>
          <div id="ml-risk-badge">${riskBadge("unknown")}</div>
          <p id="ml-risk-msg" style="font-size:12.5px;color:var(--text-secondary);margin:10px 0 0;max-width:340px;">
            Submit machine values to compute real failure probability using <code>pipeline.predict_proba()</code>.
          </p>
          <div class="result-meta" id="ml-result-meta">
            <span>Factor: <b id="ml-risk-factor">—</b></span>
          </div>
        </div>
      </div>
    </section>

    <section class="grid grid-7-5">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Real ML Failure Risk Ranking</h3>
            <p class="card-subtitle">Computed directly by trained Scikit-learn Pipeline.predict_proba()</p>
          </div>
        </div>
        ${preds.length === 0
      ? `<div class="empty-state"><strong>No predictions yet</strong>Start the simulator or ingest sensor readings to generate real ML predictions.</div>`
      : `<div class="table-wrap"><table>
                <thead><tr><th>Machine</th><th>Risk Probability</th><th>Level</th><th>Predicted Factor</th><th>Source</th><th>Action</th></tr></thead>
                <tbody>
                  ${preds
        .map((p) => {
          const pct = Math.round(p.failure_probability * 100);
          const m = mMap[p.machine_id];
          return `<tr>
                        <td><strong>${escapeHtml(m ? m.machine_code : `#${p.machine_id}`)}</strong></td>
                        <td>
                          <div class="prob-bar-wrap">
                            <div class="prob-bar"><div class="prob-fill" style="width:${pct}%;background:${probColor(p.failure_probability)}"></div></div>
                            <span class="mono">${pct}%</span>
                          </div>
                        </td>
                        <td>${riskBadge(p.risk_level)}</td>
                        <td>${escapeHtml(p.predicted_fault_type)}</td>
                        <td>${sourceBadge(p.data_source)}</td>
                        <td><button class="btn btn-secondary btn-sm" onclick="runPredNow(${p.machine_id})">Re-run</button></td>
                      </tr>`;
        })
        .join("")}
                </tbody>
              </table></div>`
    }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Model Evaluation (AI4I 2020 Benchmark)</h3>
            <p class="card-subtitle">${metrics ? escapeHtml(metrics.validation_strategy) : "Model metrics unavailable"}</p>
          </div>
          ${metrics ? `<span class="badge badge-accent">${escapeHtml(metrics.model_version)}</span>` : ""}
        </div>
        ${selectedModel
      ? `<div class="grid grid-2" style="gap:10px;margin-bottom:14px">
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">RECALL</span><span class="mono" style="color:var(--healthy)">${(selectedModel.recall * 100).toFixed(1)}%</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">PRECISION</span><span class="mono">${(selectedModel.precision * 100).toFixed(1)}%</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">ROC-AUC</span><span class="mono" style="color:var(--accent)">${selectedModel.roc_auc}</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">PR-AUC</span><span class="mono">${selectedModel.pr_auc}</span></div>
              </div>
              <div style="font-size:12px;font-weight:600;color:var(--text-secondary)">Confusion Matrix (Test Split: ${metrics.test_rows} rows)</div>
              <div class="cm-grid">
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">True Neg</span><span class="mono">${cm[0][0]}</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">False Pos</span><span class="mono" style="color:var(--warning)">${cm[0][1]}</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">False Neg</span><span class="mono" style="color:var(--critical)">${cm[1][0]}</span></div>
                <div class="cm-cell"><span style="font-size:11px;color:var(--text-muted)">True Pos</span><span class="mono" style="color:var(--healthy)">${cm[1][1]}</span></div>
              </div>
              <div style="margin-top:12px;font-size:11.5px;color:var(--text-muted)">
                <strong>Training Source:</strong> <code>${escapeHtml(metrics.training_data_source)}</code> (separate from live simulator/IoT streams).
              </div>`
      : `<div class="empty-state"><strong>Metrics not loaded</strong>Run <code>python -m backend.ml.train</code> to generate real metrics.</div>`
    }
      </div>
    </section>
  `;

  const testForm = $("ml-test-form");
  if (testForm) {
    testForm.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(testForm);
      try {
        const res = await API.post("/api/v1/predictions/test", {
          machine_label: fd.get("machine_label"),
          temperature_c: Number(fd.get("temperature_c")),
          vibration_mm_s: Number(fd.get("vibration_mm_s")),
          load_percent: Number(fd.get("load_percent")),
          hours_since_maintenance: Number(fd.get("hours_since_maintenance")),
        });
        const pct = Math.round(res.failure_probability * 100);
        const color = probColor(res.failure_probability);
        const ring = $("ml-risk-ring");
        ring.style.setProperty("--pct", pct);
        ring.style.setProperty("--ring-color", color);
        $("ml-risk-score").textContent = `${pct}%`;
        $("ml-risk-score").style.color = color;
        $("ml-test-machine").textContent = res.machine_label;
        $("ml-risk-badge").innerHTML = riskBadge(res.risk_level);
        $("ml-risk-msg").textContent = res.recommendation;
        $("ml-risk-factor").textContent = res.predicted_fault_type;
        $("ml-test-model-ver").textContent = res.model_version;
      } catch (err) {
        toast(err.message, true);
      }
    };
  }
}

window.runPredNow = async (machineId) => {
  try {
    await API.post(`/api/v1/predictions/run/${machineId}`);
    toast(`ML prediction updated for machine #${machineId}`);
    renderPredictions();
  } catch (err) {
    toast(err.message, true);
  }
};

/* ---------- 4. Machine Management ---------- */
async function renderMachines() {
  const [machines, latestReadings, latestPreds] = await Promise.all([
    API.get(`/api/v1/machines?include_retired=true&search=${encodeURIComponent(state.machineSearch)}`),
    API.get("/api/v1/sensors/latest").catch(() => []),
    API.get("/api/v1/predictions/latest").catch(() => []),
  ]);
  state.machinesCache = machines;
  const rMap = Object.fromEntries((latestReadings || []).map((r) => [r.machine_id, r]));
  const pMap = Object.fromEntries((latestPreds || []).map((p) => [p.machine_id, p]));

  const activeCount = machines.filter((m) => m.status !== "retired").length;
  const withReadings = machines.filter((m) => rMap[m.id]).length;
  const totalMaint = machines.reduce((s, m) => s + Number(m.maintenance_count || 0), 0);

  $("page-content").innerHTML = `
    <section class="grid grid-4" style="margin-bottom:4px;">
      <div class="card kpi-card" style="--kpi-accent:var(--accent)">
        <div class="kpi-label">Total Assets</div>
        <div class="kpi-value">${machines.length}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--healthy)">
        <div class="kpi-label">Active Machines</div>
        <div class="kpi-value" style="color:var(--healthy)">${activeCount}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--sim-badge)">
        <div class="kpi-label">With Sensor Data</div>
        <div class="kpi-value">${withReadings}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--warning)">
        <div class="kpi-label">Total Maint. Events</div>
        <div class="kpi-value">${totalMaint}</div>
      </div>
    </section>

    <div class="card">
      <div class="toolbar">
        <div class="toolbar-group">
          <input class="input" id="machine-search-input" placeholder="Search code, name, type..." value="${escapeHtml(state.machineSearch)}" />
          <button class="btn btn-secondary btn-sm" id="machine-search-btn">Search</button>
        </div>
        <div class="toolbar-group">
          <button class="btn btn-secondary btn-sm" id="seed-fleet-btn">+ Seed Demo Fleet</button>
          <button class="btn btn-secondary btn-sm" id="quick-reading-btn">+ Add Real-Time Reading</button>
          <button class="btn btn-primary btn-sm" id="add-machine-btn">+ Add Machine</button>
        </div>
      </div>
      ${machines.length === 0
      ? `<div class="empty-state"><strong>No machines found</strong>Click "+ Add Machine" or "+ Seed Demo Fleet" to register workshop assets.</div>`
      : `<div class="table-wrap"><table>
              <thead><tr><th>Code</th><th>Machine</th><th>Location</th><th>Hours</th><th>Since Maint.</th><th>Latest Sensor</th><th>ML Risk</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                ${machines
        .map((m) => {
          const r = rMap[m.id];
          const p = pMap[m.id];
          const sensorCell = r
            ? `<span class="mono">${r.temperature_c}°C · ${r.vibration_mm_s}</span> ${sourceBadge(r.data_source)}`
            : `<span style="color:var(--text-muted);font-size:12px;">No reading</span>`;
          const riskCell = p
            ? `${riskBadge(p.risk_level)} <span class="mono" style="font-size:12px;">${Math.round(p.failure_probability * 100)}%</span>`
            : `<span style="color:var(--text-muted);font-size:12px;">Pending</span>`;
          return `<tr>
                      <td class="mono"><strong>${escapeHtml(m.machine_code)}</strong></td>
                      <td><strong>${escapeHtml(m.name)}</strong><div style="font-size:11.5px;color:var(--text-muted)">${escapeHtml(m.machine_type)} · ${m.maintenance_count} maint.</div></td>
                      <td>${escapeHtml(m.location)}</td>
                      <td class="mono">${m.total_operating_hours}h</td>
                      <td class="mono">${m.hours_since_last_maintenance}h</td>
                      <td>${sensorCell}</td>
                      <td>${riskCell}</td>
                      <td><span class="badge ${m.status === "retired" ? "badge-neutral" : "badge-healthy"}">${escapeHtml(m.status)}</span></td>
                      <td style="white-space:nowrap;">
                        <button class="btn btn-secondary btn-sm" onclick="viewMachineDetails(${m.id})">Details</button>
                        ${m.status !== "retired" ? `<button class="btn btn-secondary btn-sm" onclick="openEditMachineModal(${m.id})">Edit</button> <button class="btn btn-primary btn-sm" onclick="openAddReadingModal(${m.id})">+ Data</button> <button class="btn btn-danger btn-sm" onclick="retireMachine(${m.id})">Retire</button>` : ""}
                      </td>
                    </tr>`;
        })
        .join("")}
              </tbody>
            </table></div>`
    }
    </div>
  `;

  $("machine-search-btn").onclick = () => {
    state.machineSearch = $("machine-search-input").value;
    renderMachines();
  };
  $("quick-reading-btn").onclick = () => {
    const active = machines.filter((m) => m.status !== "retired");
    if (!active.length) {
      toast("Add a machine first before logging readings.", true);
      return;
    }
    window.openAddReadingModal(active[0].id);
  };
  $("seed-fleet-btn").onclick = async () => {
    const sampleFleet = [
      { machine_code: "CNC-101", name: "CNC Turning Lathe #1", machine_type: "CNC Lathe", location: "Bay A", total_operating_hours: 420.5 },
      { machine_code: "PRESS-202", name: "Hydraulic Press #2", machine_type: "Hydraulic Press", location: "Bay B", total_operating_hours: 685.0 },
      { machine_code: "MILL-303", name: "Vertical Milling Unit", machine_type: "Milling Machine", location: "Bay A", total_operating_hours: 312.2 },
      { machine_code: "COMP-404", name: "Rotary Air Compressor", machine_type: "Air Compressor", location: "Utility Room", total_operating_hours: 940.0 },
    ];
    let added = 0;
    for (const m of sampleFleet) {
      try {
        await API.post("/api/v1/machines", m);
        added += 1;
      } catch (_) {}
    }
    toast(added > 0 ? `Added ${added} workshop machine(s)` : "Demo fleet machines already exist");
    renderMachines();
  };
  $("add-machine-btn").onclick = () => {
    openModal(
      "Register New Machine",
      `<form id="new-machine-form" class="form-grid">
        <div class="form-field"><label class="form-label">Machine Code</label><input class="input" name="machine_code" placeholder="CNC-001" required /></div>
        <div class="form-field"><label class="form-label">Name</label><input class="input" name="name" placeholder="CNC Lathe #1" required /></div>
        <div class="form-field"><label class="form-label">Machine Type</label><input class="input" name="machine_type" placeholder="CNC Lathe" required /></div>
        <div class="form-field"><label class="form-label">Location</label><input class="input" name="location" value="Main Workshop" required /></div>
        <div class="form-field full"><label class="form-label">Initial Operating Hours</label><input class="input" type="number" step="0.1" min="0" name="total_operating_hours" value="0" required /></div>
        <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
          <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Machine</button>
        </div>
      </form>`
    );
    const form = $("new-machine-form");
    if (form) {
      form.onsubmit = async (e) => {
        e.preventDefault();
        const fd = new FormData(form);
        try {
          await API.post("/api/v1/machines", {
            machine_code: fd.get("machine_code"),
            name: fd.get("name"),
            machine_type: fd.get("machine_type"),
            location: fd.get("location"),
            total_operating_hours: Number(fd.get("total_operating_hours")),
          });
          closeModal();
          toast("Machine registered successfully");
          renderMachines();
        } catch (err) {
          toast(err.message, true);
        }
      };
    }
  };
}

window.viewMachineDetails = async (id) => {
  const m = state.machinesCache.find((x) => x.id === id);
  if (!m) return;
  try {
    const [readings, preds] = await Promise.all([
      API.get(`/api/v1/machines/${id}/readings?limit=5`).catch(() => []),
      API.get(`/api/v1/predictions?machine_id=${id}&limit=1`).catch(() => []),
    ]);
    const latest = readings[0] || null;
    const pred = preds[0] || null;
    openModal(
      `${m.machine_code} — Machine Details`,
      `<div class="grid grid-2" style="gap:10px;margin-bottom:14px;">
        <div class="cm-cell" style="text-align:left;"><span style="font-size:11px;color:var(--text-muted)">Name</span><strong>${escapeHtml(m.name)}</strong></div>
        <div class="cm-cell" style="text-align:left;"><span style="font-size:11px;color:var(--text-muted)">Type / Location</span><strong>${escapeHtml(m.machine_type)} · ${escapeHtml(m.location)}</strong></div>
        <div class="cm-cell" style="text-align:left;"><span style="font-size:11px;color:var(--text-muted)">Operating Hours</span><span class="mono" style="font-size:16px;">${m.total_operating_hours} h</span></div>
        <div class="cm-cell" style="text-align:left;"><span style="font-size:11px;color:var(--text-muted)">Since Last Maint.</span><span class="mono" style="font-size:16px;">${m.hours_since_last_maintenance} h (${m.maintenance_count} logs)</span></div>
      </div>
      <div style="font-size:12px;font-weight:600;color:var(--text-secondary);margin-bottom:6px;">Latest Telemetry &amp; ML Forecast</div>
      <div class="feed-item" style="margin-bottom:12px;">
        <div>
          ${latest ? `<div class="mono">T=${latest.temperature_c}°C · V=${latest.vibration_mm_s} mm/s · Load=${latest.load_percent}%</div><div style="font-size:11.5px;color:var(--text-muted)">${fmtDateTime(latest.recorded_at)}</div>` : `<span style="color:var(--text-muted)">No readings logged yet.</span>`}
        </div>
        ${latest ? sourceBadge(latest.data_source) : ""}
      </div>
      <div class="feed-item" style="margin-bottom:14px;">
        <div>
          ${pred ? `<strong>${escapeHtml(pred.predicted_fault_type)}</strong><div style="font-size:11.5px;color:var(--text-muted)">Model: ${escapeHtml(pred.model_version)} · ${Math.round(pred.failure_probability * 100)}% risk</div>` : `<span style="color:var(--text-muted)">No prediction yet.</span>`}
        </div>
        ${pred ? riskBadge(pred.risk_level) : ""}
      </div>
      <div style="display:flex;justify-content:flex-end;gap:8px;">
        <button class="btn btn-secondary btn-sm" onclick="closeModal()">Close</button>
        ${m.status !== "retired" ? `<button class="btn btn-primary btn-sm" onclick="openAddReadingModal(${m.id})">+ Add Real-Time Reading</button>` : ""}
      </div>`
    );
  } catch (err) {
    toast(err.message, true);
  }
};

window.openAddReadingModal = (machineId) => {
  const active = state.machinesCache.filter((m) => m.status !== "retired");
  const selected = active.find((m) => m.id === machineId) || active[0];
  if (!selected) return;

  openModal(
    "Add Real-Time Sensor Reading",
    `<form id="add-reading-form" class="form-grid">
      <div class="form-field full">
        <label class="form-label">Machine</label>
        <select class="select" name="machine_id" required>
          ${active.map((m) => `<option value="${m.id}" ${m.id === selected.id ? "selected" : ""}>${escapeHtml(m.machine_code)} — ${escapeHtml(m.name)}</option>`).join("")}
        </select>
      </div>
      <div class="form-field">
        <label class="form-label">Data Source</label>
        <select class="select" name="data_source" required>
          <option value="physical_iot">LIVE IOT (physical_iot)</option>
          <option value="simulated">SIMULATED (synthetic)</option>
        </select>
      </div>
      <div class="form-field">
        <label class="form-label">Operating Hours</label>
        <input class="input" type="number" step="0.1" min="0" name="operating_hours" value="${Number(selected.total_operating_hours || 0) + 1}" required />
      </div>
      <div class="form-field">
        <label class="form-label">Temperature (°C)</label>
        <input class="input" type="number" step="0.1" min="-20" max="250" name="temperature_c" value="66.5" required />
      </div>
      <div class="form-field">
        <label class="form-label">Vibration (mm/s)</label>
        <input class="input" type="number" step="0.01" min="0" max="100" name="vibration_mm_s" value="2.35" required />
      </div>
      <div class="form-field full">
        <label class="form-label">Load (%)</label>
        <input class="input" type="number" step="0.1" min="0" max="150" name="load_percent" value="72.0" required />
      </div>
      <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
        <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Ingest &amp; Run ML</button>
      </div>
    </form>`
  );

  const form = $("add-reading-form");
  if (form) {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      try {
        await API.post("/api/v1/sensors/ingest", {
          machine_id: Number(fd.get("machine_id")),
          data_source: fd.get("data_source"),
          temperature_c: Number(fd.get("temperature_c")),
          vibration_mm_s: Number(fd.get("vibration_mm_s")),
          load_percent: Number(fd.get("load_percent")),
          operating_hours: Number(fd.get("operating_hours")),
        });
        closeModal();
        toast("Reading saved & ML prediction updated!");
        renderMachines();
      } catch (err) {
        toast(err.message, true);
      }
    };
  }
};

window.openEditMachineModal = (id) => {
  const m = state.machinesCache.find((x) => x.id === id);
  if (!m) return;
  openModal(
    `Edit ${m.machine_code}`,
    `<form id="edit-machine-form" class="form-grid">
      <div class="form-field"><label class="form-label">Name</label><input class="input" name="name" value="${escapeHtml(m.name)}" required /></div>
      <div class="form-field"><label class="form-label">Type</label><input class="input" name="machine_type" value="${escapeHtml(m.machine_type)}" required /></div>
      <div class="form-field"><label class="form-label">Location</label><input class="input" name="location" value="${escapeHtml(m.location)}" required /></div>
      <div class="form-field"><label class="form-label">Status</label>
        <select class="select" name="status">
          ${["active", "maintenance", "inactive", "retired"].map((s) => `<option value="${s}" ${m.status === s ? "selected" : ""}>${s}</option>`).join("")}
        </select>
      </div>
      <div class="form-field full"><label class="form-label">Total Operating Hours</label><input class="input" type="number" step="0.1" min="0" name="total_operating_hours" value="${m.total_operating_hours}" required /></div>
      <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
        <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Changes</button>
      </div>
    </form>`
  );
  $("edit-machine-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await API.patch(`/api/v1/machines/${id}`, {
        name: fd.get("name"),
        machine_type: fd.get("machine_type"),
        location: fd.get("location"),
        status: fd.get("status"),
        total_operating_hours: Number(fd.get("total_operating_hours")),
      });
      closeModal();
      toast("Machine updated successfully");
      renderMachines();
    } catch (err) {
      toast(err.message, true);
    }
  };
};

window.retireMachine = async (id) => {
  try {
    await API.del(`/api/v1/machines/${id}`);
    toast(`Machine #${id} retired safely (history preserved)`);
    renderMachines();
  } catch (err) {
    toast(err.message, true);
  }
};

/* ---------- 5. Maintenance History ---------- */
async function renderMaintenance() {
  const [records, machines, technicians] = await Promise.all([
    API.get("/api/v1/maintenance"),
    API.get("/api/v1/machines?include_retired=true"),
    API.get("/api/v1/technicians"),
  ]);
  const mMap = Object.fromEntries(machines.map((m) => [m.id, m.machine_code]));
  const tMap = Object.fromEntries(technicians.map((t) => [t.id, t.name]));

  $("page-content").innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">Maintenance &amp; Fault History</h3>
          <p class="card-subtitle">Logging maintenance resets hours_since_last_maintenance for future ML predictions</p>
        </div>
        <button class="btn btn-primary btn-sm" id="add-maint-btn">+ Log Maintenance</button>
      </div>
      ${records.length === 0
      ? `<div class="empty-state"><strong>No maintenance events logged yet</strong>Click "+ Log Maintenance" to record a repair or inspection.</div>`
      : `<div class="table-wrap"><table>
              <thead><tr><th>Machine</th><th>Fault Type</th><th>Action Taken</th><th>Technician</th><th>Downtime</th><th>Cost</th><th>Date</th><th>Actions</th></tr></thead>
              <tbody>
                ${records
        .map(
          (r) => `<tr>
                      <td class="mono"><strong>${escapeHtml(mMap[r.machine_id] || `#${r.machine_id}`)}</strong></td>
                      <td>${escapeHtml(r.fault_type)}</td>
                      <td>${escapeHtml(r.action_taken)}</td>
                      <td>${escapeHtml(tMap[r.technician_id] || "—")}</td>
                      <td class="mono">${r.downtime_hours}h</td>
                      <td class="mono">$${r.cost}</td>
                      <td>${fmtDateTime(r.performed_at)}</td>
                      <td style="white-space:nowrap;">
                        <button class="btn btn-secondary btn-sm" onclick="editMaintenance(${r.id})">Edit</button>
                        <button class="btn btn-danger btn-sm" onclick="deleteMaintenance(${r.id})">Delete</button>
                      </td>
                    </tr>`
        )
        .join("")}
              </tbody>
            </table></div>`
    }
    </div>
  `;

  $("add-maint-btn").onclick = () => {
    openModal(
      "Log Maintenance Event",
      `<form id="new-maint-form" class="form-grid">
        <div class="form-field"><label class="form-label">Machine</label><select class="select" name="machine_id" required>${machines.map((m) => `<option value="${m.id}">${escapeHtml(m.machine_code)}</option>`).join("")}</select></div>
        <div class="form-field"><label class="form-label">Technician</label><select class="select" name="technician_id"><option value="">Unassigned</option>${technicians.map((t) => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join("")}</select></div>
        <div class="form-field full"><label class="form-label">Fault Type</label><input class="input" name="fault_type" placeholder="Bearing Wear" required /></div>
        <div class="form-field full"><label class="form-label">Action Taken</label><textarea class="textarea" name="action_taken" rows="3" required></textarea></div>
        <div class="form-field"><label class="form-label">Downtime (hours)</label><input class="input" type="number" step="0.1" min="0" name="downtime_hours" value="1" /></div>
        <div class="form-field"><label class="form-label">Cost ($)</label><input class="input" type="number" step="0.01" min="0" name="cost" value="0" /></div>
        <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
          <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Record</button>
        </div>
      </form>`
    );
    $("new-maint-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.post("/api/v1/maintenance", {
          machine_id: Number(fd.get("machine_id")),
          technician_id: fd.get("technician_id") ? Number(fd.get("technician_id")) : null,
          fault_type: fd.get("fault_type"),
          action_taken: fd.get("action_taken"),
          downtime_hours: Number(fd.get("downtime_hours")),
          cost: Number(fd.get("cost")),
        });
        closeModal();
        toast("Maintenance logged and ML wear hours reset");
        renderMaintenance();
      } catch (err) {
        toast(err.message, true);
      }
    };
  };
}

/* ---------- 6. Inspection Scheduling ---------- */
async function renderScheduling() {
  const [schedules, technicians, machines] = await Promise.all([
    API.get("/api/v1/inspections"),
    API.get("/api/v1/technicians"),
    API.get("/api/v1/machines"),
  ]);
  const mMap = Object.fromEntries(machines.map((m) => [m.id, m.machine_code]));
  const tMap = Object.fromEntries(technicians.map((t) => [t.id, t.name]));

  $("page-content").innerHTML = `
    <section class="grid grid-7-5">
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Inspection Schedule</h3>
            <p class="card-subtitle">Conflict-free assignments prioritized by ML failure probability</p>
          </div>
          <button class="btn btn-primary btn-sm" id="auto-sched-btn">Auto-Schedule At-Risk</button>
        </div>
        ${schedules.length === 0
      ? `<div class="empty-state"><strong>No inspections scheduled</strong>Click "Auto-Schedule At-Risk" to assign available technicians to high-risk machines.</div>`
      : `<div class="table-wrap"><table>
                <thead><tr><th>Machine</th><th>Technician</th><th>Priority</th><th>Window</th><th>Status</th><th>Action</th></tr></thead>
                <tbody>
                  ${schedules
        .map(
          (s) => `<tr>
                        <td class="mono"><strong>${escapeHtml(mMap[s.machine_id] || `#${s.machine_id}`)}</strong></td>
                        <td>${escapeHtml(tMap[s.technician_id] || `#${s.technician_id}`)}</td>
                        <td><span class="badge badge-${s.priority === "critical" ? "critical" : "attention"}">${escapeHtml(s.priority)}</span></td>
                        <td style="font-size:12px">${fmtDateTime(s.scheduled_start)}</td>
                        <td><span class="badge ${s.status === "completed" ? "badge-healthy" : "badge-accent"}">${escapeHtml(s.status)}</span></td>
                        <td>${s.status === "scheduled" ? `<button class="btn btn-secondary btn-sm" onclick="completeInspection(${s.id})">Complete</button>` : "—"}</td>
                      </tr>`
        )
        .join("")}
                </tbody>
              </table></div>`
    }
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Technician Roster</h3>
          <button class="btn btn-secondary btn-sm" id="add-tech-btn">+ Add Technician</button>
        </div>
        ${technicians.length === 0
      ? `<div class="empty-state"><strong>No technicians yet</strong>Add technicians to enable intelligent auto-scheduling.</div>`
      : `<div class="feed-list">
                ${technicians
        .map(
          (t) => `<div class="feed-item">
                      <div>
                        <div style="font-weight:600">${escapeHtml(t.name)}</div>
                        <div style="font-size:12px;color:var(--text-muted)">${escapeHtml(t.specialty)} · ${escapeHtml(t.shift_window)}</div>
                      </div>
                      <div style="display:flex;align-items:center;gap:6px;">
                        <span class="badge ${t.is_available ? "badge-healthy" : "badge-neutral"}">${t.is_available ? "Available" : "Busy"}</span>
                        <button class="btn btn-secondary btn-sm" onclick="toggleTechAvail(${t.id}, ${!t.is_available})">Toggle</button>
                      </div>
                    </div>`
        )
        .join("")}
              </div>`
    }
      </div>
    </section>
  `;

  $("auto-sched-btn").onclick = async () => {
    try {
      const created = await API.post("/api/v1/inspections/auto-schedule");
      toast(`Auto-scheduled ${created.length} inspection(s)`);
      renderScheduling();
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("add-tech-btn").onclick = () => {
    openModal(
      "Add Technician",
      `<form id="new-tech-form" class="form-grid">
        <div class="form-field"><label class="form-label">Full Name</label><input class="input" name="name" required /></div>
        <div class="form-field"><label class="form-label">Specialty</label><input class="input" name="specialty" placeholder="Hydraulics" required /></div>
        <div class="form-field"><label class="form-label">Email</label><input class="input" type="email" name="email" required /></div>
        <div class="form-field"><label class="form-label">Shift Window</label><input class="input" name="shift_window" value="09:00-17:00" /></div>
        <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
          <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
          <button type="submit" class="btn btn-primary">Save Technician</button>
        </div>
      </form>`
    );
    $("new-tech-form").onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await API.post("/api/v1/technicians", {
          name: fd.get("name"),
          specialty: fd.get("specialty"),
          email: fd.get("email"),
          shift_window: fd.get("shift_window"),
          is_available: true,
        });
        closeModal();
        toast("Technician added");
        renderScheduling();
      } catch (err) {
        toast(err.message, true);
      }
    };
  };
}

window.completeInspection = async (id) => {
  try {
    await API.patch(`/api/v1/inspections/${id}/status`, { status: "completed" });
    toast("Inspection marked completed");
    renderScheduling();
  } catch (err) {
    toast(err.message, true);
  }
};

/* ---------- 7. Alerts & Notifications ---------- */
window.editMaintenance = async (id) => {
  const list = await API.get("/api/v1/maintenance");
  const r = list.find((x) => x.id === id);
  if (!r) return;
  openModal(
    `Edit Maintenance Log #${id}`,
    `<form id="edit-maint-form" class="form-grid">
      <div class="form-field full"><label class="form-label">Fault Type</label><input class="input" name="fault_type" value="${escapeHtml(r.fault_type)}" required /></div>
      <div class="form-field full"><label class="form-label">Action Taken</label><textarea class="textarea" name="action_taken" rows="3" required>${escapeHtml(r.action_taken)}</textarea></div>
      <div class="form-field"><label class="form-label">Downtime (hours)</label><input class="input" type="number" step="0.1" min="0" name="downtime_hours" value="${r.downtime_hours}" required /></div>
      <div class="form-field"><label class="form-label">Cost ($)</label><input class="input" type="number" step="0.01" min="0" name="cost" value="${r.cost}" required /></div>
      <div class="form-field full" style="display:flex;justify-content:flex-end;gap:8px;margin-top:8px">
        <button type="button" class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Changes</button>
      </div>
    </form>`
  );
  $("edit-maint-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await API.patch(`/api/v1/maintenance/${id}`, {
        fault_type: fd.get("fault_type"),
        action_taken: fd.get("action_taken"),
        downtime_hours: Number(fd.get("downtime_hours")),
        cost: Number(fd.get("cost")),
      });
      closeModal();
      toast("Maintenance record updated");
      renderMaintenance();
    } catch (err) {
      toast(err.message, true);
    }
  };
};

window.deleteMaintenance = async (id) => {
  try {
    await API.del(`/api/v1/maintenance/${id}`);
    toast("Maintenance record deleted");
    renderMaintenance();
  } catch (err) {
    toast(err.message, true);
  }
};

window.toggleTechAvail = async (id, nextState) => {
  try {
    await API.patch(`/api/v1/technicians/${id}`, { is_available: nextState });
    toast(`Technician marked ${nextState ? "Available" : "Busy"}`);
    renderScheduling();
  } catch (err) {
    toast(err.message, true);
  }
};

async function renderAlerts() {
  const query = state.alertFilter === "all" ? "" : `?status=${state.alertFilter}`;
  const alerts = await API.get(`/api/v1/alerts${query}`);

  $("page-content").innerHTML = `
    <div class="card">
      <div class="toolbar">
        <div class="toolbar-group">
          ${["all", "open", "acknowledged", "resolved"]
      .map(
        (f) =>
          `<button class="btn ${state.alertFilter === f ? "btn-primary" : "btn-secondary"} btn-sm" onclick="setAlertFilter('${f}')">${f[0].toUpperCase() + f.slice(1)}</button>`
      )
      .join("")}
        </div>
      </div>
      ${alerts.length === 0
      ? `<div class="empty-state"><strong>No alerts in this view</strong>Everything looks clear right now.</div>`
      : `<div class="table-wrap"><table>
              <thead><tr><th>Severity</th><th>Alert</th><th>Source</th><th>Status</th><th>Time</th><th>Actions</th></tr></thead>
              <tbody>
                ${alerts
        .map(
          (a) => `<tr>
                      <td><span class="badge badge-${escapeHtml(a.severity)}">${escapeHtml(a.severity)}</span></td>
                      <td><strong>${escapeHtml(a.title)}</strong><div style="font-size:12px;color:var(--text-muted)">${escapeHtml(a.message)}</div></td>
                      <td>${sourceBadge(a.data_source)}</td>
                      <td><span class="badge badge-neutral">${escapeHtml(a.status)}</span></td>
                      <td style="font-size:12px">${fmtDateTime(a.created_at)}</td>
                      <td style="white-space:nowrap">
                        ${a.status === "open" ? `<button class="btn btn-secondary btn-sm" onclick="ackAlert(${a.id})">Ack</button>` : ""}
                        ${a.status !== "resolved" ? `<button class="btn btn-primary btn-sm" onclick="resolveAlert(${a.id})">Resolve</button>` : "—"}
                      </td>
                    </tr>`
        )
        .join("")}
              </tbody>
            </table></div>`
    }
    </div>
  `;
}

window.setAlertFilter = (f) => {
  state.alertFilter = f;
  renderAlerts();
};
window.ackAlert = async (id) => {
  await API.patch(`/api/v1/alerts/${id}/acknowledge`);
  toast("Alert acknowledged");
  renderAlerts();
};
window.resolveAlert = async (id) => {
  await API.patch(`/api/v1/alerts/${id}/resolve`);
  toast("Alert resolved");
  renderAlerts();
};

/* ---------- 8. Reports & Analytics ---------- */
async function renderReports() {
  const maintenance = await API.get("/api/v1/maintenance");
  const totalDowntime = maintenance.reduce((s, r) => s + Number(r.downtime_hours || 0), 0);
  const totalCost = maintenance.reduce((s, r) => s + Number(r.cost || 0), 0);

  const counts = {};
  maintenance.forEach((r) => {
    counts[r.fault_type] = (counts[r.fault_type] || 0) + 1;
  });

  $("page-content").innerHTML = `
    <section class="grid grid-3">
      <div class="card kpi-card" style="--kpi-accent:var(--accent)">
        <div class="kpi-label">Logged Maintenance Events</div>
        <div class="kpi-value">${maintenance.length}</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--warning)">
        <div class="kpi-label">Total Downtime</div>
        <div class="kpi-value">${totalDowntime.toFixed(1)}h</div>
      </div>
      <div class="card kpi-card" style="--kpi-accent:var(--healthy)">
        <div class="kpi-label">Total Maintenance Cost</div>
        <div class="kpi-value">$${totalCost.toFixed(0)}</div>
      </div>
    </section>

    <section class="grid grid-7-5">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Fault Frequency Breakdown</h3></div>
        <div class="chart-box"><canvas id="reports-fault-chart"></canvas></div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Export CSV Reports</h3></div>
        <div class="feed-list">
          <div class="feed-item">
            <div><strong>Maintenance History</strong><div style="font-size:12px;color:var(--text-muted)">Faults, actions, downtime &amp; cost</div></div>
            <a class="btn btn-secondary btn-sm" href="/api/v1/reports/export?report_type=maintenance">Download</a>
          </div>
          <div class="feed-item">
            <div><strong>Sensor Readings</strong><div style="font-size:12px;color:var(--text-muted)">Real-time physical_iot telemetry only</div></div>
            <a class="btn btn-secondary btn-sm" href="/api/v1/reports/export?report_type=readings&data_source=physical_iot">Download</a>
          </div>
          <div class="feed-item">
            <div><strong>AI Predictions</strong><div style="font-size:12px;color:var(--text-muted)">Model version, probability &amp; risk tier (physical_iot)</div></div>
            <a class="btn btn-secondary btn-sm" href="/api/v1/reports/export?report_type=predictions&data_source=physical_iot">Download</a>
          </div>
        </div>
      </div>
    </section>
  `;

  const c = ChartHelpers.colors();
  ChartHelpers.createBarChart(
    "reports-fault-chart",
    Object.keys(counts).length ? Object.keys(counts) : ["No Faults"],
    Object.keys(counts).length ? Object.values(counts) : [0],
    "Events",
    c.blue
  );
}

/* ---------- 9. Settings ---------- */
async function renderSettings() {
  const cfg = await API.get("/api/v1/settings");
  const u = state.currentUser || { full_name: "", email: "", role: "" };

  $("page-content").innerHTML = `
    <section class="grid grid-2">
      <div class="card">
        <div class="card-header"><h3 class="card-title">Risk &amp; Alert Thresholds</h3></div>
        <form id="settings-form" class="form-grid">
          <div class="form-field"><label class="form-label">Warning Probability (0–1)</label><input class="input" type="number" step="0.01" name="warning_prob_threshold" value="${cfg.warning_prob_threshold}" required /></div>
          <div class="form-field"><label class="form-label">Critical Probability (0–1)</label><input class="input" type="number" step="0.01" name="critical_prob_threshold" value="${cfg.critical_prob_threshold}" required /></div>
          <div class="form-field"><label class="form-label">Temp Warning Limit (°C)</label><input class="input" type="number" step="0.5" name="temp_warning_c" value="${cfg.temp_warning_c}" required /></div>
          <div class="form-field"><label class="form-label">Vibration Warning (mm/s)</label><input class="input" type="number" step="0.1" name="vibration_warning_mm_s" value="${cfg.vibration_warning_mm_s}" required /></div>
          <div class="form-field full" style="display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn btn-primary" type="submit">Save Thresholds</button>
            <button class="btn btn-secondary" type="button" id="reset-thresholds-btn">Reset to Defaults</button>
          </div>
        </form>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Profile &amp; Account</h3></div>
        <form id="profile-form" class="form-grid" style="margin-bottom:16px;">
          <div class="form-field full"><label class="form-label">Full Name</label><input class="input" name="full_name" value="${escapeHtml(u.full_name)}" required /></div>
          <div class="form-field"><label class="form-label">Email</label><input class="input" value="${escapeHtml(u.email)}" disabled /></div>
          <div class="form-field"><label class="form-label">Role</label><input class="input" value="${escapeHtml(u.role)}" disabled /></div>
          <div class="form-field full"><button class="btn btn-primary btn-sm" type="submit">Update Profile</button></div>
        </form>
        <div style="display:flex;gap:8px;flex-wrap:wrap;padding-top:12px;border-top:1px solid var(--border-subtle);">
          <button class="btn btn-secondary btn-sm" id="settings-signout-btn">Sign Out</button>
          <button class="btn btn-danger btn-sm" id="delete-account-btn">Delete Account</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Data Management &amp; Reset Options</h3></div>
        <p style="font-size:13px;color:var(--text-secondary);margin-top:0">
          Populate realistic sample data across Machines, Technicians, Maintenance History, Inspection Scheduling, Alerts &amp; Reports — or safely reset operational logs.
        </p>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-primary btn-sm" id="seed-all-data-btn">Populate Sample Data</button>
          <button class="btn btn-danger btn-sm" id="reset-demo-data-btn">Reset Operational Data</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Physical IoT Integration</h3></div>
        <p style="font-size:13px;color:var(--text-secondary);margin-top:0">
          Physical sensors (e.g., ESP32 or Raspberry Pi gateway) use the exact same ingestion endpoint with
          <code>data_source: "physical_iot"</code> and an optional <code>X-API-Key</code> header configured in <code>.env</code>.
        </p>
        <div style="background:var(--bg-input);border:1px solid var(--border-subtle);border-radius:8px;padding:12px;font-size:12px" class="mono">
          POST /api/v1/sensors/ingest<br/>
          X-API-Key: &lt;IOT_API_KEY&gt;<br/>
          {"machine_id": 1, "temperature_c": 68.4, "vibration_mm_s": 2.3, "load_percent": 74.0, "operating_hours": 140.2, "data_source": "physical_iot"}
        </div>
      </div>
    </section>
  `;

  $("settings-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await API.patch("/api/v1/settings", {
        warning_prob_threshold: Number(fd.get("warning_prob_threshold")),
        critical_prob_threshold: Number(fd.get("critical_prob_threshold")),
        temp_warning_c: Number(fd.get("temp_warning_c")),
        vibration_warning_mm_s: Number(fd.get("vibration_warning_mm_s")),
      });
      toast("Settings saved successfully");
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("reset-thresholds-btn").onclick = async () => {
    try {
      await API.post("/api/v1/settings/reset");
      toast("Thresholds reset to defaults");
      renderSettings();
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("profile-form").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const updated = await API.patch("/api/v1/auth/me", { full_name: fd.get("full_name") });
      setSignedInUser(updated);
      toast("Profile updated");
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("settings-signout-btn").onclick = () => $("logout-btn").click();

  $("delete-account-btn").onclick = () => {
    openModal(
      "Delete Account",
      `<p style="font-size:13.5px;color:var(--text-secondary);margin-top:0;">
        Are you sure you want to permanently delete <strong>${escapeHtml(u.email)}</strong>? This action cannot be undone.
      </p>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px;">
        <button class="btn btn-secondary btn-sm" onclick="closeModal()">Cancel</button>
        <button class="btn btn-danger btn-sm" id="confirm-delete-acct-btn">Confirm Delete</button>
      </div>`
    );
    $("confirm-delete-acct-btn").onclick = async () => {
      try {
        await API.del("/api/v1/auth/me");
        closeModal();
        API.setToken("");
        setSignedInUser(null);
        toast("Account deleted permanently");
      } catch (err) {
        toast(err.message, true);
      }
    };
  };

  $("seed-all-data-btn").onclick = async () => {
    try {
      const res = await API.post("/api/v1/demo/seed");
      toast(`Sample data ready (${Object.values(res.added).reduce((a, b) => a + b, 0)} new records)`);
    } catch (err) {
      toast(err.message, true);
    }
  };

  $("reset-demo-data-btn").onclick = () => {
    openModal(
      "Reset Operational Data",
      `<p style="font-size:13.5px;color:var(--text-secondary);margin-top:0;">
        This will clear all alerts, schedules, maintenance history, predictions, and sensor readings. Your user account and machines will remain intact.
      </p>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:16px;">
        <button class="btn btn-secondary btn-sm" onclick="closeModal()">Cancel</button>
        <button class="btn btn-danger btn-sm" id="confirm-reset-data-btn">Reset Data</button>
      </div>`
    );
    $("confirm-reset-data-btn").onclick = async () => {
      try {
        await API.post("/api/v1/demo/reset");
        closeModal();
        toast("Operational data reset complete");
      } catch (err) {
        toast(err.message, true);
      }
    };
  };
}

/* ---------- Navigation & Live Updates ---------- */
const ROUTES = {
  overview: renderOverview,
  monitoring: renderMonitoring,
  predictions: renderPredictions,
  machines: renderMachines,
  maintenance: renderMaintenance,
  scheduling: renderScheduling,
  alerts: renderAlerts,
  reports: renderReports,
  settings: renderSettings,
};

async function navigate(page) {
  if (!ROUTES[page]) page = "overview";
  state.page = page;
  $("page-title").textContent = PAGE_TITLES[page];
  document.querySelectorAll(".nav-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.page === page);
  });
  $("sidebar").classList.remove("open");
  stopLiveTicker();
  ChartHelpers.destroyAll();
  setLoading();
  try {
    await ROUTES[page]();
  } catch (err) {
    showError(err);
  }
}

function updateAlertBadge(count) {
  const badge = $("alert-nav-badge");
  if (count > 0) {
    badge.style.display = "inline-block";
    badge.textContent = count > 99 ? "99+" : String(count);
  } else {
    badge.style.display = "none";
  }
}

function handleLiveEvent(msg) {
  if (msg.type === "sensor_reading") {
    const d = msg.data;
    const label = fmtTime(d.recorded_at);
    if (state.page === "overview") {
      if (d.data_source === "physical_iot") {
        state.liveTickerUsingReal = true;
        if ($("ov-source-badge")) { $("ov-source-badge").textContent = "LIVE IOT"; $("ov-source-badge").className = "badge badge-physical_iot"; }
        if ($("ov-temp-tag")) { $("ov-temp-tag").textContent = "LIVE IOT"; $("ov-temp-tag").className = "badge badge-physical_iot"; }
        if ($("ov-vib-tag")) { $("ov-vib-tag").textContent = "LIVE IOT"; $("ov-vib-tag").className = "badge badge-physical_iot"; }
      }
      ChartHelpers.pushPoint("overview-temp-chart", label, d.temperature_c, 20);
      ChartHelpers.pushPoint("overview-vib-chart", label, d.vibration_mm_s, 20);
      if ($("ov-temp-now")) $("ov-temp-now").textContent = `${d.temperature_c}°C`;
      if ($("ov-vib-now")) $("ov-vib-now").textContent = `${d.vibration_mm_s} mm/s`;
      if ($("ov-last-updated")) $("ov-last-updated").textContent = `Last update: ${label}`;
    } else if (state.page === "monitoring" && d.machine_id === state.selectedMachineId) {
      if ($("mon-temp-val")) $("mon-temp-val").textContent = `${d.temperature_c}°C`;
      if ($("mon-vib-val")) $("mon-vib-val").textContent = `${d.vibration_mm_s}`;
      if ($("mon-load-val")) $("mon-load-val").textContent = `${d.load_percent}%`;
      if ($("mon-hours-val")) $("mon-hours-val").textContent = `${d.operating_hours}`;
      ChartHelpers.pushPoint("mon-temp-chart", label, d.temperature_c);
      ChartHelpers.pushPoint("mon-vib-chart", label, d.vibration_mm_s);
    }
  } else if (msg.type === "alert") {
    toast(`Alert (${msg.data.data_source}): ${msg.data.title}`, msg.data.severity === "critical");
    const badge = $("alert-nav-badge");
    const current = Number(badge.textContent || 0);
    updateAlertBadge(current + 1);
  }
}

function showAuthError(msg) {
  const el = $("auth-error");
  if (!el) return;
  el.textContent = msg;
  el.style.display = msg ? "block" : "none";
}

function setSignedInUser(user) {
  state.currentUser = user;
  API.setUser(user);
  const landing = $("landing-shell");
  const appShell = $("app-shell");
  const overlay = $("auth-overlay");
  const badge = $("user-badge");
  const logoutBtn = $("logout-btn");
  if (user) {
    overlay.classList.add("hidden");
    landing.classList.add("hidden");
    appShell.style.display = "flex";
    badge.style.display = "inline-flex";
    badge.textContent = user.full_name;
    logoutBtn.style.display = "inline-flex";
  } else {
    appShell.style.display = "none";
    landing.classList.remove("hidden");
    badge.style.display = "none";
    logoutBtn.style.display = "none";
  }
}

function openAuthModal(tab = "login") {
  $("auth-overlay").classList.remove("hidden");
  if (tab === "register") $("auth-tab-register").click();
  else $("auth-tab-login").click();
}

function closeAuthModal() {
  $("auth-overlay").classList.add("hidden");
}

function bindLandingUI() {
  const lpTheme = $("lp-theme-btn");
  if (lpTheme) {
    lpTheme.onclick = () => $("theme-toggle-btn").click();
  }
  const openLogin = () => openAuthModal("login");
  const openReg = () => openAuthModal("register");
  if ($("lp-signin-btn")) $("lp-signin-btn").onclick = openLogin;
  if ($("lp-console-btn")) $("lp-console-btn").onclick = () => (state.currentUser ? showAppShell() : openLogin());
  if ($("lp-start-btn")) $("lp-start-btn").onclick = openReg;
  if ($("lp-cta-btn")) $("lp-cta-btn").onclick = openLogin;
  if ($("auth-close-btn")) $("auth-close-btn").onclick = closeAuthModal;
  if ($("auth-back-btn")) $("auth-back-btn").onclick = closeAuthModal;
  if ($("auth-overlay")) {
    $("auth-overlay").onclick = (e) => {
      if (e.target === $("auth-overlay")) closeAuthModal();
    };
  }
  if ($("back-to-landing-btn")) {
    $("back-to-landing-btn").onclick = () => {
      $("app-shell").style.display = "none";
      $("landing-shell").classList.remove("hidden");
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
  }

  // Load real AI4I metrics into hero snapshot card
  API.get("/api/v1/predictions/metrics")
    .then((m) => {
      const sel = m?.models?.[m.selected_model];
      if (!sel) return;
      if ($("lp-roc")) $("lp-roc").textContent = sel.roc_auc;
      if ($("lp-recall")) $("lp-recall").textContent = `${(sel.recall * 100).toFixed(1)}%`;
    })
    .catch(() => { });

  // Load real KPI counts into the navy Machine Health Dashboard band
  API.get("/api/v1/dashboard/summary")
    .then((s) => {
      const k = s?.kpis;
      if (!k) return;
      const pad = (n) => String(n).padStart(2, "0");
      if ($("band-kpi-total")) $("band-kpi-total").textContent = pad(k.total_machines);
      if ($("band-kpi-healthy")) $("band-kpi-healthy").textContent = pad(k.healthy_machines);
      if ($("band-kpi-attention")) $("band-kpi-attention").textContent = pad(k.attention_machines);
      if ($("band-kpi-critical")) $("band-kpi-critical").textContent = pad(k.critical_machines);
    })
    .catch(() => { });

  // Wire Landing Interactive Live ML Check
  const lpForm = $("lp-test-form");
  if (lpForm) {
    const runBandCheck = async () => {
      const fd = new FormData(lpForm);
      const temp = Number(fd.get("temperature_c"));
      const vib = Number(fd.get("vibration_mm_s"));
      const load = Number(fd.get("load_percent"));
      try {
        const res = await API.post("/api/v1/predictions/test", {
          machine_label: fd.get("machine_label"),
          temperature_c: temp,
          vibration_mm_s: vib,
          load_percent: load,
          hours_since_maintenance: Number(fd.get("hours_since_maintenance")),
        });
        const pct = Math.round(res.failure_probability * 100);
        const color = probColor(res.failure_probability);
        const ring = $("lp-risk-ring");
        ring.style.setProperty("--pct", pct);
        ring.style.setProperty("--ring-color", color);
        $("lp-risk-score").textContent = `${pct}%`;
        $("lp-risk-score").style.color = "#0f172a";
        $("lp-test-machine").textContent = res.machine_label;
        $("lp-risk-badge").innerHTML = riskBadge(res.risk_level);
        $("lp-risk-msg").textContent = res.recommendation;
        $("lp-risk-factor").textContent = res.predicted_fault_type;
        $("lp-test-ver").textContent = res.model_version;
        if ($("lp-meta-temp")) $("lp-meta-temp").textContent = `${temp} °C`;
        if ($("lp-meta-vib")) $("lp-meta-vib").textContent = `${vib} mm/s`;
        if ($("lp-meta-load")) $("lp-meta-load").textContent = `${load} %`;
      } catch (err) {
        toast(err.message, true);
      }
    };
    lpForm.onsubmit = (e) => {
      e.preventDefault();
      runBandCheck();
    };
    runBandCheck();
  }
}

function showAppShell() {
  $("landing-shell").classList.add("hidden");
  $("app-shell").style.display = "flex";
}

function bindAuthUI(onAuthenticated) {
  const tabLogin = $("auth-tab-login");
  const tabReg = $("auth-tab-register");
  const loginForm = $("auth-login-form");
  const regForm = $("auth-register-form");

  tabLogin.onclick = () => {
    tabLogin.classList.add("active");
    tabReg.classList.remove("active");
    loginForm.style.display = "flex";
    regForm.style.display = "none";
    showAuthError("");
  };
  tabReg.onclick = () => {
    tabReg.classList.add("active");
    tabLogin.classList.remove("active");
    regForm.style.display = "flex";
    loginForm.style.display = "none";
    showAuthError("");
  };

  loginForm.onsubmit = async (e) => {
    e.preventDefault();
    showAuthError("");
    const submitBtn = loginForm.querySelector('button[type="submit"]');
    const origText = submitBtn ? submitBtn.textContent : "";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Signing in...";
    }
    const fd = new FormData(loginForm);
    try {
      const res = await API.post("/api/v1/auth/login", {
        email: fd.get("email"),
        password: fd.get("password"),
      });
      API.setToken(res.access_token);
      setSignedInUser(res.user);
      toast(`Welcome back, ${res.user.full_name}`);
      onAuthenticated();
      // Background prefetch other common tabs so clicks feel instant
      Promise.allSettled([
        API.get("/api/v1/machines"),
        API.get("/api/v1/predictions/latest"),
        API.get("/api/v1/alerts?data_source=physical_iot"),
      ]);
    } catch (err) {
      showAuthError(err.message);
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = origText;
      }
    }
  };

  regForm.onsubmit = async (e) => {
    e.preventDefault();
    showAuthError("");
    const fd = new FormData(regForm);
    try {
      const res = await API.post("/api/v1/auth/register", {
        full_name: fd.get("full_name"),
        email: fd.get("email"),
        password: fd.get("password"),
      });
      API.setToken(res.access_token);
      setSignedInUser(res.user);
      toast(`Account created! Welcome, ${res.user.full_name}`);
      onAuthenticated();
    } catch (err) {
      showAuthError(err.message);
    }
  };

  $("logout-btn").onclick = () => {
    API.setToken("");
    setSignedInUser(null);
    toast("Signed out");
  };
}

async function init() {
  // Theme toggle
  const savedTheme = localStorage.getItem("pg_theme") || "dark";
  document.documentElement.setAttribute("data-theme", savedTheme);
  const syncThemeLabel = (t) => {
    const label = t === "dark" ? "Light" : "Dark";
    $("theme-toggle-btn").textContent = label;
    if ($("lp-theme-btn")) $("lp-theme-btn").textContent = label;
  };
  syncThemeLabel(savedTheme);
  $("theme-toggle-btn").onclick = () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("pg_theme", next);
    syncThemeLabel(next);
    if (state.currentUser) navigate(state.page);
  };

  // Mobile menu & modal
  $("mobile-menu-btn").onclick = () => $("sidebar").classList.toggle("open");
  $("modal-close-btn").onclick = closeModal;
  $("modal-backdrop").onclick = (e) => {
    if (e.target === $("modal-backdrop")) closeModal();
  };

  // Hybrid simulator quick toggle (tagged data_source='simulated', never mixed with physical_iot)
  const simBtn = $("sim-toggle-btn");
  if (simBtn) {
    const syncSimBtn = async () => {
      try {
        const s = await API.get("/api/v1/simulator/status");
        state.simRunning = s.running;
        simBtn.textContent = s.running ? "Stop Simulator" : "Start Simulator";
        simBtn.className = s.running ? "btn btn-danger btn-sm" : "btn btn-secondary btn-sm";
      } catch (_) { }
    };
    simBtn.onclick = async () => {
      try {
        if (state.simRunning) {
          await API.post("/api/v1/simulator/stop");
          toast("Synthetic simulator stopped");
        } else {
          await API.post("/api/v1/simulator/start", { interval_seconds: 2, seed: 42, scenario: "normal" });
          toast("Synthetic simulator started (tagged SIMULATED)");
        }
        syncSimBtn();
      } catch (err) {
        toast(err.message, true);
      }
    };
    syncSimBtn();
  }

  // Routing
  window.addEventListener("hashchange", () => {
    if (state.currentUser) navigate(window.location.hash.replace("#", "") || "overview");
  });

  let streamStarted = false;
  const startDashboard = () => {
    if (!streamStarted) {
      streamStarted = true;
      const stream = new LiveStreamClient(handleLiveEvent, (status) => {
        const el = $("ws-status");
        if (status === "connected") {
          el.className = "badge badge-healthy";
          el.innerHTML = `<span class="dot dot-pulse"></span> Live`;
        } else if (status === "connecting") {
          el.className = "badge badge-attention";
          el.innerHTML = `<span class="dot"></span> Connecting`;
        } else {
          el.className = "badge badge-critical";
          el.innerHTML = `<span class="dot"></span> Reconnecting`;
        }
      });
      stream.connect();
    }
    navigate(window.location.hash.replace("#", "") || "overview");
  };

  bindAuthUI(startDashboard);
  bindLandingUI();

  // Restore session IMMEDIATELY from localStorage so browser refresh has ZERO landing flash
  if (API.getToken()) {
    const cachedUser = API.getUser();
    if (cachedUser) {
      setSignedInUser(cachedUser);
      startDashboard();
      // Silently verify token in background; only log out on explicit 401
      API.get("/api/v1/auth/me")
        .then((user) => {
          setSignedInUser(user);
        })
        .catch((err) => {
          if (err && err.status === 401) {
            API.setToken("");
            setSignedInUser(null);
            toast("Your session expired. Please sign in again.", true);
          }
        });
      return;
    }
    try {
      const user = await API.get("/api/v1/auth/me");
      setSignedInUser(user);
      startDashboard();
      return;
    } catch (err) {
      if (err && err.status === 401) {
        API.setToken("");
      }
    }
  }
  setSignedInUser(null);
}

document.addEventListener("DOMContentLoaded", init);
