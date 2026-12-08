const savedTheme = localStorage.getItem("sc_theme") || "dark";
document.documentElement.setAttribute("data-theme", savedTheme);

if (window.lucide && typeof window.lucide.createIcons === "function") {
  window.lucide.createIcons();
}

document.getElementById("landThemeBtn")?.addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "dark";
  const next = cur === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("sc_theme", next);
});

document.querySelectorAll(".hero-preset").forEach((btn) => {
  btn.addEventListener("click", () => {
    window.location.href = `/studio?urls=${encodeURIComponent(btn.dataset.u)}`;
  });
});

document.getElementById("heroQuickForm")?.addEventListener("submit", (e) => {
  e.preventDefault();
  const v = document.getElementById("heroUrlInput").value.trim();
  if (!v) {
    window.location.href = "/studio";
    return;
  }
  window.location.href = `/studio?urls=${encodeURIComponent(v)}`;
});
