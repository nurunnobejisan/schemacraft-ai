import {
  COLUMN_TYPES,
  SEEDED_ECOMMERCE_V1,
  SEEDED_ECOMMERCE_V1_1,
  computeSchemaDiff,
  generateJSONSchema,
  generatePrisma,
  generateSQL,
  parsePromptOrJsonToSchema,
  validateRelationalSchema,
  webAnalysisToDiagramSchema,
} from "/static/store.js";

const state = {
  activeProject: "ecommerce", // ecommerce | web
  version: "v1.1",
  dialect: "postgresql",
  theme: localStorage.getItem("sc_theme") || "light",
  schema: JSON.parse(JSON.stringify(SEEDED_ECOMMERCE_V1_1)),
  baselineSchema: JSON.parse(JSON.stringify(SEEDED_ECOMMERCE_V1)),
  webAnalysis: null,
  webSchema: null,

  history: [],
  future: [],

  selectedTableIds: new Set(["tbl_orders"]),
  selectedColumnId: "c_o_id",
  selectedRelationId: "rel_u_o",
  inspectorTab: "table", // table | column | relation | indexes
  dockTab: "prompt", // prompt | sql | prisma | jsonschema | diff | validation | logs

  treeSearch: "",
  activeTag: "all",

  zoom: 1,
  panX: 30,
  panY: 30,
  gridSnap: 20,

  gdocsAvailable: false,
  gdocsAuthenticated: false,
  gdocsStatusText: "",
  logs: [],
};

const el = (id) => document.getElementById(id);

function refreshIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

function addLog(msg) {
  const ts = new Date().toLocaleTimeString([], { hour12: false });
  state.logs.unshift(`[${ts}] ${msg}`);
  if (state.logs.length > 60) state.logs.pop();
  renderLogs();
}

function showToast(msg) {
  const stack = el("toastStack");
  const t = document.createElement("div");
  t.className = "sc-toast";
  t.innerHTML = `<span>${escapeHtml(msg)}</span>`;
  stack.appendChild(t);
  setTimeout(() => {
    t.style.opacity = "0";
    setTimeout(() => t.remove(), 160);
  }, 2600);
}

function pushUndoSnapshot() {
  state.history.push(JSON.stringify(state.schema));
  if (state.history.length > 40) state.history.shift();
  state.future = [];
  updateUndoRedoButtons();
}

function undo() {
  if (!state.history.length) return;
  state.future.push(JSON.stringify(state.schema));
  state.schema = JSON.parse(state.history.pop());
  updateUndoRedoButtons();
  renderAll();
  addLog("Undid last schema edit");
  showToast("Undid change");
}

function redo() {
  if (!state.future.length) return;
  state.history.push(JSON.stringify(state.schema));
  state.schema = JSON.parse(state.future.pop());
  updateUndoRedoButtons();
  renderAll();
  addLog("Redid schema edit");
  showToast("Redid change");
}

function updateUndoRedoButtons() {
  el("undoBtn").disabled = state.history.length === 0;
  el("redoBtn").disabled = state.future.length === 0;
}

/* ---------- INITIALIZATION ---------- */

async function init() {
  applyTheme(state.theme);
  addLog("Loaded seeded e-commerce schema (users, orders, products, payments, reviews)");

  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    state.gdocsAvailable = Boolean(data.gdocs_available);
    state.gdocsAuthenticated = Boolean(data.gdocs_authenticated);
    state.gdocsStatusText = data.gdocs_status || "";
    addLog(
      `API health OK (gdocs CLI: ${
        !state.gdocsAvailable ? "unavailable" : state.gdocsAuthenticated ? "authenticated" : "login required"
      })`,
    );
  } catch {
    addLog("API health check offline — local relational mode active");
  }

  bindTopbar();
  bindSidebar();
  bindCanvasEvents();
  bindInspectorTabs();
  bindDock();
  bindKeyboardShortcuts();

  renderAll();
  refreshIcons();

  // Support ?urls=... from landing page
  const params = new URLSearchParams(window.location.search);
  const prefill = params.get("urls");
  if (prefill && prefill.trim()) {
    const urls = prefill.split(",").map((s) => s.trim()).filter(Boolean).join("\n");
    el("aiPromptInput").value = urls;
    switchDockTab("prompt");
    await handleGenerate(false);
  }
}

function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("sc_theme", theme);
}

/* ---------- TOP BAR & DRAWERS ---------- */

function bindTopbar() {
  el("themeToggleBtn").addEventListener("click", () => {
    applyTheme(state.theme === "dark" ? "light" : "dark");
    showToast(`Theme: ${state.theme}`);
  });

  el("undoBtn").addEventListener("click", undo);
  el("redoBtn").addEventListener("click", redo);

  el("versionSelect").addEventListener("change", (e) => loadVersion(e.target.value));
  el("dialectSelect").addEventListener("change", (e) => {
    state.dialect = e.target.value;
    renderDockOutputs();
    addLog(`Switched SQL dialect -> ${state.dialect}`);
    showToast(`Dialect: ${state.dialect}`);
  });

  el("toggleSidebarBtn").addEventListener("click", () => togglePanel("sidebar"));
  el("toggleInspectorBtn").addEventListener("click", () => togglePanel("inspector"));
  el("toggleDockBtn").addEventListener("click", () => togglePanel("dock"));
  el("drawerBackdrop").addEventListener("click", closeMobileDrawers);

  el("cmdPaletteTrigger").addEventListener("click", openCommandPalette);
  el("cmdPaletteBackdrop").addEventListener("click", (e) => {
    if (e.target === el("cmdPaletteBackdrop")) closeCommandPalette();
  });
  el("cmdSearchInput").addEventListener("input", renderCommandResults);

  el("exportBtn").addEventListener("click", openExportDialog);
  el("shareBtn").addEventListener("click", openShareDialog);
  el("closeExportDialogBtn").addEventListener("click", () => el("exportBackdrop").classList.add("hidden"));
  el("exportBackdrop").addEventListener("click", (e) => {
    if (e.target === el("exportBackdrop")) el("exportBackdrop").classList.add("hidden");
  });
}

function togglePanel(which) {
  const isMobile = window.innerWidth <= 1024;
  if (which === "sidebar") {
    if (isMobile) {
      el("leftSidebar").classList.toggle("open-mobile");
      el("drawerBackdrop").classList.toggle("hidden", !el("leftSidebar").classList.contains("open-mobile"));
    } else {
      el("leftSidebar").classList.toggle("collapsed");
    }
  } else if (which === "inspector") {
    if (isMobile) {
      el("rightInspector").classList.toggle("open-mobile");
      el("drawerBackdrop").classList.toggle("hidden", !el("rightInspector").classList.contains("open-mobile"));
    } else {
      el("rightInspector").classList.toggle("collapsed");
    }
  } else if (which === "dock") {
    el("bottomDock").classList.toggle("collapsed");
  }
}

function closeMobileDrawers() {
  el("leftSidebar").classList.remove("open-mobile");
  el("rightInspector").classList.remove("open-mobile");
  el("drawerBackdrop").classList.add("hidden");
}

function loadVersion(ver) {
  state.version = ver;
  el("versionSelect").value = ver;
  if (state.activeProject === "ecommerce") {
    pushUndoSnapshot();
    state.schema = JSON.parse(JSON.stringify(ver === "v1.0" ? SEEDED_ECOMMERCE_V1 : SEEDED_ECOMMERCE_V1_1));
    state.selectedTableIds = new Set([state.schema.tables[0]?.id].filter(Boolean));
    renderAll();
    addLog(`Loaded schema version ${ver}`);
    showToast(`Version ${ver}`);
  }
}

/* ---------- LEFT SIDEBAR ---------- */

function bindSidebar() {
  el("projectList").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-proj]");
    if (!btn) return;
    const proj = btn.dataset.proj;
    if (proj === "web" && !state.webSchema) {
      switchDockTab("prompt");
      el("aiPromptInput").focus();
      showToast("Paste a website URL in AI Prompt to crawl");
      return;
    }
    state.activeProject = proj;
    if (proj === "ecommerce") {
      state.schema = JSON.parse(JSON.stringify(state.version === "v1.0" ? SEEDED_ECOMMERCE_V1 : SEEDED_ECOMMERCE_V1_1));
    } else if (proj === "web" && state.webSchema) {
      state.schema = JSON.parse(JSON.stringify(state.webSchema));
    }
    state.selectedTableIds = new Set([state.schema.tables[0]?.id].filter(Boolean));
    renderAll();
  });

  el("sidebarVersionList").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-ver]");
    if (btn) loadVersion(btn.dataset.ver);
  });

  el("treeSearchInput").addEventListener("input", (e) => {
    state.treeSearch = e.target.value.toLowerCase();
    renderTableTree();
  });

  el("addTableBtn").addEventListener("click", () => {
    pushUndoSnapshot();
    const idx = state.schema.tables.length + 1;
    const tid = `tbl_new_${Date.now() % 10000}`;
    const newTbl = {
      id: tid,
      name: `new_table_${idx}`,
      tag: "core",
      x: 120 + (idx % 3) * 280,
      y: 100 + Math.floor(idx / 3) * 240,
      description: "New relational table.",
      columns: [
        { id: `c_${tid}_id`, name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
      ],
      indexes: [],
    };
    state.schema.tables.push(newTbl);
    state.selectedTableIds = new Set([tid]);
    state.selectedColumnId = newTbl.columns[0].id;
    renderAll();
    focusTableOnCanvas(tid);
    addLog(`Created table "${newTbl.name}"`);
    showToast(`Added ${newTbl.name}`);
  });
}

function renderSidebar() {
  el("projectNameDisplay").textContent = state.schema.name || "commerce-core";
  document.querySelectorAll("[data-proj]").forEach((b) => b.classList.toggle("active", b.dataset.proj === state.activeProject));
  document.querySelectorAll("[data-ver]").forEach((b) => b.classList.toggle("active", b.dataset.ver === state.version));
  if (state.webAnalysis) {
    el("webProjectLabel").textContent = state.webAnalysis.profile.site_name || "website-@graph";
    el("webProjectCount").textContent = String(state.webSchema?.tables?.length || 0);
  }

  // Tag filters
  const tags = ["all", ...new Set(state.schema.tables.map((t) => t.tag).filter(Boolean))];
  const tagRow = el("tagFilterRow");
  tagRow.innerHTML = tags
    .map((t) => `<button type="button" class="tag-pill ${state.activeTag === t ? "active" : ""}" data-tag="${escapeHtml(t)}">${escapeHtml(t)}</button>`)
    .join("");
  tagRow.querySelectorAll("[data-tag]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTag = btn.dataset.tag;
      renderSidebar();
    });
  });

  renderTableTree();
}

function renderTableTree() {
  const tree = el("tableTree");
  const filtered = state.schema.tables.filter((t) => {
    const matchTag = state.activeTag === "all" || t.tag === state.activeTag;
    const matchSearch = !state.treeSearch || t.name.toLowerCase().includes(state.treeSearch) || t.columns.some((c) => c.name.toLowerCase().includes(state.treeSearch));
    return matchTag && matchSearch;
  });

  if (!filtered.length) {
    tree.innerHTML = `<div style="padding:12px;color:var(--text-muted);font-size:12px;">No matching tables</div>`;
    return;
  }

  tree.innerHTML = filtered
    .map((t) => {
      const active = state.selectedTableIds.has(t.id);
      return `
        <button type="button" class="tree-node ${active ? "active" : ""}" data-tid="${escapeHtml(t.id)}">
          <i data-lucide="table-2" class="icon icon-sm"></i>
          <span class="truncate">${escapeHtml(t.name)}</span>
          <span class="sc-badge">${t.columns.length}</span>
        </button>
      `;
    })
    .join("");

  tree.querySelectorAll("[data-tid]").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectTable(btn.dataset.tid, false);
      focusTableOnCanvas(btn.dataset.tid);
    });
  });
  refreshIcons();
}

/* ---------- CENTER ER DIAGRAM CANVAS ---------- */

function bindCanvasEvents() {
  const vp = el("canvasViewport");

  el("zoomInBtn").addEventListener("click", () => setZoom(state.zoom * 1.15));
  el("zoomOutBtn").addEventListener("click", () => setZoom(state.zoom / 1.15));
  el("zoomFitBtn").addEventListener("click", fitCanvas);
  el("autoLayoutBtn").addEventListener("click", autoLayoutTables);

  vp.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.08 : 0.92;
    setZoom(state.zoom * factor);
  }, { passive: false });

  // Panning or Shift+Marquee multi-select
  vp.addEventListener("mousedown", (e) => {
    if (e.target.closest(".er-table-node")) return;
    if (e.shiftKey) {
      const rect = vp.getBoundingClientRect();
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const box = el("marqueeBox");
      box.classList.remove("hidden");

      const onMove = (mv) => {
        const cx = mv.clientX - rect.left;
        const cy = mv.clientY - rect.top;
        const left = Math.min(sx, cx);
        const top = Math.min(sy, cy);
        const width = Math.abs(cx - sx);
        const height = Math.abs(cy - sy);
        Object.assign(box.style, { left: `${left}px`, top: `${top}px`, width: `${width}px`, height: `${height}px` });
      };

      const onUp = (upEv) => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        box.classList.add("hidden");
        const cx = upEv.clientX - rect.left;
        const cy = upEv.clientY - rect.top;
        const wx1 = (Math.min(sx, cx) - state.panX) / state.zoom;
        const wy1 = (Math.min(sy, cy) - state.panY) / state.zoom;
        const wx2 = (Math.max(sx, cx) - state.panX) / state.zoom;
        const wy2 = (Math.max(sy, cy) - state.panY) / state.zoom;
        const hits = state.schema.tables.filter((t) => t.x + 248 >= wx1 && t.x <= wx2 && t.y + 180 >= wy1 && t.y <= wy2).map((t) => t.id);
        if (hits.length) {
          state.selectedTableIds = new Set(hits);
          renderAll();
        }
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
      return;
    }

    vp.classList.add("panning");
    const sx = e.clientX;
    const sy = e.clientY;
    const ox = state.panX;
    const oy = state.panY;

    const onMove = (mv) => {
      state.panX = ox + (mv.clientX - sx);
      state.panY = oy + (mv.clientY - sy);
      applyCanvasTransform();
    };
    const onUp = () => {
      vp.classList.remove("panning");
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });
}

function setZoom(z) {
  state.zoom = Math.max(0.45, Math.min(1.8, z));
  applyCanvasTransform();
}

function applyCanvasTransform() {
  el("canvasWorld").style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom})`;
  el("zoomReadout").textContent = `${Math.round(state.zoom * 100)}%`;
  renderMinimap();
}

function fitCanvas() {
  if (!state.schema.tables.length) return;
  const xs = state.schema.tables.map((t) => t.x);
  const ys = state.schema.tables.map((t) => t.y);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const maxX = Math.max(...xs) + 260;
  const maxY = Math.max(...ys) + 220;
  const vp = el("canvasPane").getBoundingClientRect();
  const scale = Math.min(1.1, Math.max(0.55, Math.min((vp.width - 80) / (maxX - minX || 1), (vp.height - 80) / (maxY - minY || 1))));
  state.zoom = scale;
  state.panX = 40 - minX * scale;
  state.panY = 40 - minY * scale;
  applyCanvasTransform();
}

function focusTableOnCanvas(tableId) {
  const tbl = state.schema.tables.find((t) => t.id === tableId);
  if (!tbl) return;
  const vp = el("canvasPane").getBoundingClientRect();
  state.panX = vp.width / 2 - (tbl.x + 124) * state.zoom;
  state.panY = vp.height / 2 - (tbl.y + 90) * state.zoom;
  applyCanvasTransform();
}

function autoLayoutTables() {
  pushUndoSnapshot();
  const cols = Math.max(2, Math.ceil(Math.sqrt(state.schema.tables.length)));
  state.schema.tables.forEach((t, idx) => {
    t.x = 60 + (idx % cols) * 320;
    t.y = 60 + Math.floor(idx / cols) * 280;
  });
  renderCanvas();
  fitCanvas();
  addLog("Applied auto-layout grid");
  showToast("Auto-layout applied");
}

function selectTable(tableId, additive = false) {
  if (additive) {
    if (state.selectedTableIds.has(tableId) && state.selectedTableIds.size > 1) {
      state.selectedTableIds.delete(tableId);
    } else {
      state.selectedTableIds.add(tableId);
    }
  } else {
    state.selectedTableIds = new Set([tableId]);
  }
  const tbl = state.schema.tables.find((t) => t.id === tableId);
  if (tbl && !tbl.columns.some((c) => c.id === state.selectedColumnId)) {
    state.selectedColumnId = tbl.columns[0]?.id || null;
  }
  renderCanvas();
  renderSidebar();
  renderInspector();
}

function renderCanvas() {
  const layer = el("nodesLayer");
  layer.innerHTML = "";

  el("canvasStatsBadge").textContent = `${state.schema.tables.length} tables • ${(state.schema.relations || []).length} relations`;
  if (state.selectedTableIds.size > 1) {
    el("multiSelectBadge").textContent = `${state.selectedTableIds.size} selected`;
    el("multiSelectBadge").classList.remove("hidden");
  } else {
    el("multiSelectBadge").classList.add("hidden");
  }

  state.schema.tables.forEach((tbl) => {
    const card = document.createElement("div");
    card.className = `er-table-node ${state.selectedTableIds.has(tbl.id) ? "selected" : ""}`;
    card.style.left = `${tbl.x}px`;
    card.style.top = `${tbl.y}px`;
    card.dataset.tid = tbl.id;

    const colsHtml = tbl.columns
      .map((c) => {
        const badges = [];
        if (c.pk) badges.push(`<span class="sc-badge sc-badge-solid">PK</span>`);
        if (c.fk) badges.push(`<span class="sc-badge sc-badge-accent">FK</span>`);
        if (c.unique && !c.pk) badges.push(`<span class="sc-badge">UQ</span>`);
        if (c.nullable) badges.push(`<span class="sc-badge">?</span>`);
        return `
          <div class="er-col-row ${state.selectedColumnId === c.id ? "selected" : ""}" data-col="${escapeHtml(c.id)}">
            <div class="er-col-left">
              ${badges.join("")}
              <span class="er-col-name truncate">${escapeHtml(c.name)}</span>
            </div>
            <div class="er-col-right">
              <span class="er-type-chip">${escapeHtml(c.type)}</span>
            </div>
          </div>
        `;
      })
      .join("");

    card.innerHTML = `
      <div class="er-table-head">
        <div class="er-table-title">
          <i data-lucide="table-2" class="icon icon-sm"></i>
          <span class="truncate">${escapeHtml(tbl.name)}</span>
        </div>
        <span class="sc-badge">${tbl.columns.length}</span>
      </div>
      <div class="er-table-cols">${colsHtml}</div>
    `;

    card.querySelectorAll("[data-col]").forEach((row) => {
      row.addEventListener("click", (ev) => {
        ev.stopPropagation();
        state.selectedTableIds = new Set([tbl.id]);
        state.selectedColumnId = row.dataset.col;
        state.inspectorTab = "column";
        renderCanvas();
        renderSidebar();
        renderInspector();
      });
    });

    card.addEventListener("mousedown", (ev) => {
      if (ev.target.closest("[data-col]")) return;
      ev.stopPropagation();
      if (ev.shiftKey) {
        selectTable(tbl.id, true);
        return;
      }
      if (!state.selectedTableIds.has(tbl.id)) {
        selectTable(tbl.id, false);
      }
      const startX = ev.clientX;
      const startY = ev.clientY;
      const movingIds = Array.from(state.selectedTableIds);
      const origins = new Map(movingIds.map((id) => {
        const t = state.schema.tables.find((x) => x.id === id);
        return [id, { x: t.x, y: t.y }];
      }));
      let moved = false;

      const onMove = (mv) => {
        const dx = (mv.clientX - startX) / state.zoom;
        const dy = (mv.clientY - startY) / state.zoom;
        if (Math.hypot(dx, dy) > 3 && !moved) {
          moved = true;
          pushUndoSnapshot();
        }
        movingIds.forEach((id) => {
          const t = state.schema.tables.find((x) => x.id === id);
          const o = origins.get(id);
          if (!t || !o) return;
          t.x = Math.max(20, Math.round((o.x + dx) / state.gridSnap) * state.gridSnap);
          t.y = Math.max(20, Math.round((o.y + dy) / state.gridSnap) * state.gridSnap);
          const nodeEl = layer.querySelector(`[data-tid="${CSS.escape(id)}"]`);
          if (nodeEl) {
            nodeEl.style.left = `${t.x}px`;
            nodeEl.style.top = `${t.y}px`;
          }
        });
        renderEdges();
        renderMinimap();
      };

      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });

    layer.appendChild(card);
  });

  renderEdges();
  applyCanvasTransform();
  refreshIcons();
}

function renderEdges() {
  const svg = el("edgesSvg");
  svg.innerHTML = "";
  const nodeW = 248;

  (state.schema.relations || []).forEach((rel) => {
    const src = state.schema.tables.find((t) => t.id === rel.sourceTable);
    const dst = state.schema.tables.find((t) => t.id === rel.targetTable);
    if (!src || !dst) return;

    const srcH = 36 + src.columns.length * 22;
    const dstH = 36 + dst.columns.length * 22;

    const srcRight = src.x + nodeW;
    const dstRight = dst.x + nodeW;
    let x1, y1, x2, y2;
    if (srcRight < dst.x) {
      x1 = srcRight;
      x2 = dst.x;
    } else if (dstRight < src.x) {
      x1 = src.x;
      x2 = dstRight;
    } else {
      x1 = srcRight;
      x2 = dstRight;
    }
    y1 = src.y + srcH / 2;
    y2 = dst.y + dstH / 2;

    // Smooth-step orthogonal path
    const midX = x1 === x2 ? x1 + 40 : (x1 + x2) / 2;
    const d = `M ${x1} ${y1} L ${midX} ${y1} L ${midX} ${y2} L ${x2} ${y2}`;

    const isSel = state.selectedRelationId === rel.id || state.selectedTableIds.has(src.id) || state.selectedTableIds.has(dst.id);
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    path.setAttribute("class", `er-edge-path ${isSel ? "selected" : ""}`);
    svg.appendChild(path);

    // Cardinality marker pill
    const mx = midX;
    const my = (y1 + y2) / 2;
    const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    rect.setAttribute("x", mx - 16);
    rect.setAttribute("y", my - 9);
    rect.setAttribute("width", 32);
    rect.setAttribute("height", 18);
    rect.setAttribute("rx", 4);
    rect.setAttribute("class", "er-edge-label-bg");
    svg.appendChild(rect);

    const txt = document.createElementNS("http://www.w3.org/2000/svg", "text");
    txt.setAttribute("x", mx);
    txt.setAttribute("y", my + 3.5);
    txt.setAttribute("text-anchor", "middle");
    txt.setAttribute("class", "er-edge-label");
    txt.textContent = rel.cardinality || "1:N";
    svg.appendChild(txt);
  });
}

function renderMinimap() {
  const msvg = el("minimapSvg");
  msvg.innerHTML = "";
  state.schema.tables.forEach((t) => {
    const r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    r.setAttribute("x", t.x);
    r.setAttribute("y", t.y);
    r.setAttribute("width", 248);
    r.setAttribute("height", 36 + t.columns.length * 22);
    r.setAttribute("rx", 8);
    r.setAttribute("fill", state.selectedTableIds.has(t.id) ? "var(--accent)" : "var(--border-strong)");
    msvg.appendChild(r);
  });

  const pane = el("canvasPane").getBoundingClientRect();
  const mm = el("minimap").getBoundingClientRect();
  if (!mm.width) return;
  const sx = mm.width / 1200;
  const sy = mm.height / 760;
  const vx = (-state.panX / state.zoom) * sx;
  const vy = (-state.panY / state.zoom) * sy;
  const vw = (pane.width / state.zoom) * sx;
  const vh = (pane.height / state.zoom) * sy;
  Object.assign(el("minimapViewport").style, {
    left: `${Math.max(0, vx)}px`,
    top: `${Math.max(0, vy)}px`,
    width: `${Math.min(mm.width, vw)}px`,
    height: `${Math.min(mm.height, vh)}px`,
  });
}

/* ---------- RIGHT INSPECTOR (Table | Column | Relation | Indexes) ---------- */

function bindInspectorTabs() {
  el("rightInspector").querySelectorAll("[data-insp]").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.inspectorTab = tab.dataset.insp;
      renderInspector();
    });
  });
}

function renderInspector() {
  el("rightInspector").querySelectorAll("[data-insp]").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.insp === state.inspectorTab);
  });

  const body = el("inspectorBody");
  const primaryId = Array.from(state.selectedTableIds)[0];
  const tbl = state.schema.tables.find((t) => t.id === primaryId);

  if (!tbl) {
    body.innerHTML = `<div style="color:var(--text-muted);font-size:12px;">Select a table on the canvas to inspect or edit.</div>`;
    return;
  }

  if (state.inspectorTab === "table") {
    body.innerHTML = `
      <div class="insp-group">
        <div class="section-label">Table Properties</div>
        <label class="field-lbl">Table Name</label>
        <input id="inspTableName" class="sc-input mono" type="text" value="${escapeHtml(tbl.name)}" />
        <label class="field-lbl">Tag / Domain</label>
        <input id="inspTableTag" class="sc-input mono" type="text" value="${escapeHtml(tbl.tag || "")}" />
        <label class="field-lbl">Description</label>
        <textarea id="inspTableDesc" class="sc-textarea" rows="3">${escapeHtml(tbl.description || "")}</textarea>
      </div>
      <div class="insp-group">
        <div class="insp-row">
          <span class="section-label" style="margin:0;">Columns (${tbl.columns.length})</span>
          <button id="inspAddColBtn" class="sc-btn sc-btn-sm" type="button">+ Add Column</button>
        </div>
        ${tbl.columns.map((c) => `
          <div class="insp-row" style="padding:3px 0;">
            <span class="mono" style="font-size:12px;">${escapeHtml(c.name)}</span>
            <span class="sc-badge">${escapeHtml(c.type)}</span>
          </div>
        `).join("")}
      </div>
      <button id="inspDeleteTableBtn" class="sc-btn" type="button">Delete Table</button>
    `;

    el("inspTableName").addEventListener("change", (e) => {
      pushUndoSnapshot();
      tbl.name = e.target.value.trim() || tbl.name;
      renderAll();
    });
    el("inspTableTag").addEventListener("change", (e) => {
      pushUndoSnapshot();
      tbl.tag = e.target.value.trim();
      renderSidebar();
    });
    el("inspTableDesc").addEventListener("change", (e) => {
      pushUndoSnapshot();
      tbl.description = e.target.value;
      renderDockOutputs();
    });
    el("inspAddColBtn").addEventListener("click", () => {
      pushUndoSnapshot();
      const cid = `c_${tbl.id}_${Date.now() % 10000}`;
      tbl.columns.push({ id: cid, name: `col_${tbl.columns.length + 1}`, type: "varchar(255)", pk: false, fk: false, unique: false, nullable: true, default: "" });
      state.selectedColumnId = cid;
      state.inspectorTab = "column";
      renderAll();
    });
    el("inspDeleteTableBtn").addEventListener("click", () => {
      pushUndoSnapshot();
      state.schema.tables = state.schema.tables.filter((t) => t.id !== tbl.id);
      state.schema.relations = (state.schema.relations || []).filter((r) => r.sourceTable !== tbl.id && r.targetTable !== tbl.id);
      state.selectedTableIds = new Set([state.schema.tables[0]?.id].filter(Boolean));
      renderAll();
      showToast(`Removed ${tbl.name}`);
    });
  } else if (state.inspectorTab === "column") {
    const col = tbl.columns.find((c) => c.id === state.selectedColumnId) || tbl.columns[0];
    if (!col) {
      body.innerHTML = `<div style="color:var(--text-muted);">No columns in ${escapeHtml(tbl.name)}.</div>`;
      return;
    }
    state.selectedColumnId = col.id;
    const typeOpts = Array.from(new Set([...COLUMN_TYPES, col.type]));

    body.innerHTML = `
      <div class="insp-group">
        <div class="section-label">Active Column</div>
        <select id="inspColPicker" class="sc-select mono">
          ${tbl.columns.map((c) => `<option value="${escapeHtml(c.id)}" ${c.id === col.id ? "selected" : ""}>${escapeHtml(tbl.name)}.${escapeHtml(c.name)}</option>`).join("")}
        </select>
        <label class="field-lbl">Column Name</label>
        <input id="inspColName" class="sc-input mono" type="text" value="${escapeHtml(col.name)}" />
        <label class="field-lbl">Data Type</label>
        <select id="inspColType" class="sc-select mono">
          ${typeOpts.map((tp) => `<option value="${escapeHtml(tp)}" ${tp === col.type ? "selected" : ""}>${escapeHtml(tp)}</option>`).join("")}
        </select>
        <label class="field-lbl">Default Value</label>
        <input id="inspColDef" class="sc-input mono" type="text" value="${escapeHtml(col.default || "")}" placeholder="e.g. now(), 0, 'active'" />
      </div>
      <div class="insp-group">
        <div class="section-label">Constraints</div>
        <div class="toggles-grid">
          <label class="sc-checkbox"><input type="checkbox" id="chkPk" ${col.pk ? "checked" : ""}/> Primary Key</label>
          <label class="sc-checkbox"><input type="checkbox" id="chkFk" ${col.fk ? "checked" : ""}/> Foreign Key</label>
          <label class="sc-checkbox"><input type="checkbox" id="chkUq" ${col.unique ? "checked" : ""}/> Unique</label>
          <label class="sc-checkbox"><input type="checkbox" id="chkNull" ${col.nullable ? "checked" : ""}/> Nullable</label>
        </div>
      </div>
      <button id="inspDelColBtn" class="sc-btn" type="button">Delete Column</button>
    `;

    el("inspColPicker").addEventListener("change", (e) => {
      state.selectedColumnId = e.target.value;
      renderCanvas();
      renderInspector();
    });
    el("inspColName").addEventListener("change", (e) => {
      pushUndoSnapshot();
      col.name = e.target.value.trim() || col.name;
      renderAll();
    });
    el("inspColType").addEventListener("change", (e) => {
      pushUndoSnapshot();
      col.type = e.target.value;
      renderAll();
    });
    el("inspColDef").addEventListener("change", (e) => {
      pushUndoSnapshot();
      col.default = e.target.value;
      renderDockOutputs();
    });
    [["chkPk", "pk"], ["chkFk", "fk"], ["chkUq", "unique"], ["chkNull", "nullable"]].forEach(([id, prop]) => {
      el(id).addEventListener("change", (e) => {
        pushUndoSnapshot();
        col[prop] = e.target.checked;
        renderAll();
      });
    });
    el("inspDelColBtn").addEventListener("click", () => {
      pushUndoSnapshot();
      tbl.columns = tbl.columns.filter((c) => c.id !== col.id);
      state.selectedColumnId = tbl.columns[0]?.id || null;
      renderAll();
    });
  } else if (state.inspectorTab === "relation") {
    const rels = (state.schema.relations || []).filter((r) => r.sourceTable === tbl.id || r.targetTable === tbl.id);
    body.innerHTML = `
      <div class="insp-group">
        <div class="insp-row">
          <span class="section-label" style="margin:0;">Relations (${rels.length})</span>
          <button id="addRelBtn" class="sc-btn sc-btn-sm" type="button">+ Add Relation</button>
        </div>
        ${rels.map((r) => {
          const s = state.schema.tables.find((t) => t.id === r.sourceTable)?.name || r.sourceTable;
          const d = state.schema.tables.find((t) => t.id === r.targetTable)?.name || r.targetTable;
          return `
            <div class="insp-card">
              <div class="insp-row">
                <span class="mono" style="font-size:11.5px;">${escapeHtml(s)}.${escapeHtml(r.sourceCol)} → ${escapeHtml(d)}.${escapeHtml(r.targetCol)}</span>
                <span class="sc-badge">${escapeHtml(r.cardinality)}</span>
              </div>
              <div class="insp-row">
                <select class="sc-select rel-card-sel" data-rid="${escapeHtml(r.id)}">
                  ${["1:1", "1:N", "N:M"].map((c) => `<option value="${c}" ${r.cardinality === c ? "selected" : ""}>${c}</option>`).join("")}
                </select>
                <button class="sc-btn sc-btn-sm del-rel-btn" data-rid="${escapeHtml(r.id)}" type="button">Remove</button>
              </div>
            </div>
          `;
        }).join("") || `<div style="color:var(--text-muted);font-size:12px;">No relations on ${escapeHtml(tbl.name)}.</div>`}
      </div>
    `;
    body.querySelectorAll(".rel-card-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        pushUndoSnapshot();
        const r = state.schema.relations.find((x) => x.id === sel.dataset.rid);
        if (r) r.cardinality = e.target.value;
        renderEdges();
        renderDockOutputs();
      });
    });
    body.querySelectorAll(".del-rel-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        pushUndoSnapshot();
        state.schema.relations = state.schema.relations.filter((x) => x.id !== btn.dataset.rid);
        renderAll();
      });
    });
    el("addRelBtn").addEventListener("click", () => {
      const other = state.schema.tables.find((t) => t.id !== tbl.id);
      if (!other) return;
      pushUndoSnapshot();
      state.schema.relations.push({
        id: `rel_${Date.now() % 10000}`,
        sourceTable: tbl.id,
        sourceCol: tbl.columns[0]?.name || "id",
        targetTable: other.id,
        targetCol: other.columns[0]?.name || "id",
        cardinality: "1:N",
        onDelete: "CASCADE",
      });
      renderAll();
    });
  } else if (state.inspectorTab === "indexes") {
    const indexes = tbl.indexes || [];
    body.innerHTML = `
      <div class="insp-group">
        <div class="insp-row">
          <span class="section-label" style="margin:0;">Indexes (${indexes.length})</span>
          <button id="addIdxBtn" class="sc-btn sc-btn-sm" type="button">+ Add Index</button>
        </div>
        ${indexes.map((ix) => `
          <div class="insp-card">
            <div class="insp-row">
              <span class="mono" style="font-size:12px;">${escapeHtml(ix.name)}</span>
              ${ix.unique ? `<span class="sc-badge">UNIQUE</span>` : ""}
            </div>
            <div class="mono" style="font-size:11px;color:var(--text-muted);">(${escapeHtml(ix.columns.join(", "))})</div>
          </div>
        `).join("") || `<div style="color:var(--text-muted);font-size:12px;">No indexes defined.</div>`}
      </div>
    `;
    el("addIdxBtn").addEventListener("click", () => {
      pushUndoSnapshot();
      tbl.indexes = tbl.indexes || [];
      const colName = tbl.columns[0]?.name || "id";
      tbl.indexes.push({ id: `idx_${Date.now() % 10000}`, name: `idx_${tbl.name}_${colName}`, columns: [colName], unique: false });
      renderAll();
    });
  }
}

/* ---------- BOTTOM DOCK & RESIZER ---------- */

function bindDock() {
  el("bottomDock").querySelectorAll("[data-dock]").forEach((tab) => {
    tab.addEventListener("click", () => switchDockTab(tab.dataset.dock));
  });

  // Resizable drag handle
  const resizer = el("dockResizer");
  const dock = el("bottomDock");
  resizer.addEventListener("mousedown", (e) => {
    e.preventDefault();
    const startY = e.clientY;
    const startH = dock.getBoundingClientRect().height;
    const onMove = (mv) => {
      const nextH = Math.max(120, Math.min(window.innerHeight * 0.65, startH + (startY - mv.clientY)));
      dock.style.height = `${nextH}px`;
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  // Prompt chips
  document.querySelectorAll(".prompt-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      el("aiPromptInput").value = chip.dataset.prompt;
    });
  });

  el("promptGenerateBtn").addEventListener("click", () => handleGenerate(false));
  el("promptRefineBtn").addEventListener("click", () => handleGenerate(true));

  el("dockCopyBtn").addEventListener("click", async () => {
    const text = getActiveDockText();
    await navigator.clipboard.writeText(text);
    showToast("Copied output to clipboard");
  });

  el("dockDownloadBtn").addEventListener("click", () => {
    const extMap = { sql: "sql", prisma: "prisma", jsonschema: "json" };
    const ext = extMap[state.dockTab] || "txt";
    downloadFile(`${state.schema.name}.${ext}`, getActiveDockText(), "text/plain");
  });

  el("dockFormatBtn").addEventListener("click", () => {
    renderDockOutputs();
    showToast("Formatted output");
  });
}

function switchDockTab(name) {
  state.dockTab = name;
  el("bottomDock").classList.remove("collapsed");
  el("bottomDock").querySelectorAll("[data-dock]").forEach((t) => t.classList.toggle("active", t.dataset.dock === name));
  el("bottomDock").querySelectorAll(".dock-panel").forEach((p) => p.classList.toggle("active", p.id === `dock-${name}`));
  const isCode = ["sql", "prisma", "jsonschema"].includes(name);
  el("dockCodeControls").classList.toggle("hidden", !isCode);
}

function getActiveDockText() {
  if (state.dockTab === "sql") return generateSQL(state.schema, state.dialect);
  if (state.dockTab === "prisma") return generatePrisma(state.schema, state.dialect);
  if (state.dockTab === "jsonschema") return generateJSONSchema(state.schema, state.activeProject === "web" ? state.webAnalysis : null);
  return "";
}

async function handleGenerate(isRefine) {
  const raw = el("aiPromptInput").value.trim();
  if (!raw) {
    showToast("Enter a prompt, JSON, or website URL");
    return;
  }

  const mode = el("promptModelSelect").value;
  const looksLikeUrl = /^https?:\/\//i.test(raw) || raw.split(/\s+/).some((tok) => /\.(com|org|net|io|co)\b/i.test(tok));
  const statusEl = el("promptStreamStatus");

  if (mode === "web" || (mode === "auto" && looksLikeUrl)) {
    statusEl.textContent = "Starting background crawl job...";
    el("canvasPane")?.classList.add("scanning");
    addLog(`POST /api/crawl (${raw.split(/\n/).length} input line(s))`);
    try {
      const startRes = await fetch("/api/crawl", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ urls_text: raw, entity_type: "auto", max_pages: 12 }),
      });
      const startData = await startRes.json();
      if (!startRes.ok) throw new Error(startData.detail || "Failed to start crawl job");

      const jobId = startData.job_id;
      state.activeJobId = jobId;
      statusEl.textContent = `Job ${jobId} queued...`;

      const data = await new Promise((resolve, reject) => {
        let settled = false;
        const pollJob = async () => {
          if (settled) return;
          try {
            const jr = await fetch(`/api/jobs/${jobId}`);
            const jd = await jr.json();
            statusEl.textContent = `Crawling (${jd.progress_pct || 0}%) • ${jd.crawled || 0} pages`;
            if (jd.status === "completed" && jd.analysis) {
              settled = true;
              resolve(jd.analysis);
            } else if (jd.status === "failed") {
              settled = true;
              reject(new Error(jd.error || "Crawl job failed"));
            } else {
              setTimeout(pollJob, 400);
            }
          } catch (e) {
            settled = true;
            reject(e);
          }
        };

        if (typeof EventSource !== "undefined") {
          const es = new EventSource(`/api/jobs/${jobId}/stream`);
          es.onmessage = async (ev) => {
            try {
              const snap = JSON.parse(ev.data);
              statusEl.textContent = `Crawling (${snap.progress_pct || 0}%) • ${snap.crawled || 0} pages`;
              if (snap.status === "completed" || snap.status === "failed") {
                es.close();
                await pollJob();
              }
            } catch {
              // ignore malformed chunk
            }
          };
          es.onerror = () => {
            es.close();
            pollJob();
          };
        } else {
          pollJob();
        }
      });

      state.webAnalysis = data;
      state.webSchema = webAnalysisToDiagramSchema(data);
      state.activeProject = "web";
      pushUndoSnapshot();
      state.schema = JSON.parse(JSON.stringify(state.webSchema));
      state.selectedTableIds = new Set([state.schema.tables[0]?.id].filter(Boolean));
      statusEl.textContent = `Done • ${data.pages.length} pages (${data.average_score}/100)`;
      renderAll();
      fitCanvas();
      switchDockTab("pages");
      addLog(`Crawled ${data.profile.site_name}: ${data.pages.length} pages, ${data.total_nodes} @graph nodes`);
      showToast(`Loaded ${data.profile.site_name} (${data.pages.length} pages)`);
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
      addLog(`Crawl error: ${err.message}`);
      showToast(err.message);
    } finally {
      el("canvasPane")?.classList.remove("scanning");
    }
    return;
  }

  // Relational natural-language / JSON synthesis with simulated streaming feedback
  statusEl.textContent = isRefine ? "Refining relational schema..." : "Synthesizing tables & relations...";
  setTimeout(() => {
    try {
      pushUndoSnapshot();
      const base = isRefine ? state.schema : JSON.parse(JSON.stringify(SEEDED_ECOMMERCE_V1_1));
      state.schema = parsePromptOrJsonToSchema(raw, base);
      state.activeProject = "ecommerce";
      state.selectedTableIds = new Set([state.schema.tables[state.schema.tables.length - 1]?.id].filter(Boolean));
      statusEl.textContent = `Ready • ${state.schema.tables.length} tables`;
      renderAll();
      fitCanvas();
      addLog(`${isRefine ? "Refined" : "Generated"} relational schema (${state.schema.tables.length} tables)`);
      showToast("Schema updated");
    } catch (err) {
      statusEl.textContent = `Parse error: ${err.message}`;
      showToast(err.message);
    }
  }, 140);
}

function renderCodeLines(containerId, codeText, mode) {
  const lines = codeText.split("\n");
  el(containerId).innerHTML = lines
    .map((line, idx) => {
      let safe = escapeHtml(line);
      if (mode === "sql") {
        safe = safe.replace(/\b(CREATE|TABLE|PRIMARY KEY|FOREIGN KEY|REFERENCES|ON DELETE|CASCADE|RESTRICT|NOT NULL|UNIQUE|DEFAULT|INDEX|ON)\b/g, '<span class="tok-kw">$1</span>');
        safe = safe.replace(/^(\s*--.*)$/, '<span class="tok-cmt">$1</span>');
      } else if (mode === "prisma") {
        safe = safe.replace(/\b(model|datasource|generator|db|client|provider|url|env)\b/g, '<span class="tok-kw">$1</span>');
        safe = safe.replace(/^(\s*\/\/.*)$/, '<span class="tok-cmt">$1</span>');
      } else {
        safe = safe.replace(/(&quot;[^&]*?&quot;)(\s*:)/g, '<span class="tok-kw">$1</span>$2');
      }
      return `<div class="code-line"><span class="line-num">${idx + 1}</span><span class="line-code">${safe || " "}</span></div>`;
    })
    .join("");
}

function renderDockOutputs() {
  renderCodeLines("sqlCodeOutput", generateSQL(state.schema, state.dialect), "sql");
  renderCodeLines("prismaCodeOutput", generatePrisma(state.schema, state.dialect), "prisma");
  renderCodeLines("jsonSchemaCodeOutput", generateJSONSchema(state.schema, state.activeProject === "web" ? state.webAnalysis : null), "json");

  // Diff
  const diffRows = computeSchemaDiff(state.baselineSchema, state.schema);
  el("diffCountBadge").textContent = String(diffRows.length);
  el("diffSummaryText").textContent = `${diffRows.length} change(s) vs. ${state.baselineSchema.version} baseline`;
  el("diffRowsContainer").innerHTML = diffRows.length
    ? diffRows.map((r) => `
        <div class="diff-row ${r.status}" data-tid="${escapeHtml(r.tableId || "")}">
          <span class="sc-badge">${r.status.toUpperCase()}</span>
          <span class="mono">${escapeHtml(r.table)}</span>
          <span class="mono">${escapeHtml(r.column)}</span>
          <span>${escapeHtml(r.detail)}</span>
        </div>
      `).join("")
    : `<div style="padding:14px;color:var(--text-muted);font-size:12px;">No differences from baseline.</div>`;

  el("diffRowsContainer").querySelectorAll("[data-tid]").forEach((row) => {
    row.addEventListener("click", () => {
      if (row.dataset.tid) {
        selectTable(row.dataset.tid, false);
        focusTableOnCanvas(row.dataset.tid);
      }
    });
  });

  // Validation
  const issues = validateRelationalSchema(state.schema);
  el("valCountBadge").textContent = String(issues.length);
  el("validationList").innerHTML = issues.length
    ? issues.map((iss) => `
        <div class="val-item" data-tid="${escapeHtml(iss.tableId)}">
          <div>
            <span class="sc-badge">${escapeHtml(iss.code)}</span>
            <span style="margin-left:8px;">${escapeHtml(iss.message)}</span>
          </div>
          <span class="mono" style="font-size:11px;color:var(--text-muted);">Focus →</span>
        </div>
      `).join("")
    : `<div style="padding:12px;color:var(--text-secondary);font-size:12px;">All validation checks passed (primary keys, relations, naming conventions).</div>`;

  el("validationList").querySelectorAll("[data-tid]").forEach((row) => {
    row.addEventListener("click", () => {
      selectTable(row.dataset.tid, false);
      focusTableOnCanvas(row.dataset.tid);
    });
  });

  renderPagesAuditTab();
  renderLogs();
}

const CANONICAL_TYPES_UI = [
  "Home", "About", "Service", "Product", "Article", "FAQ",
  "Contact", "Location", "Hotel", "Room", "Event", "Category", "Person",
];

function renderPagesAuditTab() {
  const panel = el("pagesAuditPanel");
  const badge = el("pagesCountBadge");
  if (!panel || !badge) return;

  const analysis = state.webAnalysis;
  if (!analysis || !Array.isArray(analysis.pages) || !analysis.pages.length) {
    badge.textContent = "0";
    panel.innerHTML = `<div style="color:var(--text-muted);font-size:12px;">Crawl a website URL in <strong>AI Prompt</strong> to view detected page types, confidence scores, missing fields, and manual overrides.</div>`;
    return;
  }

  badge.textContent = String(analysis.pages.length);
  const totalMissing = analysis.pages.reduce((acc, p) => acc + (p.needs_input?.length || 0), 0);

  panel.innerHTML = `
    <div class="audit-kpi-bar">
      <span class="sc-badge sc-badge-accent">Avg Score: ${analysis.average_score}/100</span>
      <span class="sc-badge">${analysis.pages.length} Pages</span>
      <span class="sc-badge">${analysis.total_nodes} @graph Nodes</span>
      <span class="sc-badge">${totalMissing} Needs Input</span>
    </div>
    <table class="audit-table">
      <thead>
        <tr>
          <th>Page / URL</th>
          <th>Detected Type</th>
          <th>Confidence</th>
          <th>Score</th>
          <th>Needs Input</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        ${analysis.pages.map((pg, idx) => {
          const curType = pg.canonical_type || "Service";
          const confPct = Math.round((pg.confidence ?? 1) * 100);
          const eligible = pg.rich_results_audit?.eligible_features || [];
          const rrtBadges = eligible.slice(0, 3).map((f) => `<span class="sc-badge sc-badge-accent" style="font-size:9.5px;">✓ ${escapeHtml(f)}</span>`).join(" ");
          return `
            <tr>
              <td>
                <div><strong>${escapeHtml(pg.tab_title)}</strong></div>
                <div class="mono" style="font-size:10px;color:var(--text-muted);">${escapeHtml(pg.canonical_url)}</div>
                ${rrtBadges ? `<div style="margin-top:4px;display:flex;flex-wrap:wrap;gap:3px;">${rrtBadges}</div>` : ""}
              </td>
              <td>
                <select class="sc-select override-select" data-override-idx="${idx}">
                  ${CANONICAL_TYPES_UI.map((t) => `<option value="${t}" ${t === curType ? "selected" : ""}>${t}</option>`).join("")}
                </select>
              </td>
              <td class="mono">${confPct}%</td>
              <td><span class="sc-badge ${pg.score >= 85 ? "sc-badge-accent" : ""}">${pg.score}/100</span></td>
              <td class="mono">${pg.needs_input?.length || 0}</td>
              <td style="display:flex;gap:4px;">
                <button type="button" class="sc-btn sc-btn-sm" data-markup-diff="${idx}">Markup Diff</button>
                <button type="button" class="sc-btn sc-btn-sm" data-field-edit="${idx}">Edit Fields</button>
              </td>
            </tr>
          `;
        }).join("")}
      </tbody>
    </table>
  `;

  panel.querySelectorAll("[data-override-idx]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const idx = parseInt(sel.dataset.overrideIdx, 10);
      const pg = analysis.pages[idx];
      await applyPageOverride({ canonical_url: pg.canonical_url, canonical_type: sel.value });
    });
  });

  panel.querySelectorAll("[data-markup-diff]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.markupDiff, 10);
      const pg = analysis.pages[idx];
      openMarkupDiffDialog(pg);
    });
  });

  panel.querySelectorAll("[data-field-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = parseInt(btn.dataset.fieldEdit, 10);
      openFieldOverrideDialog(analysis.pages[idx]);
    });
  });
}

async function applyPageOverride(payload) {
  try {
    const res = await fetch("/api/pages/override", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...payload,
        job_id: state.activeJobId || null,
        analysis: state.webAnalysis,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Override failed");
    state.webAnalysis = data.analysis;
    state.webSchema = webAnalysisToDiagramSchema(data.analysis);
    if (state.activeProject === "web") {
      state.schema = JSON.parse(JSON.stringify(state.webSchema));
    }
    renderAll();
    showToast(`Updated ${data.page.tab_title} (${data.page.score}/100)`);
  } catch (err) {
    showToast(err.message);
  }
}

function openMarkupDiffDialog(pg) {
  el("dialogTitle").textContent = `Markup Diff & Suggested Code — ${pg.tab_title}`;
  const existingStr = pg.existing_jsonld?.length
    ? JSON.stringify(pg.existing_jsonld, null, 2)
    : "// No existing JSON-LD detected on crawled page";
  const generatedStr = pg.script_html || `<script type="application/ld+json">\n${JSON.stringify(pg.schema_obj, null, 2)}\n</script>`;
  const addons = Array.isArray(pg.recommended_snippets) ? pg.recommended_snippets : [];
  const addonsHtml = addons.length
    ? `<div style="margin-top:12px;border-top:1px solid var(--border-hairline);padding-top:10px;">
        <div class="section-label">Suggested Schema Code Additions (Better Rich Results)</div>
        ${addons.map((sn, i) => `
          <div style="margin-top:8px;padding:8px 10px;background:var(--bg-elevated);border:1px solid var(--border-hairline);border-radius:6px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
              <strong style="font-size:12px;">${escapeHtml(sn.title)}</strong>
              <button type="button" class="sc-btn sc-btn-sm" data-copy-addon="${i}">Copy Snippet</button>
            </div>
            <div style="font-size:11px;color:var(--text-muted);margin-bottom:6px;">${escapeHtml(sn.why)}</div>
            <pre class="mono" style="max-height:130px;overflow:auto;padding:8px;background:var(--bg-code);border:1px solid var(--border-hairline);border-radius:4px;font-size:10.5px;">${escapeHtml(JSON.stringify(sn.jsonld, null, 2))}</pre>
          </div>
        `).join("")}
      </div>`
    : "";

  el("exportDialogBody").innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
      <div>
        <div class="section-label">Existing Page Markup</div>
        <pre class="mono" style="max-height:240px;overflow:auto;padding:10px;background:var(--bg-code);border:1px solid var(--border-hairline);border-radius:6px;font-size:11px;">${escapeHtml(existingStr)}</pre>
      </div>
      <div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
          <div class="section-label" style="margin:0;">Generated @graph Markup (${(pg.graph_nodes || []).length} entities)</div>
          <button type="button" id="copyFullGraphBtn" class="sc-btn sc-btn-sm sc-btn-primary">Copy &lt;script&gt;</button>
        </div>
        <pre class="mono" style="max-height:240px;overflow:auto;padding:10px;background:var(--bg-code);border:1px solid var(--border-hairline);border-radius:6px;font-size:11px;">${escapeHtml(generatedStr)}</pre>
      </div>
    </div>
    ${addonsHtml}
  `;
  el("exportBackdrop").classList.remove("hidden");
  el("copyFullGraphBtn")?.addEventListener("click", async () => {
    await navigator.clipboard.writeText(generatedStr);
    showToast("Copied full <script type='application/ld+json'> @graph");
  });
  el("exportDialogBody").querySelectorAll("[data-copy-addon]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = parseInt(btn.dataset.copyAddon, 10);
      await navigator.clipboard.writeText(JSON.stringify(addons[idx].jsonld, null, 2));
      showToast(`Copied snippet: ${addons[idx].title}`);
    });
  });
}

function openFieldOverrideDialog(pg) {
  el("dialogTitle").textContent = `Override Fields — ${pg.tab_title}`;
  el("exportDialogBody").innerHTML = `
    <div style="display:flex;flex-direction:column;gap:8px;">
      <label class="field-lbl">Page Title / H1</label>
      <input id="ovrTitle" class="sc-input" value="${escapeHtml(pg.title || "")}" />
      <label class="field-lbl">Meta Description</label>
      <textarea id="ovrDesc" class="sc-textarea" rows="3">${escapeHtml(pg.meta_description || "")}</textarea>
      <label class="field-lbl">Phone (optional)</label>
      <input id="ovrPhone" class="sc-input" value="${escapeHtml(state.webAnalysis?.profile?.telephone || "")}" />
      <button id="saveFieldOvrBtn" class="sc-btn sc-btn-primary" type="button">Apply &amp; Re-Score</button>
    </div>
  `;
  el("exportBackdrop").classList.remove("hidden");
  el("saveFieldOvrBtn").addEventListener("click", async () => {
    await applyPageOverride({
      canonical_url: pg.canonical_url,
      title: el("ovrTitle").value,
      meta_description: el("ovrDesc").value,
      telephone: el("ovrPhone").value || null,
    });
    el("exportBackdrop").classList.add("hidden");
  });
}

function renderLogs() {
  const list = el("logsList");
  if (!list) return;
  list.innerHTML = state.logs.map((l) => `<div class="log-entry">${escapeHtml(l)}</div>`).join("");
}

/* ---------- COMMAND PALETTE (Cmd+K) ---------- */

function openCommandPalette() {
  el("cmdPaletteBackdrop").classList.remove("hidden");
  el("cmdSearchInput").value = "";
  renderCommandResults();
  setTimeout(() => el("cmdSearchInput").focus(), 20);
}

function closeCommandPalette() {
  el("cmdPaletteBackdrop").classList.add("hidden");
}

function renderCommandResults() {
  const q = el("cmdSearchInput").value.trim().toLowerCase();
  const items = [];

  state.schema.tables.forEach((t) => {
    items.push({ kind: "Table", label: t.name, sub: `${t.columns.length} cols`, action: () => { selectTable(t.id, false); focusTableOnCanvas(t.id); } });
    t.columns.forEach((c) => {
      items.push({ kind: "Column", label: `${t.name}.${c.name}`, sub: c.type, action: () => { selectTable(t.id, false); state.selectedColumnId = c.id; state.inspectorTab = "column"; renderAll(); focusTableOnCanvas(t.id); } });
    });
  });
  [
    { kind: "Action", label: "Auto-Layout Canvas", sub: "Arrange nodes", action: autoLayoutTables },
    { kind: "Action", label: "Toggle Light / Dark Theme", sub: "Theme", action: () => applyTheme(state.theme === "dark" ? "light" : "dark") },
    { kind: "Action", label: "Switch to SQL Output", sub: "Dock", action: () => switchDockTab("sql") },
    { kind: "Action", label: "Switch to Prisma Output", sub: "Dock", action: () => switchDockTab("prisma") },
    { kind: "Action", label: "Open Export Dialog", sub: "SQL / Prisma / Google Docs", action: openExportDialog },
  ].forEach((a) => items.push(a));

  const filtered = items.filter((it) => !q || it.label.toLowerCase().includes(q) || it.kind.toLowerCase().includes(q)).slice(0, 14);
  const resEl = el("cmdResults");
  resEl.innerHTML = filtered
    .map((it, i) => `
      <button type="button" class="cmd-item" data-idx="${i}">
        <span><span class="sc-badge" style="margin-right:8px;">${escapeHtml(it.kind)}</span><span class="mono">${escapeHtml(it.label)}</span></span>
        <span style="color:var(--text-muted);font-size:11px;">${escapeHtml(it.sub)}</span>
      </button>
    `)
    .join("");

  resEl.querySelectorAll("[data-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      filtered[parseInt(btn.dataset.idx, 10)].action();
      closeCommandPalette();
    });
  });
}

/* ---------- EXPORT & SHARE DIALOGS ---------- */

async function refreshGdocsHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) return;
    const data = await res.json();
    state.gdocsAvailable = Boolean(data.gdocs_available);
    state.gdocsAuthenticated = Boolean(data.gdocs_authenticated);
    state.gdocsStatusText = data.gdocs_status || "";
    state.gslidesAvailable = Boolean(data.gslides_available);
    state.gslidesAuthenticated = Boolean(data.gslides_authenticated);
  } catch {
    // Keep existing flags if offline
  }
}

async function openExportDialog() {
  el("dialogTitle").textContent = "Export Schema";
  el("exportBackdrop").classList.remove("hidden");
  await refreshGdocsHealth();

  const hasWeb = Boolean(state.webAnalysis);
  const siteName = hasWeb ? state.webAnalysis.profile.site_name || "Website" : "";
  const defaultTitle = hasWeb ? `${siteName} - Schema Optimization` : "";
  const tabCount = hasWeb ? state.webAnalysis.pages.length : 0;

  let gdocsHelpText = "Crawl a website URL first (in AI Prompt) to generate a multi-tab Google Doc.";
  if (hasWeb && !state.gdocsAvailable) {
    gdocsHelpText = "gdocs CLI was not found on this host. You can still download the Multi-Tab HTML pack or Markdown Deck.";
  } else if (hasWeb && state.gdocsAvailable && !state.gdocsAuthenticated) {
    gdocsHelpText = `Ready to export "${escapeHtml(siteName)}" (${tabCount} page tabs starting at Tab 1: ${escapeHtml(state.webAnalysis.pages[0]?.tab_title || "Home Page Schema")} — with JSON-LD & Important Recommendations). Sign in to Google Docs when prompted.`;
  } else if (hasWeb && state.gdocsAvailable && state.gdocsAuthenticated) {
    gdocsHelpText = `Ready to publish "${escapeHtml(siteName)}" (${tabCount} page tabs starting at Tab 1: ${escapeHtml(state.webAnalysis.pages[0]?.tab_title || "Home Page Schema")} — with JSON-LD & Important Recommendations) via gdocs CLI.`;
  }

  const tabPills = hasWeb
    ? state.webAnalysis.pages
        .map((p, idx) => `<span class="sc-badge" style="font-size:10px;">t.${idx} · ${escapeHtml(p.tab_title)}</span>`)
        .join("")
    : "";

  el("exportDialogBody").innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
      <button id="expSqlBtn" class="sc-btn" type="button">Download SQL (.sql)</button>
      <button id="expPrismaBtn" class="sc-btn" type="button">Download Prisma (.prisma)</button>
      <button id="expJsonBtn" class="sc-btn" type="button">Download JSON Schema (.json)</button>
      <button id="expMdBtn" class="sc-btn" type="button" ${hasWeb ? "" : "disabled"}>Markdown Deck (.md)</button>
      <button id="expCsvBtn" class="sc-btn" type="button" ${hasWeb ? "" : "disabled"}>CSV Audit (.csv)</button>
      <button id="expBundleBtn" class="sc-btn" type="button" ${hasWeb ? "" : "disabled"}>Site @graph Bundle (.json)</button>
    </div>
    <div style="border-top:1px solid var(--border-hairline);padding-top:12px;display:flex;flex-direction:column;gap:8px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
        <div class="section-label" style="margin:0;">Google Docs Multi-Tab Export</div>
        ${
          state.gdocsAvailable
            ? `<span class="sc-badge" style="font-size:10px;">${state.gdocsAuthenticated ? "gdocs authenticated" : "gdocs auth needed"}</span>`
            : `<span class="sc-badge" style="font-size:10px;">gdocs CLI missing</span>`
        }
      </div>
      <div style="font-size:12px;color:var(--text-muted);">${gdocsHelpText}</div>
      ${
        hasWeb
          ? `<input id="expGdocsTitleInput" class="sc-input" type="text" value="${escapeHtml(defaultTitle)}" placeholder="Google Doc title" />
             <div style="display:flex;flex-wrap:wrap;gap:4px;max-height:68px;overflow:auto;">${tabPills}</div>`
          : ""
      }
      <div style="display:grid;grid-template-columns:1fr auto;gap:8px;">
        <button id="expGdocsBtn" class="sc-btn sc-btn-primary" type="button" ${hasWeb && state.gdocsAvailable ? "" : "disabled"}>Create Multi-Tab Google Doc</button>
        <button id="expHtmlBtn" class="sc-btn" type="button" ${hasWeb ? "" : "disabled"} title="Google Docs & Print-ready multi-tab HTML">Multi-Tab HTML (.html)</button>
      </div>
      <div style="border-top:1px solid var(--border-hairline);padding-top:10px;display:flex;flex-direction:column;gap:8px;">
        <div class="section-label" style="margin:0;">Before / After PPT &amp; Google Slides Deck</div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <label class="sc-btn sc-btn-sm" style="cursor:pointer;">
            Upload Demo PPTX Template (Optional)
            <input id="pptxTemplateInput" type="file" accept=".pptx" style="display:none;" />
          </label>
          <span id="pptxTemplateName" class="mono" style="font-size:11px;color:var(--text-secondary);"></span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <button id="expPptxBtn" class="sc-btn sc-btn-primary" type="button" ${hasWeb ? "" : "disabled"}>Download Before/After PPT (.pptx)</button>
          <button id="expPptHtmlBtn" class="sc-btn" type="button" ${hasWeb ? "" : "disabled"}>Before/After Slides (.html)</button>
        </div>
        <div id="pptxProgressWrap" class="hidden" style="display:flex;flex-direction:column;gap:4px;margin-top:2px;">
          <div style="height:6px;width:100%;background:var(--border-hairline);border-radius:999px;overflow:hidden;">
            <div id="pptxProgressBar" style="height:100%;width:0%;background:linear-gradient(90deg,#4B2C7A,#9AB95B);border-radius:999px;transition:width 0.35s ease;"></div>
          </div>
          <div id="pptxProgressLabel" class="mono" style="font-size:11px;color:var(--text-secondary);"></div>
        </div>
        <button id="expGslidesBtn" class="sc-btn" type="button" ${hasWeb && state.gslidesAvailable ? "" : "disabled"}>Create Before/After Google Slides</button>
      </div>
      <div id="gdocsLoginWrap" class="hidden" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
        <button id="expGdocsLoginBtn" class="sc-btn sc-btn-sm" type="button">Sign in to Google Docs</button>
        <span id="gdocsLoginLink" class="mono" style="font-size:11px;color:var(--text-secondary);"></span>
      </div>
      <div id="gdocsExportStatus" class="mono" style="font-size:11px;color:var(--text-secondary);line-height:1.5;"></div>
    </div>
  `;

  el("expSqlBtn").addEventListener("click", () => downloadFile(`${state.schema.name}.sql`, generateSQL(state.schema, state.dialect), "text/plain"));
  el("expPrismaBtn").addEventListener("click", () => downloadFile(`${state.schema.name}.prisma`, generatePrisma(state.schema, state.dialect), "text/plain"));
  el("expJsonBtn").addEventListener("click", () => downloadFile(`${state.schema.name}.schema.json`, generateJSONSchema(state.schema, state.activeProject === "web" ? state.webAnalysis : null), "application/json"));

  el("expMdBtn")?.addEventListener("click", async () => {
    const res = await fetch("/api/export/markdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: state.webAnalysis }),
    });
    downloadFile(`${state.schema.name}-schema.md`, await res.text(), "text/markdown");
  });

  el("expCsvBtn")?.addEventListener("click", async () => {
    const res = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: state.webAnalysis, format: "csv" }),
    });
    downloadFile(`${state.schema.name}-audit.csv`, await res.text(), "text/csv");
  });

  el("expBundleBtn")?.addEventListener("click", async () => {
    const res = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: state.webAnalysis, format: "json" }),
    });
    downloadFile(`${state.schema.name}-site-bundle.json`, await res.text(), "application/json");
  });

  el("expHtmlBtn")?.addEventListener("click", async () => {
    const docTitle = el("expGdocsTitleInput")?.value?.trim() || "";
    const res = await fetch("/api/export/html", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: state.webAnalysis, doc_title: docTitle || null }),
    });
    downloadFile(`${state.schema.name}-multitab.html`, await res.text(), "text/html");
    showToast("Downloaded Multi-Tab HTML pack");
  });

  if (hasWeb && state.gdocsAvailable && !state.gdocsAuthenticated) {
    el("gdocsLoginWrap")?.classList.remove("hidden");
  }

  el("expGdocsLoginBtn")?.addEventListener("click", async () => {
    const btn = el("expGdocsLoginBtn");
    const linkEl = el("gdocsLoginLink");
    btn.disabled = true;
    linkEl.textContent = "Starting Google OAuth...";
    try {
      const res = await fetch("/api/gdocs/login", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Login failed");
      if (data.authenticated) {
        state.gdocsAuthenticated = true;
        linkEl.textContent = "Authenticated! Click Create Multi-Tab Google Doc.";
        showToast("Google Docs authenticated");
      } else if (data.url) {
        linkEl.innerHTML = `<a href="${escapeHtml(data.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">Open Google OAuth Sign-In</a>`;
      } else {
        linkEl.textContent = data.message || "Complete sign-in in browser, then retry.";
      }
    } catch (err) {
      linkEl.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  el("expGdocsBtn")?.addEventListener("click", async () => {
    const btn = el("expGdocsBtn");
    const statusEl = el("gdocsExportStatus");
    const docTitle = el("expGdocsTitleInput")?.value?.trim() || "";
    btn.disabled = true;
    statusEl.textContent = `Publishing ${tabCount} tabs to Google Docs...`;
    try {
      const res = await fetch("/api/export/gdocs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ analysis: state.webAnalysis, doc_title: docTitle || null }),
      });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 401) {
          el("gdocsLoginWrap")?.classList.remove("hidden");
        }
        throw new Error(data.detail || "Export failed");
      }
      state.lastGdocUrl = data.url || "";
      state.lastGdocTabs = Array.isArray(data.tabs) ? data.tabs : null;
      const tabLinks = Array.isArray(data.tabs)
        ? data.tabs
            .map((t) => `<a href="${escapeHtml(t.url)}" target="_blank" rel="noopener noreferrer" class="sc-badge" style="font-size:10px;text-decoration:none;">${escapeHtml(t.title)}</a>`)
            .join(" ")
        : "";
      statusEl.innerHTML = `
        <div>Created: <a href="${escapeHtml(data.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">${escapeHtml(data.url)}</a></div>
        ${tabLinks ? `<div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:4px;">${tabLinks}</div>` : ""}
      `;
      addLog(`Exported Google Doc (${data.tabs?.length || 1} tabs): ${data.url}`);
      showToast("Google Doc created");
    } catch (err) {
      statusEl.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  el("pptxTemplateInput")?.addEventListener("change", (ev) => {
    const f = ev.target?.files?.[0];
    const lbl = el("pptxTemplateName");
    if (lbl) lbl.textContent = f ? f.name : "";
  });

  el("expPptxBtn")?.addEventListener("click", async () => {
    const btn = el("expPptxBtn");
    const statusEl = el("gdocsExportStatus");
    const progWrap = el("pptxProgressWrap");
    const progBar = el("pptxProgressBar");
    const progLbl = el("pptxProgressLabel");
    const setProg = (pct, msg) => {
      if (progWrap) progWrap.classList.remove("hidden");
      if (progBar) progBar.style.width = `${pct}%`;
      if (progLbl) progLbl.textContent = msg;
    };
    const docTitle = el("expGdocsTitleInput")?.value?.trim() || "";
    const tplFile = el("pptxTemplateInput")?.files?.[0];
    btn.disabled = true;
    setProg(15, tplFile ? "Compressing PPTX template..." : "Preparing deck...");
    statusEl.textContent = `Rendering Before/After PPT (.pptx) for ${tabCount} pages...`;
    try {
      let templateB64 = null;
      if (tplFile) {
        let uploadBytes = new Uint8Array(await tplFile.arrayBuffer());
        if (uploadBytes.length > 2.5 * 1024 * 1024) {
          statusEl.textContent = `Compressing uploaded PPTX template (${(uploadBytes.length / 1048576).toFixed(1)}MB)...`;
          try {
            if (!window.JSZip) {
              await new Promise((resolve, reject) => {
                const s = document.createElement("script");
                s.src = "https://cdn.jsdelivr.net/npm/jszip@3.10.1/dist/jszip.min.js";
                s.onload = resolve;
                s.onerror = reject;
                document.head.appendChild(s);
              });
            }
            const zip = await window.JSZip.loadAsync(uploadBytes);
            Object.keys(zip.files).forEach((name) => {
              if (name.startsWith("ppt/media/") && zip.files[name]._data && zip.files[name]._data.uncompressedSize > 50 * 1024) {
                zip.remove(name);
              }
            });
            uploadBytes = await zip.generateAsync({
              type: "uint8array",
              compression: "DEFLATE",
              compressionOptions: { level: 9 },
            });
          } catch (_zipErr) {
            // Fall through to size check below
          }
        }
        if (uploadBytes.length > 3.2 * 1024 * 1024) {
          statusEl.textContent = `Template still exceeds 3.2MB after compression; using built-in agency theme for ${tabCount} pages...`;
        } else {
          let bin = "";
          for (let i = 0; i < uploadBytes.length; i++) bin += String.fromCharCode(uploadBytes[i]);
          templateB64 = btoa(bin);
        }
      }
      setProg(50, `Rendering high-DPI Rich Results & Schema.org cards (${tabCount} pages)...`);
      const res = await fetch("/api/export/pptx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis: state.webAnalysis,
          doc_title: docTitle || null,
          doc_url: state.lastGdocUrl || null,
          doc_tabs: state.lastGdocTabs || null,
          template_b64: templateB64,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || `PPTX generation failed (${res.status})`);
      }
      setProg(90, "Finalizing slides & downloading .pptx...");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${state.schema.name}-schema-optimization.pptx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      setProg(100, "Done! Your PPTX is ready.");
      setTimeout(() => progWrap?.classList.add("hidden"), 2500);
      statusEl.textContent = `Downloaded ${state.schema.name}-schema-optimization.pptx.`;
      showToast("Downloaded Before/After PPT (.pptx)");
    } catch (err) {
      statusEl.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  el("expPptHtmlBtn")?.addEventListener("click", async () => {
    const docTitle = el("expGdocsTitleInput")?.value?.trim() || "";
    const res = await fetch("/api/export/ppt-html", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        analysis: state.webAnalysis,
        doc_title: docTitle || null,
        doc_url: state.lastGdocUrl || null,
        doc_tabs: state.lastGdocTabs || null,
      }),
    });
    downloadFile(`${state.schema.name}-before-after-slides.html`, await res.text(), "text/html");
    showToast("Downloaded Before/After Slide Deck (.html)");
  });

  el("expGslidesBtn")?.addEventListener("click", async () => {
    const btn = el("expGslidesBtn");
    const statusEl = el("gdocsExportStatus");
    const docTitle = el("expGdocsTitleInput")?.value?.trim() || "";
    btn.disabled = true;
    statusEl.textContent = `Publishing ${tabCount * 2 + 3} Before/After slides to Google Slides...`;
    try {
      const res = await fetch("/api/export/gslides", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          analysis: state.webAnalysis,
          doc_title: docTitle || null,
          doc_url: state.lastGdocUrl || null,
          doc_tabs: state.lastGdocTabs || null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Google Slides export failed");
      statusEl.innerHTML = `<div>Created Google Slides: <a href="${escapeHtml(data.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);">${escapeHtml(data.url)}</a> (${data.slides?.length || 0} slides)</div>`;
      addLog(`Exported Google Slides (${data.slides?.length || 0} slides): ${data.url}`);
      showToast("Google Slides presentation created");
    } catch (err) {
      statusEl.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });
}

function openShareDialog() {
  el("dialogTitle").textContent = "Share Schema Snapshot";
  const shareUrl = window.location.href;
  el("exportDialogBody").innerHTML = `
    <div style="font-size:12px;color:var(--text-secondary);">Copy workspace link or SQL snapshot to share with your team.</div>
    <input class="sc-input mono" type="text" readonly value="${escapeHtml(shareUrl)}" />
    <div style="display:flex;justify-content:flex-end;gap:8px;">
      <button id="copyShareLinkBtn" class="sc-btn sc-btn-primary" type="button">Copy Link</button>
    </div>
  `;
  el("exportBackdrop").classList.remove("hidden");
  el("copyShareLinkBtn").addEventListener("click", async () => {
    await navigator.clipboard.writeText(shareUrl);
    showToast("Workspace link copied");
    el("exportBackdrop").classList.add("hidden");
  });
}

/* ---------- KEYBOARD SHORTCUTS ---------- */

function bindKeyboardShortcuts() {
  window.addEventListener("keydown", (e) => {
    const mod = e.metaKey || e.ctrlKey;
    if (mod && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCommandPalette();
    } else if (e.key === "Escape") {
      closeCommandPalette();
      el("exportBackdrop").classList.add("hidden");
      closeMobileDrawers();
    } else if (mod && e.shiftKey && e.key.toLowerCase() === "z") {
      e.preventDefault();
      redo();
    } else if (mod && e.key.toLowerCase() === "z" && !["INPUT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      undo();
    } else if (mod && e.key.toLowerCase() === "b") {
      e.preventDefault();
      togglePanel("sidebar");
    } else if (mod && e.key.toLowerCase() === "i") {
      e.preventDefault();
      togglePanel("inspector");
    } else if (mod && e.key.toLowerCase() === "j") {
      e.preventDefault();
      togglePanel("dock");
    }
  });
}

function renderAll() {
  renderSidebar();
  renderCanvas();
  renderInspector();
  renderDockOutputs();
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

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

init();
