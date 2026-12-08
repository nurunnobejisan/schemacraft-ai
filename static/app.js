const state = {
  analysis: null,
  activePageIndex: 0,
  activeView: "graph",
  graphLayout: "force", // force | tree | mesh
  expandSubEntities: true,
  selectedNodeId: null,
  hiddenTypes: new Set(),
  serpMode: "desktop",
  diffMode: false,
  zoom: 1,
  panX: 0,
  panY: 0,
  simPositions: new Map(),
  activeGraphData: { nodes: [], edges: [] },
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
  Question: "#c084fc",
  TouristAttraction: "#14b8a6",
  HotelRoom: "#fb7185",
  Suite: "#fb7185",
  Offer: "#2dd4bf",
  ImageObject: "#64748b",
  PostalAddress: "#94a3b8",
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

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.graphLayout = btn.dataset.layout;
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
      resetViewport();
      renderActiveGraph();
    });
  });

  el("expandChildrenToggle").addEventListener("change", (e) => {
    state.expandSubEntities = e.target.checked;
    renderActiveGraph();
  });

  el("zoomInBtn").addEventListener("click", () => setZoom(state.zoom * 1.18));
  el("zoomOutBtn").addEventListener("click", () => setZoom(state.zoom / 1.18));
  el("zoomResetBtn").addEventListener("click", () => {
    resetViewport();
    applySvgTransform();
  });

  setupSvgPanZoom();

  el("diffModeToggle").addEventListener("change", (e) => {
    state.diffMode = e.target.checked;
    renderCodeView(state.analysis?.pages[state.activePageIndex]);
  });

  document.querySelectorAll(".serp-mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.serpMode = btn.dataset.serp;
      document.querySelectorAll(".serp-mode-btn").forEach((b) => b.classList.toggle("active", b === btn));
      renderAuditView(state.analysis?.pages[state.activePageIndex]);
    });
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

  el("openValidatorBtn").addEventListener("click", () => el("validatorModal").classList.remove("hidden"));
  el("closeModalBtn").addEventListener("click", () => el("validatorModal").classList.add("hidden"));
  el("closeModalBackdrop").addEventListener("click", () => el("validatorModal").classList.add("hidden"));
  el("runSandboxBtn").addEventListener("click", runSandboxValidation);

  // Auto-launch if ?urls=... was passed from the landing page
  const params = new URLSearchParams(window.location.search);
  const prefill = params.get("urls");
  if (prefill && prefill.trim()) {
    el("urlsInput").value = prefill.split(",").map((s) => s.trim()).filter(Boolean).join("\n");
    await runAnalysis();
  }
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
    state.hiddenTypes.clear();
    resetViewport();

    el("emptyState").classList.add("hidden");
    el("workspace").classList.remove("hidden");
    renderSummary();
    renderPageTabs();
    renderActivePage();
    renderAnalytics();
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
  el("tabCounterPill").textContent = a.pages.length;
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
      resetViewport();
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

  renderCodeView(page);
  renderActiveGraph();
  renderAuditView(page);

  const defaultNode = state.activeGraphData.nodes.find((n) => ["Hotel", "Restaurant", "LocalBusiness"].includes(n.type)) || state.activeGraphData.nodes[0];
  if (defaultNode) inspectNode(defaultNode);
}

/* ---------- COMPLEX KNOWLEDGE GRAPH ENGINE ---------- */

function buildExpandedGraph(pages, expandSub) {
  const nodesMap = new Map();
  const edges = [];
  const edgeKeys = new Set();

  function addNode(node) {
    if (!nodesMap.has(node.id)) {
      nodesMap.set(node.id, node);
    }
  }
  function addEdge(source, target, label) {
    if (!source || !target || source === target) return;
    const key = `${source}|${target}|${label}`;
    if (!edgeKeys.has(key)) {
      edgeKeys.add(key);
      edges.push({ source, target, label });
    }
  }

  pages.forEach((page) => {
    page.graph_nodes.forEach((n) => addNode({ ...n, pageTitle: page.tab_title }));
    page.graph_edges.forEach((e) => addEdge(e.source, e.target, e.label));

    if (expandSub) {
      const graph = page.schema_obj["@graph"] || [];
      graph.forEach((rawNode) => {
        const parentId = rawNode["@id"];
        if (!parentId) return;

        // Expand FAQPage questions
        if (rawNode["@type"] === "FAQPage" && Array.isArray(rawNode.mainEntity)) {
          rawNode.mainEntity.slice(0, 6).forEach((q, qi) => {
            const qid = `${parentId}-q${qi + 1}`;
            addNode({
              id: qid,
              type: "Question",
              label: `Q${qi + 1}: ${q.name}`,
              name: q.name,
              data: q,
              isSub: true,
            });
            addEdge(parentId, qid, "mainEntity");
          });
        }

        // Expand ItemList (Rooms, Offers, Attractions)
        if (rawNode["@type"] === "ItemList" && Array.isArray(rawNode.itemListElement)) {
          rawNode.itemListElement.slice(0, 8).forEach((li, idx) => {
            const item = li.item;
            if (item && !item["@id"] && item["@type"]) {
              const sid = `${parentId}-item${idx + 1}`;
              const t = Array.isArray(item["@type"]) ? item["@type"][0] : item["@type"];
              addNode({
                id: sid,
                type: t,
                label: `${t}: ${item.name || idx + 1}`,
                name: item.name || `Item ${idx + 1}`,
                data: item,
                isSub: true,
              });
              addEdge(parentId, sid, `#${idx + 1}`);
            }
          });
        }

        // Expand ImageGallery media (cap at 6 representative thumbnails)
        if (rawNode["@type"] === "ImageGallery" && Array.isArray(rawNode.associatedMedia)) {
          rawNode.associatedMedia.slice(0, 6).forEach((img, idx) => {
            const iid = `${parentId}-img${idx + 1}`;
            addNode({
              id: iid,
              type: "ImageObject",
              label: `Image: ${img.name || idx + 1}`,
              name: img.name || `Photo ${idx + 1}`,
              data: img,
              isSub: true,
            });
            addEdge(parentId, iid, "media");
          });
        }

        // Expand PostalAddress
        if (rawNode.address && typeof rawNode.address === "object" && rawNode.address["@id"]) {
          const aid = rawNode.address["@id"];
          addNode({
            id: aid,
            type: "PostalAddress",
            label: `PostalAddress: ${rawNode.address.streetAddress || aid}`,
            name: rawNode.address.streetAddress || "Address",
            data: rawNode.address,
            isSub: true,
          });
          addEdge(parentId, aid, "address");
        }
      });
    }
  });

  const nodes = Array.from(nodesMap.values());
  const validIds = new Set(nodes.map((n) => n.id));
  return {
    nodes,
    edges: edges.filter((e) => validIds.has(e.source) && validIds.has(e.target)),
  };
}

function renderActiveGraph() {
  if (!state.analysis) return;
  const pages = state.graphLayout === "mesh"
    ? state.analysis.pages
    : [state.analysis.pages[state.activePageIndex]];

  const graphData = buildExpandedGraph(pages, state.expandSubEntities);
  state.activeGraphData = graphData;

  renderTypeFilters(graphData.nodes);
  computeGraphLayout(graphData.nodes, graphData.edges);
  drawSvgGraph(graphData.nodes, graphData.edges);
}

function renderTypeFilters(nodes) {
  const counts = {};
  nodes.forEach((n) => {
    counts[n.type] = (counts[n.type] || 0) + 1;
  });
  const bar = el("typeFilterBar");
  bar.innerHTML = "";
  Object.entries(counts).forEach(([t, cnt]) => {
    const pill = document.createElement("button");
    pill.type = "button";
    pill.className = `filter-pill ${state.hiddenTypes.has(t) ? "dim" : ""}`;
    pill.innerHTML = `<span class="filter-dot" style="background:${nodeColor(t)}"></span>${escapeHtml(t)} (${cnt})`;
    pill.addEventListener("click", () => {
      if (state.hiddenTypes.has(t)) state.hiddenTypes.delete(t);
      else state.hiddenTypes.add(t);
      renderTypeFilters(nodes);
      drawSvgGraph(state.activeGraphData.nodes, state.activeGraphData.edges);
    });
    bar.appendChild(pill);
  });
}

function computeGraphLayout(nodes, edges) {
  const W = 1000;
  const H = 600;
  state.simPositions.clear();

  if (state.graphLayout === "tree") {
    const tierOf = (t) => {
      if (t === "WebSite") return 0;
      if (["Hotel", "Restaurant", "LocalBusiness"].includes(t)) return 1;
      if (["WebPage", "CollectionPage", "AboutPage"].includes(t)) return 2;
      if (["BreadcrumbList", "ItemList", "FAQPage", "ImageGallery", "PostalAddress"].includes(t)) return 3;
      return 4;
    };
    const tiers = [[], [], [], [], []];
    nodes.forEach((n) => tiers[tierOf(n.type)].push(n));
    const activeTiers = tiers.filter((t) => t.length > 0);
    activeTiers.forEach((row, rIdx) => {
      const y = ((rIdx + 1) * H) / (activeTiers.length + 1);
      row.forEach((n, cIdx) => {
        const x = ((cIdx + 1) * W) / (row.length + 1);
        state.simPositions.set(n.id, { x, y });
      });
    });
    return;
  }

  // Force-directed simulation (deterministic seeding + 140 iterations)
  const pos = new Map();
  const vel = new Map();
  nodes.forEach((n, i) => {
    const isHub = ["Hotel", "Restaurant", "LocalBusiness"].includes(n.type);
    const angle = (2 * Math.PI * i) / Math.max(1, nodes.length);
    const r = isHub ? 0 : (n.isSub ? 235 : 145);
    pos.set(n.id, { x: W / 2 + r * Math.cos(angle), y: H / 2 + r * Math.sin(angle) });
    vel.set(n.id, { vx: 0, vy: 0 });
  });

  const repulseK = state.graphLayout === "mesh" ? 9500 : 7500;
  const springLen = state.graphLayout === "mesh" ? 145 : 130;

  for (let step = 0; step < 140; step++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = pos.get(nodes[i].id);
        const b = pos.get(nodes[j].id);
        let dx = b.x - a.x;
        let dy = b.y - a.y;
        let d2 = dx * dx + dy * dy + 25;
        let d = Math.sqrt(d2);
        const f = repulseK / d2;
        const fx = (f * dx) / d;
        const fy = (f * dy) / d;
        vel.get(nodes[i].id).vx -= fx;
        vel.get(nodes[i].id).vy -= fy;
        vel.get(nodes[j].id).vx += fx;
        vel.get(nodes[j].id).vy += fy;
      }
    }
    edges.forEach((e) => {
      const a = pos.get(e.source);
      const b = pos.get(e.target);
      if (!a || !b) return;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const d = Math.hypot(dx, dy) || 1;
      const force = (d - springLen) * 0.045;
      const fx = (force * dx) / d;
      const fy = (force * dy) / d;
      vel.get(e.source).vx += fx;
      vel.get(e.source).vy += fy;
      vel.get(e.target).vx -= fx;
      vel.get(e.target).vy -= fy;
    });
    nodes.forEach((n) => {
      const p = pos.get(n.id);
      const v = vel.get(n.id);
      // gentle gravity to center
      v.vx += (W / 2 - p.x) * 0.012;
      v.vy += (H / 2 - p.y) * 0.012;
      v.vx *= 0.82;
      v.vy *= 0.82;
      p.x = Math.max(85, Math.min(W - 85, p.x + v.vx));
      p.y = Math.max(45, Math.min(H - 45, p.y + v.vy));
    });
  }

  state.simPositions = pos;
}

function drawSvgGraph(allNodes, allEdges) {
  const svg = el("graphSvg");
  svg.innerHTML = "";

  const nodes = allNodes.filter((n) => !state.hiddenTypes.has(n.type));
  const visibleIds = new Set(nodes.map((n) => n.id));
  const edges = allEdges.filter((e) => visibleIds.has(e.source) && visibleIds.has(e.target));

  el("graphStatsHud").textContent = `${nodes.length} nodes • ${edges.length} edges (${state.graphLayout})`;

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
  marker.appendChild(createSvg("path", { d: "M 0 1 L 10 5 L 0 9 z", fill: "rgba(148,163,184,0.65)" }));
  defs.appendChild(marker);
  svg.appendChild(defs);

  const viewport = createSvg("g", { id: "graphViewport" });
  svg.appendChild(viewport);
  applySvgTransform();

  const edgeEls = [];
  edges.forEach((e) => {
    const p1 = state.simPositions.get(e.source);
    const p2 = state.simPositions.get(e.target);
    if (!p1 || !p2) return;

    const gEdge = createSvg("g");
    const line = createSvg("line", {
      class: "graph-edge",
      x1: p1.x,
      y1: p1.y,
      x2: p2.x,
      y2: p2.y,
      stroke: "rgba(148, 163, 184, 0.3)",
      "stroke-width": "1.3",
      "marker-end": "url(#arrow)",
    });
    const lbl = createSvg("text", {
      x: (p1.x + p2.x) / 2,
      y: (p1.y + p2.y) / 2 - 4,
      "text-anchor": "middle",
      fill: "#7c8ea6",
      "font-size": "9.5",
      "font-family": "JetBrains Mono, monospace",
    });
    lbl.textContent = e.label;
    gEdge.appendChild(line);
    gEdge.appendChild(lbl);
    viewport.appendChild(gEdge);
    edgeEls.push({ e, line, lbl });
  });

  const nodeEls = new Map();
  nodes.forEach((n) => {
    const pos = state.simPositions.get(n.id);
    const color = nodeColor(n.type);
    const shortName = n.name || n.id.split("#")[1] || n.label;
    const displaySub = shortName.length > 22 ? shortName.slice(0, 19) + "..." : shortName;
    const boxW = Math.min(185, Math.max(115, Math.max(n.type.length, displaySub.length) * 6.8 + 24));
    const boxH = n.isSub ? 34 : 40;

    const g = createSvg("g", {
      class: `graph-node ${state.selectedNodeId === n.id ? "selected" : ""}`,
      transform: `translate(${pos.x - boxW / 2}, ${pos.y - boxH / 2})`,
    });

    g.appendChild(createSvg("rect", {
      width: boxW,
      height: boxH,
      rx: n.isSub ? 8 : 10,
      fill: n.isSub ? "#0b111e" : "#101829",
      stroke: color,
      "stroke-width": n.isSub ? "1.2" : "1.7",
      "stroke-dasharray": n.isSub ? "3 2" : "none",
    }));

    const t1 = createSvg("text", {
      x: boxW / 2,
      y: n.isSub ? 13 : 15,
      "text-anchor": "middle",
      fill: color,
      "font-size": n.isSub ? "9.5" : "10.5",
      "font-weight": "700",
      "font-family": "JetBrains Mono, monospace",
    });
    t1.textContent = n.type;

    const t2 = createSvg("text", {
      x: boxW / 2,
      y: n.isSub ? 26 : 30,
      "text-anchor": "middle",
      fill: "#e2e8f0",
      "font-size": n.isSub ? "10" : "11",
      "font-family": "Inter, sans-serif",
    });
    t2.textContent = displaySub;

    g.appendChild(t1);
    g.appendChild(t2);
    viewport.appendChild(g);
    nodeEls.set(n.id, { g, boxW, boxH, node: n });

    // Drag + Click handling
    g.addEventListener("mousedown", (ev) => {
      ev.stopPropagation();
      const startX = ev.clientX;
      const startY = ev.clientY;
      const orig = { ...state.simPositions.get(n.id) };
      let dragged = false;

      const onMove = (mv) => {
        const dx = (mv.clientX - startX) / state.zoom;
        const dy = (mv.clientY - startY) / state.zoom;
        if (Math.hypot(dx, dy) > 3) dragged = true;
        const nx = orig.x + dx;
        const ny = orig.y + dy;
        state.simPositions.set(n.id, { x: nx, y: ny });
        g.setAttribute("transform", `translate(${nx - boxW / 2}, ${ny - boxH / 2})`);
        edgeEls.forEach(({ e, line, lbl }) => {
          if (e.source === n.id || e.target === n.id) {
            const p1 = state.simPositions.get(e.source);
            const p2 = state.simPositions.get(e.target);
            line.setAttribute("x1", p1.x);
            line.setAttribute("y1", p1.y);
            line.setAttribute("x2", p2.x);
            line.setAttribute("y2", p2.y);
            lbl.setAttribute("x", (p1.x + p2.x) / 2);
            lbl.setAttribute("y", (p1.y + p2.y) / 2 - 4);
          }
        });
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        if (!dragged) {
          state.selectedNodeId = n.id;
          highlightNeighborhood(n.id, nodeEls, edgeEls, edges);
          inspectNode(n);
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  });

  if (state.selectedNodeId && nodeEls.has(state.selectedNodeId)) {
    highlightNeighborhood(state.selectedNodeId, nodeEls, edgeEls, edges);
  }
}

function highlightNeighborhood(nodeId, nodeEls, edgeEls, edges) {
  const neighbors = new Set([nodeId]);
  edges.forEach((e) => {
    if (e.source === nodeId) neighbors.add(e.target);
    if (e.target === nodeId) neighbors.add(e.source);
  });

  nodeEls.forEach(({ g }, id) => {
    g.classList.toggle("selected", id === nodeId);
    g.classList.toggle("dimmed", !neighbors.has(id));
  });
  edgeEls.forEach(({ e, line }) => {
    const hit = e.source === nodeId || e.target === nodeId;
    line.classList.toggle("highlight", hit);
    line.classList.toggle("dimmed", !hit);
  });
}

function setupSvgPanZoom() {
  const svg = el("graphSvg");
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    setZoom(state.zoom * factor);
  }, { passive: false });

  svg.addEventListener("mousedown", (e) => {
    if (e.target.closest(".graph-node")) return;
    svg.classList.add("panning");
    const sx = e.clientX;
    const sy = e.clientY;
    const ox = state.panX;
    const oy = state.panY;
    const onMove = (mv) => {
      state.panX = ox + (mv.clientX - sx);
      state.panY = oy + (mv.clientY - sy);
      applySvgTransform();
    };
    const onUp = () => {
      svg.classList.remove("panning");
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });
}

function setZoom(z) {
  state.zoom = Math.max(0.45, Math.min(2.4, z));
  applySvgTransform();
}

function resetViewport() {
  state.zoom = 1;
  state.panX = 0;
  state.panY = 0;
}

function applySvgTransform() {
  const vp = el("graphViewport");
  if (!vp) return;
  vp.setAttribute("transform", `translate(${state.panX}, ${state.panY}) scale(${state.zoom})`);
}

/* ---------- ANALYTICS RADAR & MATRIX ---------- */

function renderAnalytics() {
  const a = state.analysis;
  const pages = a.pages;
  if (!pages.length) return;

  // Compute 6 radar dimensions (0..100)
  const syntaxScore = Math.round(pages.reduce((s, p) => s + (p.checks[0]?.passed ? 100 : 40), 0) / pages.length);
  const idScore = Math.round(pages.reduce((s, p) => s + (p.checks[2]?.passed ? 100 : 50), 0) / pages.length);
  const napScore = Math.round(pages.reduce((s, p) => s + (p.checks[4]?.passed ? 100 : 55), 0) / pages.length);
  const richScore = Math.round(pages.reduce((s, p) => s + (p.checks[5]?.passed ? 100 : 60), 0) / pages.length);
  const mediaScore = Math.round(pages.reduce((s, p) => {
    const g = p.schema_obj["@graph"] || [];
    const hasImg = g.some((n) => n.primaryImageOfPage || n.associatedMedia || n.image);
    return s + (hasImg ? 100 : 45);
  }, 0) / pages.length);
  const actionScore = Math.round(pages.reduce((s, p) => {
    const g = p.schema_obj["@graph"] || [];
    const hasAct = g.some((n) => n.potentialAction || n.contactPoint);
    return s + (hasAct ? 100 : 60);
  }, 0) / pages.length);

  const axes = [
    { label: "JSON Syntax", val: syntaxScore },
    { label: "@id Graph", val: idScore },
    { label: "NAP & Geo", val: napScore },
    { label: "Rich Entities", val: richScore },
    { label: "Media/Images", val: mediaScore },
    { label: "Actions/CTA", val: actionScore },
  ];

  drawRadarSvg(axes);
  el("radarLegend").innerHTML = axes
    .map((ax) => `<div class="radar-m-item"><span>${ax.label}</span><strong>${ax.val}%</strong></div>`)
    .join("");

  // Type distribution bars
  const typeCounts = {};
  pages.forEach((p) => {
    (p.schema_obj["@graph"] || []).forEach((n) => {
      const ts = Array.isArray(n["@type"]) ? n["@type"] : [n["@type"]];
      ts.forEach((t) => {
        if (t) typeCounts[t] = (typeCounts[t] || 0) + 1;
      });
    });
  });
  const sortedTypes = Object.entries(typeCounts).sort((x, y) => y[1] - x[1]);
  const maxCnt = Math.max(1, sortedTypes[0]?.[1] || 1);
  el("typeBarsList").innerHTML = sortedTypes
    .map(([t, cnt]) => `
      <div class="tbar-row">
        <div class="tbar-head"><span>${escapeHtml(t)}</span><span>${cnt}</span></div>
        <div class="tbar-track"><div class="tbar-fill" style="width:${(cnt / maxCnt) * 100}%; background:${nodeColor(t)}"></div></div>
      </div>
    `)
    .join("");

  // Coverage Matrix
  const cols = ["WebSite", "Hotel", "CollectionPage", "WebPage", "BreadcrumbList", "FAQPage", "EventVenue", "ImageGallery", "TouristAttraction", "HotelRoom", "Offer"];
  const activeCols = cols.filter((c) => pages.some((p) => p.generated_types.includes(c) || p.existing_types.includes(c)));
  let tableHtml = `<table class="matrix-table"><thead><tr><th>Page Tab</th>${activeCols.map((c) => `<th>${c}</th>`).join("")}<th>Score</th></tr></thead><tbody>`;
  pages.forEach((p) => {
    tableHtml += `<tr><td>${escapeHtml(p.tab_title)}</td>`;
    activeCols.forEach((c) => {
      const inGen = p.generated_types.includes(c);
      const inOld = p.existing_types.includes(c);
      if (inGen && inOld) tableHtml += `<td><span class="cell-hit">✓ Kept+</span></td>`;
      else if (inGen) tableHtml += `<td><span class="cell-hit">+ Added</span></td>`;
      else if (inOld) tableHtml += `<td><span class="cell-old">Old</span></td>`;
      else tableHtml += `<td><span class="cell-miss">—</span></td>`;
    });
    tableHtml += `<td><span class="score-pill">${p.score}</span></td></tr>`;
  });
  tableHtml += `</tbody></table>`;
  el("coverageMatrixWrap").innerHTML = tableHtml;
}

function drawRadarSvg(axes) {
  const svg = el("radarSvg");
  svg.innerHTML = "";
  const cx = 180;
  const cy = 160;
  const R = 105;

  [0.25, 0.5, 0.75, 1].forEach((rFrac) => {
    const pts = axes.map((_, i) => {
      const a = (2 * Math.PI * i) / axes.length - Math.PI / 2;
      return `${cx + R * rFrac * Math.cos(a)},${cy + R * rFrac * Math.sin(a)}`;
    }).join(" ");
    svg.appendChild(createSvg("polygon", {
      points: pts,
      fill: "none",
      stroke: "rgba(148, 163, 184, 0.18)",
      "stroke-width": "1",
    }));
  });

  const dataPts = [];
  axes.forEach((ax, i) => {
    const a = (2 * Math.PI * i) / axes.length - Math.PI / 2;
    const xEnd = cx + R * Math.cos(a);
    const yEnd = cy + R * Math.sin(a);
    svg.appendChild(createSvg("line", {
      x1: cx, y1: cy, x2: xEnd, y2: yEnd,
      stroke: "rgba(148, 163, 184, 0.18)", "stroke-width": "1",
    }));

    const lx = cx + (R + 24) * Math.cos(a);
    const ly = cy + (R + 18) * Math.sin(a);
    const lbl = createSvg("text", {
      x: lx, y: ly + 4,
      "text-anchor": "middle",
      fill: "#94a3b8",
      "font-size": "10.5",
      "font-family": "Inter, sans-serif",
    });
    lbl.textContent = ax.label;
    svg.appendChild(lbl);

    const frac = ax.val / 100;
    dataPts.push(`${cx + R * frac * Math.cos(a)},${cy + R * frac * Math.sin(a)}`);
  });

  svg.appendChild(createSvg("polygon", {
    points: dataPts.join(" "),
    fill: "rgba(56, 189, 248, 0.22)",
    stroke: "#38bdf8",
    "stroke-width": "2",
  }));
}

/* ---------- INSPECTOR & LIVE EDITOR ---------- */

function inspectNode(node) {
  const container = el("inspectorContent");
  const data = node.data || {};
  const outEdges = state.activeGraphData.edges.filter((e) => e.source === node.id);
  const inEdges = state.activeGraphData.edges.filter((e) => e.target === node.id);
  el("inspEdgeCount").textContent = `${outEdges.length + inEdges.length} links`;

  const topGraphNode = !node.isSub && (state.analysis?.pages[state.activePageIndex]?.schema_obj["@graph"] || []).find((n) => n["@id"] === node.id);

  let html = `
    <div class="insp-header">
      <div class="insp-type">@type: ${escapeHtml(JSON.stringify(data["@type"] || node.type))}</div>
      <div class="insp-id">${escapeHtml(node.id)}</div>
      <div class="insp-links">
        ${outEdges.map((e) => `<button class="insp-link-chip" data-jump="${escapeHtml(e.target)}">→ ${escapeHtml(e.label)}</button>`).join("")}
        ${inEdges.map((e) => `<button class="insp-link-chip" data-jump="${escapeHtml(e.source)}">← ${escapeHtml(e.label)}</button>`).join("")}
      </div>
    </div>
  `;

  if (topGraphNode) {
    html += `
      <div class="insp-edit-box">
        <strong style="font-size:11.5px;">Live Entity Editor</strong>
        <label>name</label>
        <input type="text" id="editNodeName" value="${escapeHtml(data.name || "")}" />
        <label>description</label>
        <textarea id="editNodeDesc" rows="3">${escapeHtml(data.description || "")}</textarea>
        <button id="applyNodeEditBtn" class="btn btn-primary btn-sm" style="margin-top:8px; width:100%;" type="button">Apply &amp; Re-Validate</button>
      </div>
    `;
  }

  Object.entries(data).forEach(([k, v]) => {
    if (k === "@type" || k === "@id") return;
    const formatted = typeof v === "object" ? JSON.stringify(v, null, 2) : String(v);
    html += `
      <div class="insp-prop">
        <div class="insp-key">${escapeHtml(k)}</div>
        <div class="insp-val">${escapeHtml(formatted.length > 480 ? formatted.slice(0, 480) + "\n..." : formatted)}</div>
      </div>
    `;
  });

  container.innerHTML = html;

  container.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = state.activeGraphData.nodes.find((x) => x.id === btn.dataset.jump);
      if (target) {
        state.selectedNodeId = target.id;
        renderActiveGraph();
        inspectNode(target);
      }
    });
  });

  const applyBtn = el("applyNodeEditBtn");
  if (applyBtn && topGraphNode) {
    applyBtn.addEventListener("click", async () => {
      const newName = el("editNodeName").value.trim();
      const newDesc = el("editNodeDesc").value.trim();
      if (newName) topGraphNode.name = newName;
      if (newDesc) topGraphNode.description = newDesc;

      const page = state.analysis.pages[state.activePageIndex];
      const jsonText = JSON.stringify(page.schema_obj, null, 2);
      page.script_html = `<script type="application/ld+json">\n${jsonText}\n</script>`;

      const vRes = await fetch("/api/validate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_jsonld: jsonText }),
      });
      const vData = await vRes.json();
      page.score = vData.score;
      page.checks = vData.checks;
      page.graph_nodes = vData.graph_nodes;
      page.graph_edges = vData.graph_edges;

      renderPageTabs();
      renderActivePage();
      renderAnalytics();
    });
  }
}

/* ---------- CODE & DIFF VIEW ---------- */

function highlightJsonHtml(text) {
  let escaped = escapeHtml(text);
  escaped = escaped.replace(/(&quot;[^&]*?&quot;)(\s*:)/g, '<span class="tok-key">$1</span>$2');
  escaped = escaped.replace(/:\s*(&quot;[^&]*?&quot;)/g, ': <span class="tok-str">$1</span>');
  escaped = escaped.replace(/:\s*(\d+(?:\.\d+)?)/g, ': <span class="tok-num">$1</span>');
  escaped = escaped.replace(/:\s*(true|false|null)/g, ': <span class="tok-bool">$1</span>');
  escaped = escaped.replace(/(&lt;\/?script[^&]*&gt;)/g, '<span class="tok-tag">$1</span>');
  return escaped;
}

function renderCodeView(page) {
  if (!page) return;
  el("codeSingleWrap").classList.toggle("hidden", state.diffMode);
  el("codeDiffWrap").classList.toggle("hidden", !state.diffMode);

  if (!state.diffMode) {
    el("codeBlock").innerHTML = highlightJsonHtml(page.script_html);
  } else {
    const existingText = page.existing_jsonld && page.existing_jsonld.length
      ? JSON.stringify(page.existing_jsonld, null, 2)
      : "// No existing JSON-LD detected on live page.";
    el("existingCodeBlock").innerHTML = highlightJsonHtml(existingText);
    el("generatedCodeBlock").innerHTML = highlightJsonHtml(page.script_html);
  }
}

/* ---------- RICH PREVIEW & AUDIT ---------- */

function renderAuditView(page) {
  if (!page) return;
  const graph = page.schema_obj["@graph"] || [];
  const bcNode = graph.find((n) => n["@type"] === "BreadcrumbList");
  const bcText = bcNode ? bcNode.itemListElement.map((i) => i.name).join("  ›  ") : page.canonical_url;

  const box = el("serpPreviewBox");
  box.className = `serp-preview-box ${state.serpMode}`;

  if (state.serpMode === "ai") {
    const biz = graph.find((n) => ["Hotel", "Restaurant", "LocalBusiness"].includes(n["@type"]));
    el("serpBreadcrumb").textContent = `AI Entity Summary • ${page.canonical_url}`;
    el("serpTitle").textContent = biz?.name || page.title;
    el("serpDesc").textContent = biz?.description || page.meta_description;
  } else {
    el("serpBreadcrumb").textContent = `${page.canonical_url}  (${bcText})`;
    el("serpTitle").textContent = page.title;
    el("serpDesc").textContent = page.meta_description || "Structured data enriched page description.";
  }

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

/* ---------- EXPORTS & SANDBOX ---------- */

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
