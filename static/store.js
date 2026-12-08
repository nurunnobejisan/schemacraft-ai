/* ==========================================================================
   SchemaCraft AI — State Store, Seeded E-Commerce Schema, Undo/Redo,
   SQL / Prisma / JSON Schema Generators, Diff & Validator
   ========================================================================== */

export const SEEDED_ECOMMERCE_V1 = {
  id: "proj-ecommerce",
  name: "commerce-core",
  version: "v1.0",
  tag: "ecommerce",
  tables: [
    {
      id: "tbl_users",
      name: "users",
      tag: "auth",
      x: 80,
      y: 90,
      description: "Customer and merchant user accounts.",
      columns: [
        { id: "c_u_id", name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
        { id: "c_u_email", name: "email", type: "varchar(255)", pk: false, fk: false, unique: true, nullable: false, default: "" },
        { id: "c_u_name", name: "full_name", type: "varchar(120)", pk: false, fk: false, unique: false, nullable: false, default: "" },
        { id: "c_u_role", name: "role", type: "varchar(32)", pk: false, fk: false, unique: false, nullable: false, default: "'customer'" },
        { id: "c_u_created", name: "created_at", type: "timestamptz", pk: false, fk: false, unique: false, nullable: false, default: "now()" },
      ],
      indexes: [
        { id: "idx_u_email", name: "idx_users_email", columns: ["email"], unique: true },
      ],
    },
    {
      id: "tbl_orders",
      name: "orders",
      tag: "commerce",
      x: 420,
      y: 80,
      description: "Customer purchase orders and fulfillment lifecycle.",
      columns: [
        { id: "c_o_id", name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
        { id: "c_o_uid", name: "user_id", type: "uuid", pk: false, fk: true, unique: false, nullable: false, default: "" },
        { id: "c_o_status", name: "status", type: "varchar(32)", pk: false, fk: false, unique: false, nullable: false, default: "'pending'" },
        { id: "c_o_total", name: "total_cents", type: "integer", pk: false, fk: false, unique: false, nullable: false, default: "0" },
        { id: "c_o_curr", name: "currency", type: "char(3)", pk: false, fk: false, unique: false, nullable: false, default: "'USD'" },
        { id: "c_o_created", name: "created_at", type: "timestamptz", pk: false, fk: false, unique: false, nullable: false, default: "now()" },
      ],
      indexes: [
        { id: "idx_o_uid", name: "idx_orders_user_id", columns: ["user_id"], unique: false },
      ],
    },
    {
      id: "tbl_products",
      name: "products",
      tag: "catalog",
      x: 780,
      y: 90,
      description: "Sellable SKUs, pricing, and inventory levels.",
      columns: [
        { id: "c_p_id", name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
        { id: "c_p_sku", name: "sku", type: "varchar(64)", pk: false, fk: false, unique: true, nullable: false, default: "" },
        { id: "c_p_title", name: "title", type: "varchar(200)", pk: false, fk: false, unique: false, nullable: false, default: "" },
        { id: "c_p_price", name: "price_cents", type: "integer", pk: false, fk: false, unique: false, nullable: false, default: "0" },
        { id: "c_p_stock", name: "stock_qty", type: "integer", pk: false, fk: false, unique: false, nullable: false, default: "0" },
        { id: "c_p_active", name: "is_active", type: "boolean", pk: false, fk: false, unique: false, nullable: false, default: "true" },
      ],
      indexes: [
        { id: "idx_p_sku", name: "idx_products_sku", columns: ["sku"], unique: true },
      ],
    },
    {
      id: "tbl_payments",
      name: "payments",
      tag: "billing",
      x: 420,
      y: 370,
      description: "Payment provider charges and settlement records.",
      columns: [
        { id: "c_pay_id", name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
        { id: "c_pay_oid", name: "order_id", type: "uuid", pk: false, fk: true, unique: true, nullable: false, default: "" },
        { id: "c_pay_prov", name: "provider", type: "varchar(40)", pk: false, fk: false, unique: false, nullable: false, default: "'stripe'" },
        { id: "c_pay_amt", name: "amount_cents", type: "integer", pk: false, fk: false, unique: false, nullable: false, default: "0" },
        { id: "c_pay_stat", name: "status", type: "varchar(32)", pk: false, fk: false, unique: false, nullable: false, default: "'authorized'" },
        { id: "c_pay_paid", name: "settled_at", type: "timestamptz", pk: false, fk: false, unique: false, nullable: true, default: "" },
      ],
      indexes: [
        { id: "idx_pay_oid", name: "idx_payments_order_id", columns: ["order_id"], unique: true },
      ],
    },
    {
      id: "tbl_reviews",
      name: "reviews",
      tag: "catalog",
      x: 780,
      y: 370,
      description: "Verified customer ratings and product reviews.",
      columns: [
        { id: "c_r_id", name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
        { id: "c_r_uid", name: "user_id", type: "uuid", pk: false, fk: true, unique: false, nullable: false, default: "" },
        { id: "c_r_pid", name: "product_id", type: "uuid", pk: false, fk: true, unique: false, nullable: false, default: "" },
        { id: "c_r_rat", name: "rating", type: "smallint", pk: false, fk: false, unique: false, nullable: false, default: "5" },
        { id: "c_r_body", name: "body", type: "text", pk: false, fk: false, unique: false, nullable: true, default: "" },
        { id: "c_r_created", name: "created_at", type: "timestamptz", pk: false, fk: false, unique: false, nullable: false, default: "now()" },
      ],
      indexes: [
        { id: "idx_r_pid", name: "idx_reviews_product_id", columns: ["product_id"], unique: false },
      ],
    },
  ],
  relations: [
    { id: "rel_u_o", sourceTable: "tbl_users", sourceCol: "id", targetTable: "tbl_orders", targetCol: "user_id", cardinality: "1:N", onDelete: "CASCADE" },
    { id: "rel_o_pay", sourceTable: "tbl_orders", sourceCol: "id", targetTable: "tbl_payments", targetCol: "order_id", cardinality: "1:1", onDelete: "CASCADE" },
    { id: "rel_u_r", sourceTable: "tbl_users", sourceCol: "id", targetTable: "tbl_reviews", targetCol: "user_id", cardinality: "1:N", onDelete: "CASCADE" },
    { id: "rel_p_r", sourceTable: "tbl_products", sourceCol: "id", targetTable: "tbl_reviews", targetCol: "product_id", cardinality: "1:N", onDelete: "CASCADE" },
    { id: "rel_o_p", sourceTable: "tbl_orders", sourceCol: "id", targetTable: "tbl_products", targetCol: "id", cardinality: "N:M", onDelete: "RESTRICT" },
  ],
};

export const SEEDED_ECOMMERCE_V1_1 = (() => {
  const copy = JSON.parse(JSON.stringify(SEEDED_ECOMMERCE_V1));
  copy.version = "v1.1";
  const users = copy.tables.find((t) => t.id === "tbl_users");
  users.columns.push({ id: "c_u_phone", name: "phone", type: "varchar(32)", pk: false, fk: false, unique: false, nullable: true, default: "" });
  const orders = copy.tables.find((t) => t.id === "tbl_orders");
  const statusCol = orders.columns.find((c) => c.name === "status");
  statusCol.type = "varchar(48)";
  return copy;
})();

export const COLUMN_TYPES = [
  "uuid",
  "serial",
  "bigint",
  "integer",
  "smallint",
  "numeric(10,2)",
  "boolean",
  "varchar(64)",
  "varchar(120)",
  "varchar(255)",
  "char(3)",
  "text",
  "jsonb",
  "timestamptz",
  "date",
];

function mapSqlType(type, dialect) {
  const t = (type || "text").toLowerCase();
  if (dialect === "postgresql") return type;
  if (dialect === "mysql") {
    if (t === "uuid") return "CHAR(36)";
    if (t === "timestamptz") return "DATETIME(6)";
    if (t === "boolean") return "TINYINT(1)";
    if (t === "jsonb") return "JSON";
    if (t === "serial") return "INT AUTO_INCREMENT";
    return type.toUpperCase();
  }
  // sqlite
  if (t.includes("int") || t === "serial" || t === "boolean") return "INTEGER";
  if (t.includes("numeric") || t.includes("decimal")) return "REAL";
  return "TEXT";
}

export function generateSQL(schema, dialect = "postgresql") {
  const quote = dialect === "mysql" ? "`" : '"';
  const lines = [
    `-- SchemaCraft AI • Dialect: ${dialect.toUpperCase()} • Version: ${schema.version || "v1.0"}`,
    "",
  ];
  for (const tbl of schema.tables) {
    lines.push(`CREATE TABLE ${quote}${tbl.name}${quote} (`);
    const colLines = [];
    for (const c of tbl.columns) {
      const parts = [`  ${quote}${c.name}${quote}`, mapSqlType(c.type, dialect)];
      if (c.pk) parts.push("PRIMARY KEY");
      if (!c.nullable && !c.pk) parts.push("NOT NULL");
      if (c.unique && !c.pk) parts.push("UNIQUE");
      if (c.default) parts.push(`DEFAULT ${c.default}`);
      colLines.push(parts.join(" "));
    }
    const tblRels = (schema.relations || []).filter((r) => r.targetTable === tbl.id && r.cardinality !== "N:M");
    for (const r of tblRels) {
      const src = schema.tables.find((t) => t.id === r.sourceTable);
      if (src) {
        colLines.push(
          `  CONSTRAINT fk_${tbl.name}_${r.targetCol} FOREIGN KEY (${quote}${r.targetCol}${quote}) REFERENCES ${quote}${src.name}${quote}(${quote}${r.sourceCol}${quote}) ON DELETE ${r.onDelete || "CASCADE"}`
        );
      }
    }
    lines.push(colLines.join(",\n"));
    lines.push(");\n");
    for (const idx of tbl.indexes || []) {
      const uq = idx.unique ? "UNIQUE " : "";
      const cols = idx.columns.map((x) => `${quote}${x}${quote}`).join(", ");
      lines.push(`CREATE ${uq}INDEX ${quote}${idx.name}${quote} ON ${quote}${tbl.name}${quote} (${cols});`);
    }
    if (tbl.indexes?.length) lines.push("");
  }
  return lines.join("\n");
}

function mapPrismaType(type) {
  const t = (type || "text").toLowerCase();
  if (t === "uuid" || t.startsWith("varchar") || t.startsWith("char") || t === "text") return "String";
  if (t === "integer" || t === "smallint" || t === "serial") return "Int";
  if (t === "bigint") return "BigInt";
  if (t.startsWith("numeric")) return "Decimal";
  if (t === "boolean") return "Boolean";
  if (t === "timestamptz" || t === "date") return "DateTime";
  if (t === "jsonb") return "Json";
  return "String";
}

function pascal(s) {
  return (s || "Model")
    .split(/[^a-zA-Z0-9]+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join("");
}

export function generatePrisma(schema, dialect = "postgresql") {
  const provider = dialect === "mysql" ? "mysql" : dialect === "sqlite" ? "sqlite" : "postgresql";
  const lines = [
    `// SchemaCraft AI • Prisma Schema (${schema.version || "v1.0"})`,
    `datasource db {`,
    `  provider = "${provider}"`,
    `  url      = env("DATABASE_URL")`,
    `}`,
    ``,
    `generator client {`,
    `  provider = "prisma-client-js"`,
    `}`,
    ``,
  ];

  for (const tbl of schema.tables) {
    lines.push(`model ${pascal(tbl.name)} {`);
    for (const c of tbl.columns) {
      const pType = mapPrismaType(c.type);
      const opt = c.nullable ? "?" : "";
      const attrs = [];
      if (c.pk) attrs.push("@id");
      if (c.unique && !c.pk) attrs.push("@unique");
      if (c.default && c.default.includes("uuid")) attrs.push("@default(uuid())");
      else if (c.default && c.default.includes("now")) attrs.push("@default(now())");
      lines.push(`  ${c.name.padEnd(14)} ${(pType + opt).padEnd(12)} ${attrs.join(" ")}`.trimEnd());
    }
    const relsOut = (schema.relations || []).filter((r) => r.sourceTable === tbl.id);
    for (const r of relsOut) {
      const target = schema.tables.find((t) => t.id === r.targetTable);
      if (target) {
        const suffix = r.cardinality === "1:1" ? "?" : "[]";
        lines.push(`  ${target.name.padEnd(14)} ${pascal(target.name)}${suffix}`);
      }
    }
    lines.push(`  @@map("${tbl.name}")`);
    lines.push(`}\n`);
  }
  return lines.join("\n");
}

export function generateJSONSchema(schema, webAnalysis = null) {
  if (webAnalysis && webAnalysis.pages?.length) {
    return JSON.stringify(
      {
        $schema: "https://json-schema.org/draft/2020-12/schema",
        title: `${webAnalysis.profile.site_name} Schema.org Bundle`,
        pages: webAnalysis.pages.map((p) => ({
          tab_title: p.tab_title,
          url: p.canonical_url,
          score: p.score,
          jsonld: p.schema_obj,
        })),
      },
      null,
      2
    );
  }
  const defs = {};
  for (const tbl of schema.tables) {
    const props = {};
    const req = [];
    for (const c of tbl.columns) {
      const t = c.type.toLowerCase();
      let jtype = "string";
      if (t.includes("int") || t === "serial") jtype = "integer";
      else if (t.startsWith("numeric")) jtype = "number";
      else if (t === "boolean") jtype = "boolean";
      else if (t === "jsonb") jtype = "object";
      props[c.name] = { type: jtype };
      if (c.type === "uuid") props[c.name].format = "uuid";
      if (c.type === "timestamptz") props[c.name].format = "date-time";
      if (!c.nullable) req.push(c.name);
    }
    defs[tbl.name] = {
      type: "object",
      description: tbl.description || "",
      properties: props,
      required: req,
      additionalProperties: false,
    };
  }
  return JSON.stringify(
    {
      $schema: "https://json-schema.org/draft/2020-12/schema",
      title: `${schema.name} (${schema.version})`,
      $defs: defs,
    },
    null,
    2
  );
}

export function computeSchemaDiff(baseSchema, currentSchema) {
  const rows = [];
  const baseMap = new Map((baseSchema?.tables || []).map((t) => [t.name, t]));
  const currMap = new Map((currentSchema?.tables || []).map((t) => [t.name, t]));

  for (const [tname, currTbl] of currMap.entries()) {
    const baseTbl = baseMap.get(tname);
    if (!baseTbl) {
      rows.push({ status: "added", table: tname, column: "*", detail: `Added table with ${currTbl.columns.length} columns`, tableId: currTbl.id });
      continue;
    }
    const bCols = new Map(baseTbl.columns.map((c) => [c.name, c]));
    const cCols = new Map(currTbl.columns.map((c) => [c.name, c]));
    for (const [cname, cc] of cCols.entries()) {
      const bc = bCols.get(cname);
      if (!bc) {
        rows.push({ status: "added", table: tname, column: cname, detail: `Added column (${cc.type})`, tableId: currTbl.id });
      } else if (bc.type !== cc.type || bc.nullable !== cc.nullable || bc.unique !== cc.unique) {
        rows.push({
          status: "changed",
          table: tname,
          column: cname,
          detail: `${bc.type}${bc.nullable ? "?" : ""} → ${cc.type}${cc.nullable ? "?" : ""}`,
          tableId: currTbl.id,
        });
      }
    }
    for (const [cname, bc] of bCols.entries()) {
      if (!cCols.has(cname)) {
        rows.push({ status: "removed", table: tname, column: cname, detail: `Removed column (${bc.type})`, tableId: currTbl.id });
      }
    }
  }
  for (const [tname] of baseMap.entries()) {
    if (!currMap.has(tname)) {
      rows.push({ status: "removed", table: tname, column: "*", detail: "Removed table", tableId: null });
    }
  }
  return rows;
}

export function validateRelationalSchema(schema) {
  const issues = [];
  const connected = new Set();
  for (const r of schema.relations || []) {
    connected.add(r.sourceTable);
    connected.add(r.targetTable);
  }
  for (const tbl of schema.tables) {
    const hasPk = tbl.columns.some((c) => c.pk);
    if (!hasPk) {
      issues.push({
        severity: "warn",
        tableId: tbl.id,
        table: tbl.name,
        code: "MISSING_PK",
        message: `Table "${tbl.name}" has no primary key column.`,
      });
    }
    if (schema.tables.length > 1 && !connected.has(tbl.id)) {
      issues.push({
        severity: "warn",
        tableId: tbl.id,
        table: tbl.name,
        code: "ORPHAN_TABLE",
        message: `Table "${tbl.name}" has no incoming or outgoing foreign-key relations.`,
      });
    }
    if (!/^[a-z][a-z0-9_]*$/.test(tbl.name)) {
      issues.push({
        severity: "info",
        tableId: tbl.id,
        table: tbl.name,
        code: "NAMING_CONVENTION",
        message: `Table "${tbl.name}" is not lowercase snake_case.`,
      });
    }
    for (const col of tbl.columns) {
      if (!/^[a-z][a-z0-9_]*$/.test(col.name)) {
        issues.push({
          severity: "info",
          tableId: tbl.id,
          table: tbl.name,
          code: "COLUMN_NAMING",
          message: `Column "${tbl.name}.${col.name}" should use snake_case.`,
        });
      }
    }
  }
  return issues;
}

export function parsePromptOrJsonToSchema(inputText, baseSchema) {
  const text = inputText.trim();
  // Try JSON table/schema definition first
  if (text.startsWith("{") || text.startsWith("[")) {
    const parsed = JSON.parse(text);
    if (Array.isArray(parsed.tables)) {
      return {
        ...baseSchema,
        name: parsed.name || baseSchema.name,
        tables: parsed.tables,
        relations: parsed.relations || [],
      };
    }
  }

  // Natural-language schema builder (e.g., "add invoices, subscriptions, audit_logs" or "create blog with posts, comments, tags")
  const clone = JSON.parse(JSON.stringify(baseSchema));
  const low = text.toLowerCase();
  const templates = {
    invoices: {
      name: "invoices",
      tag: "billing",
      cols: [
        { name: "id", type: "uuid", pk: true, unique: true, nullable: false, default: "gen_random_uuid()" },
        { name: "order_id", type: "uuid", fk: true, unique: false, nullable: false, default: "" },
        { name: "invoice_number", type: "varchar(64)", unique: true, nullable: false, default: "" },
        { name: "amount_due_cents", type: "integer", nullable: false, default: "0" },
        { name: "issued_at", type: "timestamptz", nullable: false, default: "now()" },
      ],
    },
    subscriptions: {
      name: "subscriptions",
      tag: "billing",
      cols: [
        { name: "id", type: "uuid", pk: true, unique: true, nullable: false, default: "gen_random_uuid()" },
        { name: "user_id", type: "uuid", fk: true, unique: false, nullable: false, default: "" },
        { name: "plan_code", type: "varchar(64)", nullable: false, default: "'pro'" },
        { name: "status", type: "varchar(32)", nullable: false, default: "'active'" },
        { name: "renews_at", type: "timestamptz", nullable: true, default: "" },
      ],
    },
    audit_logs: {
      name: "audit_logs",
      tag: "auth",
      cols: [
        { name: "id", type: "bigint", pk: true, unique: true, nullable: false, default: "" },
        { name: "user_id", type: "uuid", fk: true, unique: false, nullable: true, default: "" },
        { name: "action", type: "varchar(120)", nullable: false, default: "" },
        { name: "payload", type: "jsonb", nullable: true, default: "'{}'" },
        { name: "created_at", type: "timestamptz", nullable: false, default: "now()" },
      ],
    },
    shipments: {
      name: "shipments",
      tag: "commerce",
      cols: [
        { name: "id", type: "uuid", pk: true, unique: true, nullable: false, default: "gen_random_uuid()" },
        { name: "order_id", type: "uuid", fk: true, unique: false, nullable: false, default: "" },
        { name: "carrier", type: "varchar(64)", nullable: false, default: "" },
        { name: "tracking_code", type: "varchar(120)", unique: true, nullable: false, default: "" },
        { name: "shipped_at", type: "timestamptz", nullable: true, default: "" },
      ],
    },
  };

  let added = 0;
  Object.entries(templates).forEach(([key, tpl]) => {
    if (low.includes(key.replace("_", " ")) || low.includes(key)) {
      if (!clone.tables.some((t) => t.name === tpl.name)) {
        const tid = `tbl_${tpl.name}`;
        clone.tables.push({
          id: tid,
          name: tpl.name,
          tag: tpl.tag,
          x: 120 + (clone.tables.length % 3) * 330,
          y: 90 + Math.floor(clone.tables.length / 3) * 280,
          description: `Generated table for ${tpl.name}.`,
          columns: tpl.cols.map((c, idx) => ({ id: `c_${tpl.name}_${idx}`, fk: false, unique: false, nullable: false, pk: false, ...c })),
          indexes: [],
        });
        if (tpl.cols.some((c) => c.name === "user_id") && clone.tables.some((t) => t.id === "tbl_users")) {
          clone.relations.push({ id: `rel_u_${tpl.name}`, sourceTable: "tbl_users", sourceCol: "id", targetTable: tid, targetCol: "user_id", cardinality: "1:N", onDelete: "CASCADE" });
        }
        if (tpl.cols.some((c) => c.name === "order_id") && clone.tables.some((t) => t.id === "tbl_orders")) {
          clone.relations.push({ id: `rel_o_${tpl.name}`, sourceTable: "tbl_orders", sourceCol: "id", targetTable: tid, targetCol: "order_id", cardinality: "1:N", onDelete: "CASCADE" });
        }
        added++;
      }
    }
  });

  if (added === 0) {
    // Generic custom entity extraction from nouns/words
    const words = text.replace(/[^a-zA-Z0-9_\s]/g, " ").split(/\s+/).filter((w) => w.length >= 3 && !["add", "create", "table", "with", "schema", "for", "and", "the", "new", "generate"].includes(w.toLowerCase()));
    const targetName = (words[0] || "custom_entity").toLowerCase();
    if (!clone.tables.some((t) => t.name === targetName)) {
      const tid = `tbl_${targetName}_${Date.now() % 1000}`;
      clone.tables.push({
        id: tid,
        name: targetName,
        tag: "core",
        x: 140 + (clone.tables.length % 3) * 320,
        y: 110 + Math.floor(clone.tables.length / 3) * 260,
        description: `Generated from prompt: "${text.slice(0, 80)}"`,
        columns: [
          { id: `c_${tid}_0`, name: "id", type: "uuid", pk: true, fk: false, unique: true, nullable: false, default: "gen_random_uuid()" },
          { id: `c_${tid}_1`, name: "name", type: "varchar(255)", pk: false, fk: false, unique: false, nullable: false, default: "" },
          { id: `c_${tid}_2`, name: "created_at", type: "timestamptz", pk: false, fk: false, unique: false, nullable: false, default: "now()" },
        ],
        indexes: [],
      });
    }
  }
  return clone;
}

export function webAnalysisToDiagramSchema(analysis) {
  const nodesMap = new Map();
  const tables = [];
  const relations = [];
  const edgeSeen = new Set();

  analysis.pages.forEach((page) => {
    (page.graph_nodes || []).forEach((gn) => {
      if (!nodesMap.has(gn.id)) {
        const raw = gn.data || {};
        const cols = Object.entries(raw)
          .filter(([k]) => k !== "@context")
          .slice(0, 8)
          .map(([k, v], idx) => {
            const isRef = typeof v === "object" && v !== null && ("@id" in v || (Array.isArray(v) && v[0]?.["@id"]));
            let tlabel = typeof v;
            if (Array.isArray(v)) tlabel = `array[${v.length}]`;
            else if (v && typeof v === "object") tlabel = v["@type"] || (v["@id"] ? "@id ref" : "object");
            return {
              id: `${gn.id}_c_${idx}`,
              name: k,
              type: String(tlabel).slice(0, 22),
              pk: k === "@id",
              fk: isRef,
              unique: k === "@id" || k === "url",
              nullable: false,
              default: typeof v === "string" ? v.slice(0, 28) : "",
            };
          });
        nodesMap.set(gn.id, true);
        const idx = tables.length;
        tables.push({
          id: gn.id,
          name: `${gn.type}${gn.name ? ` (${gn.name.slice(0, 18)})` : ""}`,
          tag: page.page_type || "seo",
          x: 90 + (idx % 3) * 340,
          y: 70 + Math.floor(idx / 3) * 280,
          description: raw.description || page.canonical_url,
          columns: cols,
          indexes: [],
          pageRef: page.canonical_url,
        });
      }
    });

    (page.graph_edges || []).forEach((e, idx) => {
      const key = `${e.source}|${e.target}`;
      if (!edgeSeen.has(key) && nodesMap.has(e.source) && nodesMap.has(e.target)) {
        edgeSeen.add(key);
        relations.push({
          id: `rel_w_${idx}_${relations.length}`,
          sourceTable: e.source,
          sourceCol: "@id",
          targetTable: e.target,
          targetCol: e.label || "ref",
          cardinality: "1:N",
          onDelete: "LINK",
        });
      }
    });
  });

  return {
    id: `web-${Date.now()}`,
    name: analysis.profile.site_name || "website-schema",
    version: "live",
    tag: "seo",
    tables,
    relations,
  };
}
