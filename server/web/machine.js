let currentMachineId = new URLSearchParams(window.location.search).get("id");
let currentRange = "15m";
let loadChart = null;
let netChart = null;

function initCharts() {
  const commonOpts = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    scales: {
      x: { ticks: { color: "#64748b", maxTicksLimit: 8 }, grid: { color: "#1e293b" } },
      y: { ticks: { color: "#94a3b8" }, grid: { color: "#1e293b" }, beginAtZero: true }
    },
    plugins: { legend: { labels: { color: "#e2e8f0", boxWidth: 12 } } }
  };

  loadChart = new Chart(document.getElementById("loadChart"), {
    type: "line",
    data: {
      labels: [],
      datasets: [
        { label: "CPU %", data: [], borderColor: "#38bdf8", tension: 0.3, pointRadius: 0 },
        { label: "GPU %", data: [], borderColor: "#a855f7", tension: 0.3, pointRadius: 0 },
        { label: "RAM %", data: [], borderColor: "#22c55e", tension: 0.3, pointRadius: 0 }
      ]
    },
    options: { ...commonOpts, scales: { ...commonOpts.scales, y: { ...commonOpts.scales.y, max: 100 } } }
  });

  netChart = new Chart(document.getElementById("netChart"), {
    type: "line",
    data: {
      labels: [],
      datasets: [
        { label: "Download (Mbps)", data: [], borderColor: "#38bdf8", tension: 0.3, pointRadius: 0 },
        { label: "Upload (Mbps)", data: [], borderColor: "#f59e0b", tension: 0.3, pointRadius: 0 }
      ]
    },
    options: commonOpts
  });
}

document.querySelectorAll("#rangeGroup .btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#rangeGroup .btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    currentRange = btn.dataset.range;
    refreshMachinePage();
  });
});

document.getElementById("machineSelect").addEventListener("change", e => {
  currentMachineId = e.target.value;
  window.history.replaceState({}, "", `/machine?id=${encodeURIComponent(currentMachineId)}`);
  refreshMachinePage();
});

async function loadMachineSelector() {
  const res = await fetch("/api/machines");
  const data = await res.json();
  const select = document.getElementById("machineSelect");

  if (!data.machines.length) return;
  if (!currentMachineId) currentMachineId = data.machines[0].machine_id;

  select.innerHTML = data.machines.map(m =>
    `<option value="${m.machine_id}" ${m.machine_id === currentMachineId ? "selected" : ""}>${m.hostname} (${m.os})</option>`
  ).join("");
}

function formatUptime(sec) {
  if (!sec) return "—";
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return `${h} ч ${m} мин`;
}

async function refreshMachinePage() {
  if (!currentMachineId) return;
  try {
    const [detailRes, histRes, alertsRes] = await Promise.all([
      fetch(`/api/machines/${currentMachineId}`),
      fetch(`/api/machines/${currentMachineId}/history?range=${currentRange}`),
      fetch(`/api/alerts?machine_id=${currentMachineId}&limit=10`)
    ]);

    const detail = await detailRes.json();
    const hist = await histRes.json();
    const alertsData = await alertsRes.json();

    const badge = document.getElementById("machineStatusBadge");
    badge.className = `badge ${detail.online ? "online" : "offline"}`;
    badge.textContent = detail.online ? "ONLINE" : "OFFLINE";

    const hw = detail.hardware || {};
    const host = hw.host || {};
    const cpu = hw.cpu || {};
    const gpu = hw.gpu || {};
    const mem = hw.memory || {};
    const disk = hw.disk || {};

    document.getElementById("specsGrid").innerHTML = `
      <div class="spec-item"><span>ОС / Архитектура</span><strong>${detail.os || "—"}</strong></div>
      <div class="spec-item"><span>Процессор</span><strong>${cpu.model || host.processor || "—"} (${cpu.cores_logical || "?"} потоков)</strong></div>
      <div class="spec-item"><span>Видеокарта</span><strong>${gpu.available ? gpu.name : "Не обнаружена"}</strong></div>
      <div class="spec-item"><span>Оперативная память</span><strong>${mem.used_gb ?? "—"} / ${mem.total_gb ?? "—"} ГБ (${mem.percent ?? 0}%)</strong></div>
      <div class="spec-item"><span>Системный диск (${disk.device || "C:"})</span><strong>${disk.used_gb ?? "—"} / ${disk.total_gb ?? "—"} ГБ (${disk.percent ?? 0}%)</strong></div>
      <div class="spec-item"><span>Время работы (Uptime)</span><strong>${formatUptime(host.uptime_seconds)}</strong></div>
    `;

    const labels = hist.history.map(item => {
      const d = new Date(item.created_at);
      return currentRange === "24h"
        ? d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" })
        : d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    });

    loadChart.data.labels = labels;
    loadChart.data.datasets[0].data = hist.history.map(i => i.cpu?.usage_percent ?? 0);
    loadChart.data.datasets[1].data = hist.history.map(i => (i.gpu?.available ? i.gpu.usage_percent : null));
    loadChart.data.datasets[2].data = hist.history.map(i => i.memory?.percent ?? 0);
    loadChart.update();

    netChart.data.labels = labels;
    netChart.data.datasets[0].data = hist.history.map(i => i.network?.download_mb_s ?? 0);
    netChart.data.datasets[1].data = hist.history.map(i => i.network?.upload_mb_s ?? 0);
    netChart.update();

    const list = document.getElementById("machineAlertsList");
    if (!alertsData.alerts.length) {
      list.innerHTML = "<div style='color:#94a3b8; font-size:13px'>По этому узлу предупреждений не зафиксировано.</div>";
    } else {
      list.innerHTML = alertsData.alerts.map(a => `
        <div class="alert-item ${a.resolved ? "resolved" : ""}">
          <div>
            <div class="alert-meta">${new Date(a.created_at).toLocaleString("ru-RU")}</div>
            <div class="alert-reasons">${(a.reasons || []).join("; ")}</div>
          </div>
          ${!a.resolved ? `<button class="btn" onclick="resolveAlert('${a._id}')">Решено</button>` : ""}
        </div>
      `).join("");
    }

    document.getElementById("lastUpdate").textContent =
      "Обновлено: " + new Date().toLocaleTimeString("ru-RU");
  } catch (e) {
    console.error(e);
  }
}

async function resolveAlert(id) {
  await fetch(`/api/alerts/${id}/resolve`, { method: "POST" });
  refreshMachinePage();
}

(async () => {
  initCharts();
  await loadMachineSelector();
  await refreshMachinePage();
  setInterval(refreshMachinePage, 3000);
})();