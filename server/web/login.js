if (localStorage.getItem("jwt_token")) {
  window.location.href = "/";
}

document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("errorMsg");
  errEl.textContent = "";

  const username = document.getElementById("username").value;
  const password = document.getElementById("password").value;

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    const data = await res.json();
    if (!res.ok) {
      errEl.textContent = data.detail || "Ошибка входа";
      return;
    }

    localStorage.setItem("jwt_token", data.access_token);
    localStorage.setItem("username", data.username);
    window.location.href = "/";
  } catch (err) {
    errEl.textContent = "Нет связи с сервером";
  }
});