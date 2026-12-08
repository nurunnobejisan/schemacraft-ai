const state = {
  analysis: null,
  activePageIndex: 0,
  activeView: "graph",
  selectedNodeId: null,
};

const TYPE_COLORS = {
  Hotel: "#f59e0b",
  Restaurant: "#f59e0b",
  LocalBusiness: "#f59e0b",
  LodgingBusiness: "#f59e0b",
  WebSite: "#38bdf8",
  WebPage: "#38bdf8",
  CollectionPage: "#38bdf8",
  AboutPage: "#38bdf8",
  BreadcrumbList: "#10b981",
  ItemList: "#10b981",
  FAQPage: "#a855f7",
  EventVenue: "#a855f7",
  ImageGallery: "#a855f7",
  TouristAttraction: "#14b8a6",
  ImageObject: "#64748b",
};

function nodeColor(type) {
  return TYPE_COLORS[type] || "#a855f7";
}

function el(id) {
  return document.getElementById(id);
}

async function init() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const badge = el("gdocsStatusBadge");
    if (data.gdocs_available) {
      badge.textContent = "Google Docs CLI Ready";
      badge.classList.add("ok");
    } else {
      badge.textContent = "Google Docs CLI Unavailable";
    }
  } catch {
    el("gdocsStatusBadge").textContent = "API Offline";
  }

  document.querySelectorAll(".preset-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      el("urlsInput").value = btn.dataset.urls;
    });
  });

  el("analyzeForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await runAnalysis();
  });

  document.querySelectorAll(".view-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  el("copyScriptBtn").addEventListener("click", async () => {
    const page = state.analysis?.pages[state.activePageIndex];
    if (!page) return;
    await navigator.clipboard.writeText(page.script_html);
    el("copyScriptBtn").textContent = "Copied!";
    setTimeout(() => (el("copyScriptBtn").textContent = "Copy <script> Tag"), 1500);
  });

  el("exportGdocsBtn").addEventListener("click", exportGoogleDoc);
  el("exportMdBtn").addEventListener("click", exportMarkdown);
  el("exportJsonBtn").addEventListener("click", exportJsonBundle);

  // Sandbox modal
  el("openValidatorBtn").addEventListener("click", () => el("validatorModal").classList.remove("hidden"));
  el("closeModalBtn").addEventListener("click", () => el("validatorModal").classList.add("hidden"));
  el("closeModalBackdrop").addEventListener("click", () => el("validatorModal").classList.add("hidden"));
  el("runSandboxBtn").addEventListener("click", runSandboxValidation);
}

async function runAnalysis() {
  const urlsText = el("urlsInput").value.trim();
  if (!urlsText) return;

  el("errorBanner").classList.add("hidden");
  el("gdocsResultBanner").classList.add("hidden");
  el("analyzeBtn").disabled = true;
  el("analyzeSpinner").classList.remove("hidden");

  try {
    const res = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        urls_text: urlsText,
        entity_type: el("entityTypeSelect").value,
        max_pages: parseInt(el("maxPagesSelect").value, 10),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed");

    state.analysis = data;
    state.activePageIndex = 0;
    state.selectedNodeId = null;

    el("emptyState").classList.add("hidden");
    el("workspace").classList.remove("hidden");
    renderSummary();
    renderPageTabs();
    renderActivePage();
  } catch (err) {
    el("errorBanner").textContent = err.message;
    el("errorBanner").classList.remove("hidden");
  } finally {
    el("analyzeBtn").disabled = false;
    el("analyzeSpinner").classList.add("hidden");
  }
}

function renderSummary() {
  const a = state.analysis;
  const p = a.profile;
  el("entityTypeBadge").textContent = p.entity_type || "Hotel";
  if (p.awards && p.awards.length) {
    el("awardBadge").textContent = p.awards[0];
    el("awardBadge").classList.remove("hidden");
  } else {
    el("awardBadge").classList.add("hidden");
  }
  el("siteNameHeading").textContent = p.site_name || p.base_url;
  const addrParts = [p.address?.street, p.address?.city, p.address?.region, p.address?.postal_code].filter(Boolean);
  const metaParts = [addrParts.join(", "), p.telephone, p.number_of_rooms ? `${p.number_of_rooms} rooms` : ""].filter(Boolean);
  el("siteMetaLine").textContent = metaParts.join("  •  ") || p.base_url;

  el("avgScoreVal").textContent = a.average_score;
  el("avgScoreRing").style.setProperty("--pct", a.average_score);
  el("pagesCountVal").textContent = a.pages.length;
  el("nodesCountVal").textContent = a.total_nodes;
  el("deltaCountVal").textContent = `${a.total_existing_types} → ${a.total_generated_types}`;
}

function renderPageTabs() {
  const list = el("pageTabsList");
  list.innerHTML = "";
  state.analysis.pages.forEach((page, idx) => {
    const btn = document.createElement("button");
    btn.className = `page-tab-btn ${idx === state.activePageIndex ? "active" : ""}`;
    btn.innerHTML = `
      <div class="ptab-title">${escapeHtml(page.tab_title)}</div>
      <div class="ptab-meta">
        <span>${page.graph_nodes.length} nodes</span>
        <span class="score-pill">${page.score}/100</span>
      </div>
    `;
    btn.addEventListener("click", () => {
      state.activePageIndex = idx;
      state.selectedNodeId = null;
      renderPageTabs();
      renderActivePage();
    });
    list.appendChild(btn);
  });
}

function switchView(view) {
  state.activeView = view;
  document.querySelectorAll(".view-tab").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll(".stage-view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
}

function renderActivePage() {
  const page = state.analysis.pages[state.activePageIndex];
  if (!page) return;

  el("activeTabTitle").textContent = page.tab_title;
  el("activeCanonicalUrl").textContent = page.canonical_url;
  el("activeCanonicalUrl").href = page.canonical_url;

  if (page.redirected_from) {
    el("redirectNote").textContent = `301 from ${page.redirected_from}`;
    el("redirectNote").classList.remove("hidden");
  } else {
    el("redirectNote").classList.add("hidden");
  }

  // Code
  el("codeBlock").textContent = page.script_html;

  // Graph
  renderKnowledgeGraph(page);

  // Select primary or first node in inspector
  const defaultNode = page.graph_nodes.find((n) => n.type === "Hotel" || n.type === "Restaurant") || page.graph_nodes[0];
  if (defaultNode) inspectNode(defaultNode);

  // Rich Snippet & Audit
  renderAuditView(page);
}

function renderKnowledgeGraph(page) {
  const svg = el("graphSvg");
  svg.innerHTML = "";
  const nodes = page.graph_nodes;
  const edges = page.graph_edges;
  if (!nodes.length) return;

  const width = 900;
  const height = 520;
  const cx = width / 2;
  const cy = height / 2;

  // Place primary Hotel/Business node at center, others on an elliptical orbit
  const primaryIdx = Math.max(
    0,
    nodes.findIndex((n) => ["Hotel", "Restaurant", "LocalBusiness"].includes(n.type))
  );
  const positions = new Map();
  const others = nodes.filter((_, i) => i !== primaryIdx);

  positions.set(nodes[primaryIdx].id, { x: cx, y: cy });
  const rx = 310;
  const ry = 185;
  others.forEach((n, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, others.length) - Math.PI / 2;
    positions.set(n.id, {
      x: cx + rx * Math.cos(angle),
      y: cy + ry * Math.sin(angle),
    });
  });

  // Defs for arrow marker
  const defs = createSvg("defs");
  const marker = createSvg("marker", {
    id: "arrow",
    viewBox: "0 0 10 10",
    refX: "8",
    refY: "5",
    markerWidth: "6",
    markerHeight: "6",
    orient: "auto-start-reverse",
  });
  marker.appendChild(createSvg("path", { d: "M 0 1 L 10 5 L 0 9 z", fill: "rgba(148,163,184,0.55)" }));
  defs.appendChild(marker);
  svg.appendChild(defs);

  // Draw edges
  edges.forEach((e) => {
    const p1 = positions.get(e.source);
    const p2 = positions.get(e.target);
    if (!p1 || !p2) return;
    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const dist = Math.hypot(dx, dy) || 1;
    const pad = 42;
    const x1 = p1.x + (dx / dist) * pad;
    const y1 = p1.y + (dy / dist) * 20;
    const x2 = p2.x - (dx / dist) * pad;
    const y2 = p2.y - (dy / dist) * 20;

    svg.appendChild(createSvg("line", {
      x1, y1, x2, y2,
      stroke: "rgba(148, 163, 184, 0.35)",
      "stroke-width": "1.4",
      "marker-end": "url(#arrow)",
    }));

    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2 - 4;
    const lbl = createSvg("text", {
      x: mx,
      y: my,
      "text-anchor": "middle",
      fill: "#94a3b8",
      "font-size": "10",
      "font-family": "JetBrains Mono, monospace",
    });
    lbl.textContent = e.label;
    svg.appendChild(lbl);
  });

  // Draw nodes
  nodes.forEach((n) => {
    const pos = positions.get(n.id);
    const color = nodeColor(n.type);
    const boxW = Math.min(200, Math.max(130, n.label.length * 6.8 + 26));
    const boxH = 42;

    const g = createSvg("g", {
      class: `graph-node ${state.selectedNodeId === n.id ? "selected" : ""}`,
      transform: `translate(${pos.x - boxW / 2}, ${pos.y - boxH / 2})`,
    });

    g.appendChild(createSvg("rect", {
      width: boxW,
      height: boxH,
      rx: 10,
      fill: "#101726",
      stroke: color,
      "stroke-width": "1.6",
    }));

    const t1 = createSvg("text", {
      x: boxW / 2,
      y: 16,
      "text-anchor": "middle",
      fill: color,
      "font-size": "10.5",
      "font-weight": "700",
      "font-family": "JetBrains Mono, monospace",
    });
    t1.textContent = n.type;

    const shortName = n.name || n.id.split("#")[1] || n.label;
    const t2 = createSvg("text", {
      x: boxW / 2,
      y: 31,
      "text-anchor": "middle",
      fill: "#e2e8f0",
      "font-size": "11",
      "font-family": "Inter, sans-serif",
    });
    t2.textContent = shortName.length > 24 ? shortName.slice(0, 21) + "..." : shortName;

    g.appendChild(t1);
    g.appendChild(t2);
    g.addEventListener("click", () => {
      state.selectedNodeId = n.id;
      document.querySelectorAll(".graph-node").forEach((elNode) => elNode.classList.remove("selected"));
      g.classList.add("selected");
      inspectNode(n);
    });
    svg.appendChild(g);
  });
}

function inspectNode(node) {
  const container = el("inspectorContent");
  const data = node.data || {};
  let html = `
    <div class="insp-header">
      <div class="insp-type">@type: ${escapeHtml(JSON.stringify(data["@type"] || node.type))}</div>
      <div class="insp-id">${escapeHtml(node.id)}</div>
    </div>
  `;
  Object.entries(data).forEach(([k, v]) => {
    if (k === "@type" || k === "@id") return;
    const formatted = typeof v === "object" ? JSON.stringify(v, null, 2) : String(v);
    html += `
      <div class="insp-prop">
        <div class="insp-key">${escapeHtml(k)}</div>
        <div class="insp-val">${escapeHtml(formatted.length > 500 ? formatted.slice(0, 500) + "\n..." : formatted)}</div>
      </div>
    `;
  });
  container.innerHTML = html;
}

function renderAuditView(page) {
  const graph = page.schema_obj["@graph"] || [];
  const bcNode = graph.find((n) => n["@type"] === "BreadcrumbList");
  const bcText = bcNode
    ? bcNode.itemListElement.map((i) => i.name).join("  ›  ")
    : page.canonical_url;

  el("serpBreadcrumb").textContent = `${page.canonical_url}  (${bcText})`;
  el("serpTitle").textContent = page.title;
  el("serpDesc").textContent = page.meta_description || "Structured data enriched page description.";

  const chips = [];
  const biz = graph.find((n) => ["Hotel", "Restaurant", "LocalBusiness"].includes(n["@type"]));
  if (biz?.priceRange) chips.push(`Price: ${biz.priceRange}`);
  if (biz?.award) chips.push(`Award: ${Array.isArray(biz.award) ? biz.award[0] : biz.award}`);
  if (biz?.telephone) chips.push(`Tel: ${biz.telephone}`);
  if (biz?.numberOfRooms) chips.push(`${biz.numberOfRooms} Rooms`);

  el("serpChips").innerHTML = chips.map((c) => `<span class="serp-chip">${escapeHtml(c)}</span>`).join("");

  const faqNode = graph.find((n) => n["@type"] === "FAQPage");
  if (faqNode && Array.isArray(faqNode.mainEntity)) {
    el("serpFaqs").innerHTML = faqNode.mainEntity
      .slice(0, 4)
      .map((q) => `
        <div class="serp-faq-item">
          <div class="serp-faq-q">▾ ${escapeHtml(q.name)}</div>
          <div class="serp-faq-a">${escapeHtml((q.acceptedAnswer?.text || "").slice(0, 160))}...</div>
        </div>
      `)
      .join("");
  } else {
    el("serpFaqs").innerHTML = "";
  }

  el("existingTypesList").innerHTML = page.existing_types.length
    ? page.existing_types.map((t) => `<span class="type-chip">${escapeHtml(t)}</span>`).join("")
    : `<span class="type-chip">None detected</span>`;

  el("generatedTypesList").innerHTML = page.generated_types
    .map((t) => `<span class="type-chip new">${escapeHtml(t)}</span>`)
    .join("");

  el("checksList").innerHTML = page.checks
    .map((c) => `
      <div class="check-item">
        <span class="check-badge ${c.severity}">${c.severity.toUpperCase()}</span>
        <div>
          <div><strong>${escapeHtml(c.name)}</strong></div>
          <div style="color:var(--muted); margin-top:2px;">${escapeHtml(c.message)}</div>
        </div>
      </div>
    `)
    .join("");
}

async function exportGoogleDoc() {
  if (!state.analysis) return;
  el("exportGdocsBtn").disabled = true;
  el("gdocsSpinner").classList.remove("hidden");
  el("errorBanner").classList.add("hidden");

  try {
    const res = await fetch("/api/export/gdocs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: state.analysis }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Google Docs export failed");

    const banner = el("gdocsResultBanner");
    banner.innerHTML = `
      <div>
        <strong>Multi-Tab Google Doc Created:</strong>
        <a href="${escapeHtml(data.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(data.title)} ↗</a>
      </div>
      <div class="gdocs-tab-links">
        ${data.tabs.map((t) => `<a href="${escapeHtml(t.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(t.title)}</a>`).join("")}
      </div>
    `;
    banner.classList.remove("hidden");
  } catch (err) {
    el("errorBanner").textContent = err.message;
    el("errorBanner").classList.remove("hidden");
  } finally {
    el("exportGdocsBtn").disabled = false;
    el("gdocsSpinner").classList.add("hidden");
  }
}

async function exportMarkdown() {
  if (!state.analysis) return;
  const res = await fetch("/api/export/markdown", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ analysis: state.analysis }),
  });
  const md = await res.text();
  downloadFile(`${slugify(state.analysis.profile.site_name)}-schema-optimization.md`, md, "text/markdown");
}

function exportJsonBundle() {
  if (!state.analysis) return;
  const bundle = {
    site: state.analysis.profile,
    pages: state.analysis.pages.map((p) => ({
      tab_title: p.tab_title,
      url: p.canonical_url,
      score: p.score,
      schema: p.schema_obj,
    })),
  };
  downloadFile(
    `${slugify(state.analysis.profile.site_name)}-schemas.json`,
    JSON.stringify(bundle, null, 2),
    "application/json"
  );
}

async function runSandboxValidation() {
  const raw = el("sandboxInput").value;
  const res = await fetch("/api/validate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ raw_jsonld: raw }),
  });
  const data = await res.json();
  el("sandboxResults").innerHTML = `
    <div style="margin-bottom:10px;">
      <strong>Status:</strong> ${data.valid ? "✅ Valid JSON-LD" : "❌ Invalid JSON"}
      &nbsp;|&nbsp; <strong>Score:</strong> ${data.score}/100
      &nbsp;|&nbsp; <strong>Nodes:</strong> ${data.graph_nodes.length}
    </div>
    <div class="checks-list">
      ${data.checks.map((c) => `
        <div class="check-item">
          <span class="check-badge ${c.severity}">${c.severity.toUpperCase()}</span>
          <div><strong>${escapeHtml(c.name)}</strong>: ${escapeHtml(c.message)}</div>
        </div>
      `).join("")}
    </div>
  `;
}

function downloadFile(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function slugify(s) {
  return (s || "website").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function createSvg(tag, attrs = {}) {
  const elem = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => elem.setAttribute(k, v));
  return elem;
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
