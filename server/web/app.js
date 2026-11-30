let selectedMachineId = null;
let loadChart = null;
let netChart = null;

function initCharts() {
  const commonOpts = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    scales: {
      x: { ticks: { color: "#64748b", maxTicksLimit: 6 }, grid: { color: "#1e293b" } },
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
        { label: "Download (МБ/с)", data: [], borderColor: "#38bdf8", tension: 0.3, pointRadius: 0 },
        { label: "Upload (МБ/с)", data: [], borderColor: "#f59e0b", tension: 0.3, pointRadius: 0 }
      ]
    },
    options: commonOpts
  });
}

async function fetchMachines() {
  const res = await fetch("/api/machines");
  const data = await res.json();
  const grid = document.getElementById("machinesGrid");

  if (!data.machines.length) {
    grid.innerHTML = "<div style='color:#94a3b8'>Нет данных от агентов. Запустите agent/main.py и server/consumer.py.</div>";
    return;
  }

  if (!selectedMachineId) {
    selectedMachineId = data.machines[0].machine_id;
  }

  grid.innerHTML = data.machines.map(m => {
    const lm = m.latest_metrics || {};
    const cpu = lm.cpu ? `${lm.cpu.usage_percent.toFixed(0)}%` : "—";
    const gpu = (lm.gpu && lm.gpu.available && lm.gpu.usage_percent !== null) ? `${lm.gpu.usage_percent.toFixed(0)}%` : "—";
    const ram = lm.memory ? `${lm.memory.percent.toFixed(0)}%` : "—";
    const disk = lm.disk ? `${lm.disk.percent.toFixed(0)}%` : "—";
    const activeCls = m.machine_id === selectedMachineId ? "active" : "";

    return `
      <div class="machine-card ${activeCls}" onclick="selectMachine('${m.machine_id}', '${m.hostname}')">
        <div class="card-top">
          <span class="hostname">${m.hostname}</span>
          <span class="badge ${m.online ? 'online' : 'offline'}">${m.online ? 'ONLINE' : 'OFFLINE'}</span>
        </div>
        <div class="os-label">${m.os}</div>
        <div class="mini-stats">
          <div class="stat-box"><span>CPU</span><strong>${cpu}</strong></div>
          <div class="stat-box"><span>GPU</span><strong>${gpu}</strong></div>
          <div class="stat-box"><span>RAM</span><strong>${ram}</strong></div>
          <div class="stat-box"><span>DISK</span><strong>${disk}</strong></div>
        </div>
      </div>
    `;
  }).join("");

  const current = data.machines.find(m => m.machine_id === selectedMachineId);
  if (current) {
    document.getElementById("chartTitle").textContent = `Телеметрия: ${current.hostname}`;
  }
}

function selectMachine(id, hostname) {
  selectedMachineId = id;
  document.getElementById("chartTitle").textContent = `Телеметрия: ${hostname}`;
  refreshAll();
}

async function fetchHistory() {
  if (!selectedMachineId) return;
  const res = await fetch(`/api/machines/${selectedMachineId}/history?limit=40`);
  const data = await res.json();

  const labels = data.history.map(item => {
    const d = new Date(item.created_at);
    return d.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  });

  loadChart.data.labels = labels;
  loadChart.data.datasets[0].data = data.history.map(i => i.cpu?.usage_percent ?? 0);
  loadChart.data.datasets[1].data = data.history.map(i => (i.gpu?.available ? i.gpu.usage_percent : null));
  loadChart.data.datasets[2].data = data.history.map(i => i.memory?.percent ?? 0);
  loadChart.update();

  netChart.data.labels = labels;
  netChart.data.datasets[0].data = data.history.map(i => i.network?.download_mb_s ?? 0);
  netChart.data.datasets[1].data = data.history.map(i => i.network?.upload_mb_s ?? 0);
  netChart.update();
}

async function fetchAlerts() {
  const res = await fetch("/api/alerts?limit=25");
  const data = await res.json();
  const list = document.getElementById("alertsList");

  if (!data.alerts.length) {
    list.innerHTML = "<div style='color:#94a3b8; font-size:13px'>Предупреждений пока нет</div>";
    return;
  }

  list.innerHTML = data.alerts.map(a => {
    const timeStr = new Date(a.created_at).toLocaleTimeString("ru-RU");
    return `
      <div class="alert-item ${a.resolved ? 'resolved' : ''}">
        <div class="alert-head">
          <strong>${a.hostname}</strong>
          <span>${timeStr}</span>
        </div>
        <div class="alert-reasons">${(a.reasons || []).join("; ")}</div>
        ${!a.resolved ? `<button class="resolve-btn" onclick="resolveAlert('${a._id}')">Отметить решённым</button>` : ""}
      </div>
    `;
  }).join("");
}

async function resolveAlert(id) {
  await fetch(`/api/alerts/${id}/resolve`, { method: "POST" });
  fetchAlerts();
}

async function refreshAll() {
  try {
    await Promise.all([fetchMachines(), fetchHistory(), fetchAlerts()]);
    document.getElementById("lastUpdate").textContent =
      "Обновлено: " + new Date().toLocaleTimeString("ru-RU");
  } catch (e) {
    console.error(e);
  }
}

initCharts();
refreshAll();
setInterval(refreshAll, 3000);