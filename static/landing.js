const savedTheme = localStorage.getItem("sc_theme") || "light";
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

// Neon scroll progress bar
window.addEventListener("scroll", () => {
  const bar = document.getElementById("scrollNeonBar");
  if (!bar) return;
  const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
  const pct = maxScroll > 0 ? Math.min(100, (window.scrollY / maxScroll) * 100) : 0;
  bar.style.width = `${pct}%`;
});

// Interactive Neural Constellation Canvas
(function initNeuralMesh() {
  const canvas = document.getElementById("neuralMeshCanvas");
  if (!canvas || !canvas.getContext) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const ctx = canvas.getContext("2d");
  const colors = ["#a8db22", "#10b981", "#38bdf8", "#6366f1"];
  const pointer = { x: -9999, y: -9999 };
  let width = 0;
  let height = 0;
  let nodes = [];

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = window.innerWidth;
    height = window.innerHeight;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const count = Math.min(48, Math.max(20, Math.floor((width * height) / 36000)));
    nodes = Array.from({ length: count }, (_, idx) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.45,
      vy: (Math.random() - 0.5) * 0.45,
      r: 1.8 + (idx % 3) * 0.7,
      color: colors[idx % colors.length],
    }));
  }

  window.addEventListener("resize", resize);
  window.addEventListener("mousemove", (e) => {
    pointer.x = e.clientX;
    pointer.y = e.clientY;
  });

  function frame() {
    ctx.clearRect(0, 0, width, height);
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      n.x += n.vx;
      n.y += n.vy;
      if (n.x < 0 || n.x > width) n.vx *= -1;
      if (n.y < 0 || n.y > height) n.vy *= -1;

      const mdx = pointer.x - n.x;
      const mdy = pointer.y - n.y;
      const mdist = Math.hypot(mdx, mdy);
      if (mdist < 160 && mdist > 1) {
        n.x -= (mdx / mdist) * 0.35;
        n.y -= (mdy / mdist) * 0.35;
      }

      for (let j = i + 1; j < nodes.length; j++) {
        const m = nodes[j];
        const dist = Math.hypot(n.x - m.x, n.y - m.y);
        if (dist < 145) {
          const alpha = (1 - dist / 145) * 0.24;
          ctx.strokeStyle = `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(n.x, n.y);
          ctx.lineTo(m.x, m.y);
          ctx.stroke();
        }
      }

      ctx.fillStyle = n.color;
      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
      ctx.fill();
    }
    requestAnimationFrame(frame);
  }

  resize();
  frame();
})();
