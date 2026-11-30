let allMachines = [];
let currentFilter = "all";

document.querySelectorAll("#filterGroup .btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#filterGroup .btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    currentFilter = btn.dataset.filter;
    renderMachines();
  });
});

document.getElementById("searchInput").addEventListener("input", renderMachines);

function renderMachines() {
  const query = document.getElementById("searchInput").value.trim().toLowerCase();
  const grid = document.getElementById("machinesGrid");

  const filtered = allMachines.filter(m => {
    if (query && !m.hostname.toLowerCase().includes(query)) return false;
    if (currentFilter === "online" && !m.online) return false;
    if (currentFilter === "offline" && m.online) return false;
    if (currentFilter === "alerts" && !(m.active_alerts > 0)) return false;
    return true;
  });

  if (!filtered.length) {
    grid.innerHTML = "<div style='color:#94a3b8'>Узлы по выбранному фильтру не найдены.</div>";
    return;
  }

  grid.innerHTML = filtered.map(m => {
    const lm = m.latest_metrics || {};
    const cpu = lm.cpu ? `${lm.cpu.usage_percent.toFixed(0)}%` : "—";
    const gpu = (lm.gpu && lm.gpu.available && lm.gpu.usage_percent !== null) ? `${lm.gpu.usage_percent.toFixed(0)}%` : "—";
    const ram = lm.memory ? `${lm.memory.percent.toFixed(0)}%` : "—";
    const disk = lm.disk ? `${lm.disk.percent.toFixed(0)}%` : "—";
    const alertBadge = m.active_alerts > 0
      ? `<span class="badge alert-count">⚠ ${m.active_alerts}</span>`
      : "";

    return `
      <a href="/machine?id=${encodeURIComponent(m.machine_id)}" class="machine-card">
        <div class="card-top">
          <span class="hostname">${m.hostname}</span>
          <div>
            ${alertBadge}
            <span class="badge ${m.online ? 'online' : 'offline'}">${m.online ? 'ONLINE' : 'OFFLINE'}</span>
          </div>
        </div>
        <div class="os-label">${m.os}</div>
        <div class="mini-stats">
          <div class="stat-box"><span>CPU</span><strong>${cpu}</strong></div>
          <div class="stat-box"><span>GPU</span><strong>${gpu}</strong></div>
          <div class="stat-box"><span>RAM</span><strong>${ram}</strong></div>
          <div class="stat-box"><span>DISK</span><strong>${disk}</strong></div>
        </div>
      </a>
    `;
  }).join("");
}

async function refreshOverview() {
  try {
    const [ovRes, mRes] = await Promise.all([
      fetch("/api/overview"),
      fetch("/api/machines")
    ]);
    const ov = await ovRes.json();
    const mData = await mRes.json();

    document.getElementById("kpiTotal").textContent = ov.total_machines;
    document.getElementById("kpiOnline").textContent = ov.online_machines;
    document.getElementById("kpiOffline").textContent = ov.offline_machines;
    document.getElementById("kpiCpu").textContent = `${ov.avg_cpu_percent}%`;
    document.getElementById("kpiRam").textContent = `${ov.avg_ram_percent}%`;
    document.getElementById("kpiAlerts").textContent = ov.unresolved_alerts;

    allMachines = mData.machines;
    renderMachines();

    document.getElementById("lastUpdate").textContent =
      "Обновлено: " + new Date().toLocaleTimeString("ru-RU");
  } catch (e) {
    console.error(e);
  }
}

refreshOverview();
setInterval(refreshOverview, 3000);