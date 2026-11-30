let barChart = null;

function initBarChart() {
  barChart = new Chart(document.getElementById("alertsBarChart"), {
    type: "bar",
    data: {
      labels: [],
      datasets: [
        {
          label: "Количество инцидентов",
          data: [],
          backgroundColor: "rgba(239, 68, 68, 0.55)",
          borderColor: "#ef4444",
          borderWidth: 1,
          borderRadius: 6
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      scales: {
        x: { ticks: { color: "#94a3b8" }, grid: { display: false } },
        y: { ticks: { color: "#94a3b8", precision: 0 }, grid: { color: "#1e293b" }, beginAtZero: true }
      },
      plugins: { legend: { display: false } }
    }
  });
}

async function loadMachineFilter() {
  const res = await fetch("/api/machines");
  const data = await res.json();
  const select = document.getElementById("machineFilter");
  data.machines.forEach(m => {
    const opt = document.createElement("option");
    opt.value = m.machine_id;
    opt.textContent = m.hostname;
    select.appendChild(opt);
  });
}

async function refreshAlertsPage() {
  try {
    const machineId = document.getElementById("machineFilter").value;
    const onlyUnresolved = document.getElementById("onlyUnresolvedCheck").checked;

    const params = new URLSearchParams({ limit: "100" });
    if (machineId) params.set("machine_id", machineId);
    if (onlyUnresolved) params.set("only_unresolved", "true");

    const [statsRes, listRes] = await Promise.all([
      fetch("/api/alerts/stats"),
      fetch(`/api/alerts?${params.toString()}`)
    ]);

    const stats = await statsRes.json();
    const listData = await listRes.json();

    document.getElementById("statUnresolved").textContent = stats.unresolved;
    document.getElementById("statToday").textContent = stats.today;
    document.getElementById("statWeek").textContent = stats.week;
    document.getElementById("statMonth").textContent = stats.month;

    barChart.data.labels = stats.daily_chart.labels;
    barChart.data.datasets[0].data = stats.daily_chart.values;
    barChart.update();

    const list = document.getElementById("alertsList");
    if (!listData.alerts.length) {
      list.innerHTML = "<div style='color:#94a3b8; font-size:13px'>Предупреждений по выбранным условиям нет.</div>";
    } else {
      list.innerHTML = listData.alerts.map(a => `
        <div class="alert-item ${a.resolved ? "resolved" : ""}">
          <div>
            <div class="alert-meta">
              <strong>${a.hostname}</strong> • ${new Date(a.created_at).toLocaleString("ru-RU")}
            </div>
            <div class="alert-reasons">${(a.reasons || []).join("; ")}</div>
          </div>
          ${!a.resolved ? `<button class="btn" onclick="resolveAlert('${a._id}')">Отметить решённым</button>` : "<span style='font-size:12px; color:#64748b'>Решено</span>"}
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
  refreshAlertsPage();
}

document.getElementById("machineFilter").addEventListener("change", refreshAlertsPage);
document.getElementById("onlyUnresolvedCheck").addEventListener("change", refreshAlertsPage);

document.getElementById("resolveAllBtn").addEventListener("click", async () => {
  const machineId = document.getElementById("machineFilter").value;
  const query = machineId ? `?machine_id=${encodeURIComponent(machineId)}` : "";
  await fetch(`/api/alerts/resolve-all${query}`, { method: "POST" });
  refreshAlertsPage();
});

(async () => {
  initBarChart();
  await loadMachineFilter();
  await refreshAlertsPage();
  setInterval(refreshAlertsPage, 4000);
})();