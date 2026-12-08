/* Interactive Canvas Constellation + Hero Animated @graph + Typewriter + Showcase */

function initConstellation() {
  const canvas = document.getElementById("constellationCanvas");
  const ctx = canvas.getContext("2d");
  let W = (canvas.width = window.innerWidth);
  let H = (canvas.height = window.innerHeight);

  const mouse = { x: -9999, y: -9999 };
  window.addEventListener("mousemove", (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
  });
  window.addEventListener("resize", () => {
    W = canvas.width = window.innerWidth;
    H = canvas.height = window.innerHeight;
  });

  const palette = ["#38bdf8", "#a855f7", "#f59e0b", "#10b981"];
  const nodes = Array.from({ length: 68 }, (_, i) => ({
    x: Math.random() * W,
    y: Math.random() * H,
    vx: (Math.random() - 0.5) * 0.45,
    vy: (Math.random() - 0.5) * 0.45,
    r: 1.8 + Math.random() * 2.2,
    color: palette[i % palette.length],
  }));

  function frame() {
    ctx.clearRect(0, 0, W, H);

    for (let i = 0; i < nodes.length; i++) {
      const a = nodes[i];
      a.x += a.vx;
      a.y += a.vy;
      if (a.x < 0 || a.x > W) a.vx *= -1;
      if (a.y < 0 || a.y > H) a.vy *= -1;

      const mdx = a.x - mouse.x;
      const mdy = a.y - mouse.y;
      const mdist = Math.hypot(mdx, mdy);
      if (mdist < 140 && mdist > 1) {
        a.x += (mdx / mdist) * 1.1;
        a.y += (mdy / mdist) * 1.1;
      }

      for (let j = i + 1; j < nodes.length; j++) {
        const b = nodes[j];
        const dist = Math.hypot(a.x - b.x, a.y - b.y);
        if (dist < 145) {
          ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - dist / 145) * 0.16})`;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
      }

      ctx.fillStyle = a.color;
      ctx.globalAlpha = 0.7;
      ctx.beginPath();
      ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
    }

    requestAnimationFrame(frame);
  }
  frame();
}

function initHeroTilt() {
  const card = document.getElementById("heroTiltCard");
  if (!card) return;
  card.addEventListener("mousemove", (e) => {
    const r = card.getBoundingClientRect();
    const rx = ((e.clientY - r.top) / r.height - 0.5) * -9;
    const ry = ((e.clientX - r.left) / r.width - 0.5) * 11;
    card.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`;
  });
  card.addEventListener("mouseleave", () => {
    card.style.transform = "rotateX(0deg) rotateY(0deg)";
  });
}

function initHeroGraph() {
  const svg = document.getElementById("heroGraphSvg");
  if (!svg) return;

  const nodes = [
    { id: "hotel", x: 300, y: 195, label: "Hotel", sub: "Maison Métier", color: "#f59e0b" },
    { id: "site", x: 300, y: 55, label: "WebSite", sub: "maisonmetier.com", color: "#38bdf8" },
    { id: "page", x: 110, y: 120, label: "CollectionPage", sub: "#webpage", color: "#38bdf8" },
    { id: "faq", x: 105, y: 285, label: "FAQPage", sub: "9 Q&A Pairs", color: "#a855f7" },
    { id: "venue", x: 495, y: 120, label: "EventVenue", sub: "Salon Salon", color: "#a855f7" },
    { id: "gal", x: 490, y: 285, label: "ImageGallery", sub: "29 Photos", color: "#14b8a6" },
    { id: "bc", x: 300, y: 345, label: "BreadcrumbList", sub: "Home › Page", color: "#10b981" },
  ];

  const links = [
    ["site", "hotel"],
    ["page", "site"],
    ["page", "hotel"],
    ["page", "bc"],
    ["faq", "hotel"],
    ["venue", "hotel"],
    ["gal", "hotel"],
    ["gal", "site"],
  ];

  const pos = Object.fromEntries(nodes.map((n) => [n.id, n]));

  links.forEach(([s, t], idx) => {
    const a = pos[s];
    const b = pos[t];
    const cx = (a.x + b.x) / 2 + (idx % 2 === 0 ? 18 : -18);
    const cy = (a.y + b.y) / 2 - 18;
    const d = `M ${a.x} ${a.y} Q ${cx} ${cy} ${b.x} ${b.y}`;

    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "rgba(56, 189, 248, 0.35)");
    path.setAttribute("stroke-width", "1.6");
    path.setAttribute("stroke-dasharray", "6 6");
    svg.appendChild(path);

    const orb = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    orb.setAttribute("r", "3.5");
    orb.setAttribute("fill", b.color);
    const anim = document.createElementNS("http://www.w3.org/2000/svg", "animateMotion");
    anim.setAttribute("dur", `${2.2 + (idx % 3) * 0.6}s`);
    anim.setAttribute("repeatCount", "indefinite");
    anim.setAttribute("path", d);
    orb.appendChild(anim);
    svg.appendChild(orb);
  });

  nodes.forEach((n) => {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("transform", `translate(${n.x - 66}, ${n.y - 21})`);

    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("width", "132");
    rect.setAttribute("height", "42");
    rect.setAttribute("rx", "10");
    rect.setAttribute("fill", "#0c1424");
    rect.setAttribute("stroke", n.color);
    rect.setAttribute("stroke-width", "1.7");

    const t1 = document.createElementNS("http://www.w3.org/2000/svg", "text");
    t1.setAttribute("x", "66");
    t1.setAttribute("y", "16");
    t1.setAttribute("text-anchor", "middle");
    t1.setAttribute("fill", n.color);
    t1.setAttribute("font-size", "10.5");
    t1.setAttribute("font-weight", "700");
    t1.setAttribute("font-family", "JetBrains Mono, monospace");
    t1.textContent = n.label;

    const t2 = document.createElementNS("http://www.w3.org/2000/svg", "text");
    t2.setAttribute("x", "66");
    t2.setAttribute("y", "31");
    t2.setAttribute("text-anchor", "middle");
    t2.setAttribute("fill", "#e2e8f0");
    t2.setAttribute("font-size", "10.5");
    t2.setAttribute("font-family", "Inter, sans-serif");
    t2.textContent = n.sub;

    g.appendChild(rect);
    g.appendChild(t1);
    g.appendChild(t2);
    svg.appendChild(g);
  });
}

function initTypewriter() {
  const el = document.getElementById("typewriterCode");
  if (!el) return;
  const snippet = `{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Hotel",
      "@id": "https://maisonmetier.com/#hotel",
      "name": "Maison Métier",
      "award": "One MICHELIN Key",
      "numberOfRooms": 67,
      "potentialAction": { "@type": "ReserveAction" }
    }
  ]
}`;
  let idx = 0;
  function tick() {
    el.textContent = snippet.slice(0, idx) + (idx % 2 === 0 ? "▋" : "");
    idx++;
    if (idx > snippet.length) {
      setTimeout(() => {
        idx = 0;
        tick();
      }, 2800);
    } else {
      setTimeout(tick, 22);
    }
  }
  tick();
}

function initShowcase() {
  document.querySelectorAll(".sc-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".sc-tab").forEach((t) => t.classList.toggle("active", t === tab));
      document.querySelectorAll(".sc-panel").forEach((p) => p.classList.toggle("active", p.id === `sc-${tab.dataset.sc}`));
    });
  });

  const mockData = {
    amen: {
      title: "Amenities & Experiences Page Schema",
      url: "URL: https://maisonmetier.com/amenities-experiences/",
      code: `<script type="application/ld+json">\n{\n  "@context": "https://schema.org",\n  "@graph": [\n    { "@type": "WebSite", "@id": "https://maisonmetier.com/#website" },\n    { "@type": "Hotel", "name": "Maison Métier", "award": "One MICHELIN Key" },\n    { "@type": "CollectionPage", "mainEntity": { "@id": "...#hotel" } },\n    { "@type": "FAQPage", "mainEntity": [ /* 9 Verified FAQs */ ] }\n  ]\n}\n</script>`,
    },
    expl: {
      title: "Explore Page Schema",
      url: "URL: https://maisonmetier.com/explore-hotels-near-smoothie-king-center/",
      code: `<script type="application/ld+json">\n{\n  "@context": "https://schema.org",\n  "@graph": [\n    { "@type": "TouristAttraction", "name": "Explore New Orleans" },\n    { "@type": "ItemList", "numberOfItems": 7, "itemListElement": [ "Smoothie King Center", "Caesars Superdome", "French Quarter" ] }\n  ]\n}\n</script>`,
    },
    priv: {
      title: "Private Events Page Schema",
      url: "URL: https://maisonmetier.com/private-events/",
      code: `<script type="application/ld+json">\n{\n  "@context": "https://schema.org",\n  "@graph": [\n    { "@type": "EventVenue", "name": "Salon Salon", "sameAs": "https://salonsalonnola.com/" },\n    { "@type": "EventVenue", "name": "Board Room", "maximumAttendeeCapacity": 8, "floorSize": { "value": 175, "unitCode": "FTK" } }\n  ]\n}\n</script>`,
    },
    gal: {
      title: "Gallery Page Schema",
      url: "URL: https://maisonmetier.com/gallery/",
      code: `<script type="application/ld+json">\n{\n  "@context": "https://schema.org",\n  "@graph": [\n    { "@type": "CollectionPage", "mainEntity": { "@id": "...#gallery" } },\n    { "@type": "ImageGallery", "associatedMedia": [ /* 29 High-Res ImageObjects */ ] }\n  ]\n}\n</script>`,
    },
  };

  function setMock(k) {
    document.getElementById("mockDocTitle").textContent = mockData[k].title;
    document.getElementById("mockDocUrl").textContent = mockData[k].url;
    document.getElementById("mockDocCode").textContent = mockData[k].code;
  }
  setMock("amen");

  document.querySelectorAll(".mock-tab").forEach((mt) => {
    mt.addEventListener("click", () => {
      document.querySelectorAll(".mock-tab").forEach((x) => x.classList.toggle("active", x === mt));
      setMock(mt.dataset.mtab);
    });
  });

  // Animated Radar SVG in Showcase
  const rsvg = document.getElementById("showcaseRadarSvg");
  if (rsvg) {
    const cx = 190, cy = 160, R = 110;
    const labels = ["Syntax", "@id Graph", "NAP/Geo", "Rich Items", "Media", "Actions"];
    [0.25, 0.5, 0.75, 1].forEach((f) => {
      const pts = labels.map((_, i) => {
        const a = (2 * Math.PI * i) / 6 - Math.PI / 2;
        return `${cx + R * f * Math.cos(a)},${cy + R * f * Math.sin(a)}`;
      }).join(" ");
      const poly = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
      poly.setAttribute("points", pts);
      poly.setAttribute("fill", "none");
      poly.setAttribute("stroke", "rgba(148,163,184,0.2)");
      rsvg.appendChild(poly);
    });
    const valPts = labels.map((_, i) => {
      const a = (2 * Math.PI * i) / 6 - Math.PI / 2;
      const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
      t.setAttribute("x", cx + (R + 24) * Math.cos(a));
      t.setAttribute("y", cy + (R + 18) * Math.sin(a));
      t.setAttribute("text-anchor", "middle");
      t.setAttribute("fill", "#94a3b8");
      t.setAttribute("font-size", "11");
      t.textContent = labels[i];
      rsvg.appendChild(t);
      return `${cx + R * Math.cos(a)},${cy + R * Math.sin(a)}`;
    }).join(" ");
    const fillPoly = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    fillPoly.setAttribute("points", valPts);
    fillPoly.setAttribute("fill", "rgba(16, 185, 129, 0.22)");
    fillPoly.setAttribute("stroke", "#10b981");
    fillPoly.setAttribute("stroke-width", "2.2");
    rsvg.appendChild(fillPoly);
  }
}

function initScrollAndCounters() {
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((en) => {
      if (en.isIntersecting) en.target.classList.add("visible");
    });
  }, { threshold: 0.12 });
  document.querySelectorAll(".reveal").forEach((el) => observer.observe(el));

  document.querySelectorAll(".stat-val[data-count]").forEach((el) => {
    const target = parseInt(el.dataset.count, 10);
    const suffix = el.dataset.suffix || "";
    let cur = 0;
    const step = Math.max(1, Math.ceil(target / 35));
    const timer = setInterval(() => {
      cur = Math.min(target, cur + step);
      el.textContent = `${cur}${suffix}`;
      if (cur >= target) clearInterval(timer);
    }, 25);
  });
}

function initHeroForm() {
  document.querySelectorAll(".mini-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("heroUrlInput").value = btn.dataset.u;
    });
  });

  document.getElementById("heroQuickForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = document.getElementById("heroUrlInput").value.trim();
    if (!val) return;
    window.location.href = `/studio?urls=${encodeURIComponent(val)}`;
  });
}

initConstellation();
initHeroTilt();
initHeroGraph();
initTypewriter();
initShowcase();
initScrollAndCounters();
initHeroForm();
