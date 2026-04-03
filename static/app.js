let speedChart = null;
let coolantChart = null;
let selectedSessionId = null;
let selectedSessionHistory = [];

function buildChart(canvasId, label, labels, values) {
  const ctx = document.getElementById(canvasId);

  return new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: [{
        label: label,
        data: values,
        tension: 0.25,
        pointRadius: 0,
        borderWidth: 2
      }]
    },
    options: {
      animation: false,
      responsive: true,
      plugins: {
        legend: {
          labels: { color: "#e5e7eb" }
        }
      },
      scales: {
        x: {
          ticks: { color: "#9ca3af" },
          grid: { color: "#1f2937" }
        },
        y: {
          ticks: { color: "#9ca3af" },
          grid: { color: "#1f2937" }
        }
      }
    }
  });
}

function setupTabs() {
  const buttons = document.querySelectorAll(".tab-btn");
  const panels = document.querySelectorAll(".tab-panel");

  buttons.forEach(btn => {
    btn.addEventListener("click", () => {
      buttons.forEach(b => b.classList.remove("active"));
      panels.forEach(p => p.classList.remove("active"));

      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.add("active");
    });
  });
}

async function loadSessionMeta() {
  const res = await fetch("/api/session/current");
  const session = await res.json();
  if (session.error) return;

  document.getElementById("sessionSource").textContent = session.source;
  document.getElementById("sessionMode").textContent = session.mode;
}

async function loadLatest() {
  const res = await fetch("/api/latest");
  const latest = await res.json();
  if (latest.error) return;

  document.getElementById("lastTimestamp").textContent = latest.timestamp;
  document.getElementById("speedValue").textContent = latest.speed_kph;
  document.getElementById("rpmValue").textContent = latest.rpm;
  document.getElementById("coolantValue").textContent = latest.coolant_c;
}

async function loadHistory() {
  const res = await fetch("/api/history?n=60");
  const rows = await res.json();

  const labels = rows.map(r => (r.timestamp || "").slice(11, 19));
  const speeds = rows.map(r => Number(r.speed_kph));
  const coolants = rows.map(r => Number(r.coolant_c));

  if (!speedChart) {
    speedChart = buildChart("speedChart", "Speed (kph)", labels, speeds);
  } else {
    speedChart.data.labels = labels;
    speedChart.data.datasets[0].data = speeds;
    speedChart.update();
  }

  if (!coolantChart) {
    coolantChart = buildChart("coolantChart", "Coolant (°C)", labels, coolants);
  } else {
    coolantChart.data.labels = labels;
    coolantChart.data.datasets[0].data = coolants;
    coolantChart.update();
  }
}

async function loadInsights() {
  const res = await fetch("/api/insights");
  const insights = await res.json();
  if (insights.error) return;

  document.getElementById("healthScore").textContent = insights.health_score ?? "-";
  document.getElementById("drivingState").textContent = insights.driving_state ?? "-";
  document.getElementById("ruleAlertCount").textContent = insights.rule_alert_count ?? 0;

  const healthBadge = document.getElementById("healthBadge");
  const status = insights.overall_status || "healthy";
  healthBadge.textContent = status.charAt(0).toUpperCase() + status.slice(1);
  healthBadge.className = `diagnostic-badge ${status}`;

  document.getElementById("mlFlag").textContent =
    !insights.ml?.enabled ? "Waiting" : (insights.ml?.anomaly_detected ? "Yes" : "No");

  document.getElementById("trendFlag").textContent =
    !insights.trend?.enabled ? "Waiting" : (insights.trend?.predicted_issue ? "Yes" : "No");

  document.getElementById("faultCategories").textContent =
    insights.fault_categories?.length ? insights.fault_categories.join(", ") : "none";

  const summaryParts = [];
  if (insights.ml?.message) summaryParts.push(insights.ml.message);
  if (insights.trend?.message) summaryParts.push(insights.trend.message);

  document.getElementById("insightSummary").textContent =
    summaryParts.join(" ") || "No insight available yet.";

  document.getElementById("actionText").textContent =
    insights.recommendation || "No action required.";

  document.getElementById("expertConsole").textContent = JSON.stringify(insights, null, 2);
}

async function loadCurrentSessionSummary() {
  const res = await fetch("/api/session/latest/summary");
  const data = await res.json();
  if (data.error) return;

  const summary = data.summary;

  document.getElementById("sampleCount").textContent = summary.duration_samples;
  document.getElementById("avgSpeed").textContent = summary.avg_speed_kph + " kph";
  document.getElementById("maxSpeed").textContent = summary.max_speed_kph + " kph";
  document.getElementById("avgRpm").textContent = summary.avg_rpm;
  document.getElementById("maxRpm").textContent = summary.max_rpm;
  document.getElementById("avgCoolant").textContent = summary.avg_coolant_c + " °C";
  document.getElementById("maxCoolant").textContent = summary.max_coolant_c + " °C";

  renderStateDistribution(summary.state_distribution || {});
}

function renderStateDistribution(states) {
  const stateContainer = document.getElementById("stateDistribution");
  const entries = Object.entries(states);

  stateContainer.innerHTML = entries.length
    ? entries.map(([name, value]) => `<div class="state-item"><strong>${name}</strong>: ${value}</div>`).join("")
    : '<div class="alert-empty">No state data yet</div>';
}

async function loadRecentSessions() {
  const res = await fetch("/api/sessions");
  const sessions = await res.json();

  const container = document.getElementById("recentSessions");
  if (!sessions.length) {
    container.innerHTML = '<div class="alert-empty">No sessions yet</div>';
    return;
  }

  container.innerHTML = sessions.map(session => `
    <div class="session-item ${session.id === selectedSessionId ? "active" : ""}" data-session-id="${session.id}">
      <div><strong>Session ${session.id}</strong></div>
      <div>Source: ${session.source}</div>
      <div>Mode: ${session.mode}</div>
      <div>Status: ${session.status}</div>
    </div>
  `).join("");

  container.querySelectorAll(".session-item").forEach(item => {
    item.addEventListener("click", async () => {
      const sessionId = Number(item.dataset.sessionId);
      await selectSession(sessionId);
      await loadRecentSessions();
    });
  });

  if (!selectedSessionId && sessions.length) {
    await selectSession(sessions[0].id);
    await loadRecentSessions();
  }
}

async function selectSession(sessionId) {
  selectedSessionId = sessionId;

  const res = await fetch(`/api/session/${sessionId}/summary`);
  const data = await res.json();
  if (data.error) return;

  const summary = data.summary;
  const baseline = data.baseline;

  document.getElementById("selectedSessionId").textContent = summary.session.id;
  document.getElementById("selectedStatus").textContent = summary.session.status;
  document.getElementById("selectedDrivingState").textContent = summary.driving_state_now;
  document.getElementById("selectedHealthScore").textContent = summary.health_score;
  document.getElementById("selectedFaultCategories").textContent =
    summary.fault_categories?.length ? summary.fault_categories.join(", ") : "none";
  document.getElementById("selectedRecommendation").textContent = summary.recommendation;

  if (baseline && baseline.available) {
    document.getElementById("baseSpeedDelta").textContent = baseline.avg_speed_delta;
    document.getElementById("baseRpmDelta").textContent = baseline.avg_rpm_delta;
    document.getElementById("baseCoolantDelta").textContent = baseline.avg_coolant_delta;
    document.getElementById("baseAlertDelta").textContent = baseline.alert_count_delta;
    document.getElementById("baseHealthDelta").textContent = baseline.health_score_delta;
    document.getElementById("baselineMessage").textContent = baseline.message;
  } else {
    document.getElementById("baseSpeedDelta").textContent = "-";
    document.getElementById("baseRpmDelta").textContent = "-";
    document.getElementById("baseCoolantDelta").textContent = "-";
    document.getElementById("baseAlertDelta").textContent = "-";
    document.getElementById("baseHealthDelta").textContent = "-";
    document.getElementById("baselineMessage").textContent = baseline?.message || "No baseline comparison yet.";
  }

  const historyRes = await fetch(`/api/session/${sessionId}/history`);
  selectedSessionHistory = await historyRes.json();
  setupReplaySlider();

  await loadFilteredAlerts();
}

function setupReplaySlider() {
  const slider = document.getElementById("replaySlider");
  if (!selectedSessionHistory.length) {
    slider.min = 0;
    slider.max = 0;
    slider.value = 0;
    updateReplayDisplay(0);
    return;
  }

  slider.min = 0;
  slider.max = selectedSessionHistory.length - 1;
  slider.value = selectedSessionHistory.length - 1;

  updateReplayDisplay(Number(slider.value));

  slider.oninput = () => {
    updateReplayDisplay(Number(slider.value));
  };
}

function updateReplayDisplay(index) {
  const row = selectedSessionHistory[index];
  if (!row) {
    document.getElementById("replayTimestamp").textContent = "-";
    document.getElementById("replaySpeed").textContent = "-";
    document.getElementById("replayRpm").textContent = "-";
    document.getElementById("replayCoolant").textContent = "-";
    return;
  }

  document.getElementById("replayTimestamp").textContent = row.timestamp;
  document.getElementById("replaySpeed").textContent = row.speed_kph + " kph";
  document.getElementById("replayRpm").textContent = row.rpm;
  document.getElementById("replayCoolant").textContent = row.coolant_c + " °C";
}

async function loadFilteredAlerts() {
  if (!selectedSessionId) return;

  const severity = document.getElementById("severityFilter").value;
  const category = document.getElementById("categoryFilter").value;

  const res = await fetch(
    `/api/session/${selectedSessionId}/alerts?severity=${encodeURIComponent(severity)}&category=${encodeURIComponent(category)}`
  );
  const alerts = await res.json();

  const container = document.getElementById("alertsList");
  if (!alerts.length) {
    container.innerHTML = '<div class="alert-empty">No alerts match the current filters</div>';
    return;
  }

  container.innerHTML = alerts.map(alert => `
    <div class="alert-item ${alert.severity}">
      <div class="alert-time">${alert.timestamp}</div>
      <div class="alert-message">${alert.message}</div>
      <div>Severity: ${alert.severity}</div>
      <div>Category: ${alert.category}</div>
      <div>Telemetry ID: ${alert.telemetry_id}</div>
    </div>
  `).join("");
}

function setupAlertFilters() {
  document.getElementById("applyFiltersBtn").addEventListener("click", loadFilteredAlerts);
}

async function refreshDashboard() {
  try {
    await Promise.all([
      loadSessionMeta(),
      loadLatest(),
      loadHistory(),
      loadInsights(),
      loadCurrentSessionSummary(),
      loadRecentSessions()
    ]);
  } catch (error) {
    console.error("Dashboard refresh failed:", error);
    document.getElementById("systemStatus").textContent = "Offline / Error";
    document.getElementById("systemStatus").className = "";
    document.getElementById("systemStatus").style.color = "#f87171";
  }
}

setupTabs();
setupAlertFilters();
refreshDashboard();
setInterval(refreshDashboard, 1500);