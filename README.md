# SchemaCraft AI — Schema Modeling & Structured Data IDE

**SchemaCraft AI** is a precision developer workspace for designing relational database schemas (`SQL` / `Prisma` / `JSON Schema`) and generating validated Schema.org `@graph` structured data & multi-tab Google Docs from live websites.

## Quickstart

```bash
pip install -r requirements.txt
python3 app.py --host 127.0.0.1 --port 8090
```

- Open `http://127.0.0.1:8090/` for the **Overview & Quick Launch** page.
- Open `http://127.0.0.1:8090/studio` for the **4-Zone Schema IDE** (pre-loaded with the seeded `commerce-core` e-commerce schema: `users`, `orders`, `products`, `payments`, `reviews`).

### Headless CLI Mode

```bash
python3 app.py --cli https://maisonmetier.com/ --max-pages 8 --out-md maison-metier-schema.md
```

## Design System

SchemaCraft AI uses a neutral, high-density developer-tool design system defined in [`static/tokens.css`](static/tokens.css) and [`static/components.css`](static/components.css):

- **Palette:** Warm-gray / stone neutral scale (`50`–`950`) paired with a single muted slate-blue accent (`#3b556e` light / `#6382a0` dark) reserved for focus rings, active selection, and primary CTAs. Diff rows use muted gray-tinted tones rather than saturated red/green.
- **Themes:** Light (`stone-100` canvas, `#ffffff` elevated nodes) and Dark (`#121110` warm near-black charcoal canvas, `#1f1d1b` elevated nodes) toggled via `[data-theme]`.
- **Typography & Spacing:** `Inter` for UI controls (`12–14px`), `JetBrains Mono` for SQL/Prisma/JSON code, table names, columns, and types, built on a strict `4px` spacing scale, `1px` hairline borders, `6–8px` radii, and `120–180ms ease-out` transitions.
- **4-Zone IDE Shell:**
  1. **Left Sidebar (`260px`, collapsible / mobile drawer):** Projects, schema versions (`v1.0`, `v1.1`), table search, tag filters, and table tree.
  2. **Center Canvas:** Grid-snapped dot canvas with interactive table nodes (PK/FK/UQ/nullable badges), smooth-step orthogonal relation edges (`1:1`, `1:N`, `N:M`), minimap, zoom controls, auto-layout, and Shift multi-select.
  3. **Right Inspector (`320px`, collapsible / mobile drawer):** Inline editing tabs for `Table`, `Column`, `Relation`, and `Indexes`.
  4. **Bottom Dock (resizable / mobile bottom sheet):** Tabs for `AI Prompt`, `Generated SQL` (`PostgreSQL` / `MySQL` / `SQLite`), `Prisma`, `JSON Schema`, `Diff`, `Validation` (click-to-focus on canvas), and `Logs`.
- **Keyboard Shortcuts:** `⌘K` Command Palette, `⌘Z` / `⌘⇧Z` Undo/Redo, `⌘B` Toggle Sidebar, `⌘I` Toggle Inspector, `⌘J` Toggle Dock, `Esc` Close dialogs.

## Running Tests

```bash
pytest -v
```
