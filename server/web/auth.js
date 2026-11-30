(function () {
  const token = localStorage.getItem("jwt_token");
  if (!token) {
    window.location.href = "/login";
    return;
  }

  // Отображаем логин текущего пользователя в шапке, если есть элемент
  const userLabel = document.getElementById("currentUser");
  if (userLabel) {
    userLabel.textContent = localStorage.getItem("username") || "admin";
  }

  // Обработчик кнопки выхода
  const logoutBtn = document.getElementById("logoutBtn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", () => {
      localStorage.removeItem("jwt_token");
      localStorage.removeItem("username");
      window.location.href = "/login";
    });
  }

  // Перехватчик fetch для автоматической подстановки JWT в запросы к /api/
  const originalFetch = window.fetch.bind(window);
  window.fetch = async function (input, init = {}) {
    const url = typeof input === "string" ? input : input.url;

    if (url.startsWith("/api/") && !url.startsWith("/api/auth/login")) {
      const currentToken = localStorage.getItem("jwt_token");
      const headers = new Headers(init.headers || {});
      if (currentToken) {
        headers.set("Authorization", `Bearer ${currentToken}`);
      }
      init = { ...init, headers };
    }

    const response = await originalFetch(input, init);

    if (response.status === 401 && !url.startsWith("/api/auth/login")) {
      localStorage.removeItem("jwt_token");
      localStorage.removeItem("username");
      window.location.href = "/login";
    }

    return response;
  };
})();