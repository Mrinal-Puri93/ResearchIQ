# ResearchIQ UI Upgrade Plan (Phase A Inspection & Phase B Blueprint)

> **Scope & Guardrails:** Extend and refine the existing React + TypeScript + Tailwind CSS frontend in place. No new project, no rewrite, no file deletions, and no breaking changes to FastAPI contracts (`/api/v1/*`), database schemas, JWT authentication, or React Router routes.

---

## 1. Existing Frontend Inspection Summary

### 1.1 Folder Structure (`frontend/`)
- Build & config: `index.html`, `package.json`, `vite.config.ts` (`@` alias -> `./src`, Vitest + `jsdom`), `tailwind.config.ts`, `postcss.config.js`, `tsconfig.json`, `Dockerfile`, `nginx.conf`.
- App entry & global styling: `src/main.tsx`, `src/App.tsx`, `src/index.css`.
- Layout & global chrome (`src/components/layout/`):
  - `AppLayout.tsx` — responsive shell (`Sidebar`, `Topbar`, `CommandPalette`, route transition wrapper `.rq-page-enter`).
  - `Sidebar.tsx` — fixed mobile drawer / static `w-64` desktop rail with `NAV_ITEMS` (9 routes) and workspace footer.
  - `Topbar.tsx` — sticky header with mobile menu trigger, `Quick Jump` (`Ctrl K`) button, live `/health` status `Badge`, and theme toggle.
  - `CommandPalette.tsx` — `Ctrl+K` / `Cmd+K` keyboard dialog filtering routes, actions, and papers from `apiClient.listPapers()`.
- UI primitives (`src/components/ui/`):
  - `badge.tsx`, `button.tsx`, `card.tsx` (with `interactive?: boolean`), `hover-card.tsx`, `input.tsx`, `markdown-renderer.tsx`, `skeleton.tsx`, `state-views.tsx` (`EmptyState`, `ErrorState`), `toast.tsx`, `tooltip.tsx` (`TooltipProvider`, `Tooltip`, `SimpleTooltip`).
- Feature modules (`src/features/`):
  - `dashboard/DashboardPage.tsx` — 4 KPI `HoverCard` metrics + progress bars, Recharts 7-day `AreaChart`, Quick Actions, Recent Uploads, Recent Queries.
  - `papers/PapersPage.tsx`, `PaperDetailPage.tsx`, `UploadPaperModal.tsx` — Qdrant embedding status overview + progress bar, semantic search, sortable library table, PDF preview iframe + page navigation, sections/chunks/references tabs, drag-and-drop upload modal.
  - `assistant/AssistantPage.tsx` — 3-column layout: Research Sessions + Paper Scope checkboxes, grounded chat thread with SSE streaming + inline `[S#]` citation chips/previews + starter prompts, and Retrieved Evidence / Pipeline Trace (`Vector`, `BM25`, `RRF`, `Reranked`).
  - `compare/ComparePage.tsx`, `gaps/GapsPage.tsx`, `review/ReviewPage.tsx` — multi-paper agent workflows (`compare`, `research_gaps`, `literature_review`), saved run loaders, comparison matrix, 3-tier gap cards, and Markdown review export.
  - `graph/GraphPage.tsx` & `graph/KnowledgeGraphCanvas.tsx` — interactive SVG force-layout graph with entity color coding (`Paper`, `Author`, `Algorithm`, `Dataset`, `ResearchTopic`, `Methodology`, `Limitation`), node hover popup, label filters, Entity Inspector drawer, Shared Entities panel, and Graph RAG query runner.
  - `evaluation/EvaluationPage.tsx` — benchmark runner form, RAGAS/Retrieval/Citation/Latency KPI cards, Recharts `BarChart`s, evaluation history table, and methodology notes.
  - `settings/SettingsPage.tsx` — JWT auth (`login`/`register`/`logout`), theme buttons, live infrastructure readiness cards.
- State, types, API & tests:
  - `src/lib/auth.tsx`, `src/lib/theme.tsx`, `src/lib/utils.ts`
  - `src/services/apiClient.ts`, `src/types/api.ts`
  - `src/test/setup.ts` + 7 test suites in `src/__tests__/` (`apiClient`, `assistant`, `commandPalette`, `components`, `hover`, `navigation`, `upload`).

### 1.2 Installed Dependencies (`frontend/package.json`)
- **Runtime**: `react` (`^18.3.1`), `react-dom` (`^18.3.1`), `react-router-dom` (`^6.28.0`), `@tanstack/react-query` (`^5.60.5`), `@radix-ui/react-dialog` (`^1.1.2`), `@radix-ui/react-slot` (`^1.1.0`), `@radix-ui/react-tabs` (`^1.1.1`), `@radix-ui/react-tooltip` (`^1.1.4`), `lucide-react` (`^0.460.0`), `recharts` (`^2.13.3`), `class-variance-authority` (`^0.7.1`), `clsx` (`^2.1.1`), `tailwind-merge` (`^2.5.5`).
- **Tooling**: Vite `5.4.21`, TypeScript, Tailwind CSS `3.4.15`, Vitest `2.1.9`, Testing Library (`@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`).
- **Assessment**: No new third-party dependencies are required for Phase B. Interactive charts (`recharts`), icons (`lucide-react`), accessible primitives (`@radix-ui/*`), and styling (`tailwindcss`) already cover all requirements.

### 1.3 Styling, Design Tokens & Theme Settings
- `tailwind.config.ts` uses `darkMode: ["class"]` mapped to CSS variables (`background`, `foreground`, `card`, `primary`, `secondary`, `destructive`, `muted`, `accent`, `border`, `input`, `ring`, `radius`) plus `Inter` (`sans`) and `JetBrains Mono` (`mono`).
- `src/index.css` preserves Light Mode (`:root`) and defines Midnight Black `.dark` tokens (`#080808` background, `#151515` card, `#1C1C1C` secondary, `#292929` border, `#A78BFA` violet primary), `.rq-glass` (`backdrop-blur-md`), `.rq-page-enter`, pointer-fine zoom utilities (`.rq-zoom-card`, `.rq-zoom-btn`, `.rq-zoom-nav`, `.rq-zoom-icon`, `.rq-graph-node`), and `@media (prefers-reduced-motion: reduce)` guards.
- `ThemeProvider` (`src/lib/theme.tsx`) persists `"light" | "dark"` under `localStorage["researchiq-theme"]`.

### 1.4 Routing, Authentication & Backend API Integration
- `App.tsx` renders 10 nested routes under `<AppLayout />`: `/`, `/papers`, `/papers/:paperId`, `/assistant`, `/compare`, `/gaps`, `/review`, `/graph`, `/evaluation`, `/settings` (with `<Navigate to="/" replace />` fallback).
- `AuthProvider` (`src/lib/auth.tsx`) reads `researchiq-auth-token` from `localStorage`, hydrates user via `GET /auth/me`, and exposes `login`, `register`, and `logout`.
- `apiClient.ts` talks to `${VITE_API_BASE_URL || "http://localhost:8000/api/v1"}` via typed `fetch`, XHR upload progress (`POST /papers/upload`), and SSE streaming (`POST /rag/query/stream`).

---

## 2. Phase B Implementation Plan

### Milestone 1 — Glassmorphism Card & Surface System
- **Objective**: Elevate surface hierarchy with restrained glassmorphism (`backdrop-blur`, hairline inner highlight, translucent dark charcoal layers) without harming readability on dense tables or large containers.
- **Modifications**:
  - `frontend/src/index.css`: Add `.rq-glass-card` utility (`bg-card/85 backdrop-blur-md` light; `rgba(21, 21, 21, 0.78)` + subtle `1px` top/edge inner highlight `inset 0 1px 0 0 rgba(255,255,255,0.05)` dark) respecting dark/light parity.
  - `frontend/src/components/ui/card.tsx`: Add optional `variant?: "default" | "glass"` prop on `CardProps` while keeping `interactive?: boolean` intact and preserving existing `<Card>` call sites seamlessly.
  - Apply `variant="glass"` selectively to focal surfaces: Dashboard 4 KPI cards & activity panel, Assistant conversation/evidence cards, Graph inspector cards, Evaluation KPI cards, and Settings readiness panel.

### Milestone 2 — Premium Data Visualizations
- **Objective**: Upgrade charts into crisp interactive academic analytics visualizations backed strictly by real backend metrics (no fabricated series).
- **New reusable component**:
  - `frontend/src/components/ui/chart-tooltip.tsx`: Reusable glassmorphic Recharts custom `<ChartTooltip />` showing aligned label header, color swatch dots, formatted numbers (`tabular-nums`), and unit suffixes (`ms`, `%`, `runs`) cleanly in both Light and Midnight Black themes.
- **Modifications**:
  - `frontend/src/features/dashboard/DashboardPage.tsx`:
    - Upgrade the 7-day `AreaChart` with `<ChartTooltip />`, refined dashed gridlines (`strokeOpacity={0.45}`), interactive clickable `<Legend />` series toggling (`Queries` / `Uploads`), and clean empty-activity callout when all 7-day values are zero.
    - Keep KPI ratio progress bars and add concise numeric tooltips (`processed / total`, `indexed / total`).
  - `frontend/src/features/evaluation/EvaluationPage.tsx`:
    - Connect both `BarChart` views (`Architecture Quality Comparison` and `Retrieval & Response Latency`) to `<ChartTooltip />` with formatted `%` / `ms` readouts, interactive legend toggles to isolate individual metrics/architectures, and refined bar spacing.

### Milestone 3 — Premium Collapsible Sidebar
- **Objective**: Upgrade `Sidebar.tsx` into a modern collapsible navigation rail while keeping mobile drawer navigation intact and untouched in routes.
- **Modifications**:
  - `frontend/src/components/layout/Sidebar.tsx`:
    - Add `collapsed` and `onToggleCollapse` props (persisted via `localStorage` in `AppLayout.tsx`, plus keyboard shortcut `[` / toggle button in sidebar header/footer).
    - Smoothly transition desktop width between `w-64` (expanded) and `w-[72px]` (icon-rail collapsed) with centered icons, hidden/faded text labels, compact `RQ` header mark, collapsed user avatar badge, and automatic right-side `SimpleTooltip` visibility showing route label + description when collapsed.
  - `frontend/src/components/layout/AppLayout.tsx`:
    - Manage `sidebarCollapsed` state cleanly alongside mobile `sidebarOpen` and `commandOpen` (`Ctrl+K`).

### Milestone 4 — Interactive Knowledge Graph Upgrades
- **Objective**: Make the Research Knowledge Graph genuinely explorable via smooth zoom, pan, focus-centering, edge filtering, and clear node-relation controls while keeping existing `GraphViewResponse` / `GraphNodeDetailResponse` APIs untouched.
- **Modifications**:
  - `frontend/src/features/graph/KnowledgeGraphCanvas.tsx`:
    - Add pointer **drag-to-pan** (`panOffset` `{ x, y }`), **mouse-wheel zoom** (clamped `0.5x`–`2.2x`), **"Fit / Reset View"** button (`resetView`), and optional **center-on-selected node** action.
    - Add subtle directional edge styling (opacity hierarchy, hovered/selected edge weight + relation pill background for readability over crossing lines).
    - Add **quick legend category toggle/highlight** right in the footer bar so hovering or clicking a legend item (`Paper`, `Algorithm`, `Dataset`, etc.) highlights matching nodes on the canvas.
    - Ensure keyboard focus (`Enter`/`Space`) and touch tap remain frictionless (`touch-action` awareness so page scrolling isn't hijacked).
  - `frontend/src/features/graph/GraphPage.tsx`:
    - Add an edge relation-type filter dropdown/chip strip derived dynamically from `view.edges` (real edges only), plus a quick "Focus Selected" sync between Inspector and Canvas.

### Milestone 5 — Global UI Improvements & Verification
- **Objective**: Unify dropdowns/controls, keyboard accessibility, feedback states, and responsive polish across all remaining pages without touching backend logic.
- **New reusable component**:
  - `frontend/src/components/ui/select.tsx`: Clean accessible `<Select>` styling wrapper matching Midnight Black `#151515` / `#292929` inputs with custom chevron icon and consistent focus ring (backward-compatible native `<select>` wrapper so all existing `onChange` and Testing Library queries stay 100% intact).
- **Modifications**:
  - Replace raw unstyled `<select>` elements in `PapersPage.tsx`, `PaperDetailPage.tsx`, `GraphPage.tsx`, and `EvaluationPage.tsx` with `<Select>`.
  - `CommandPalette.tsx`: Enhance with grouped section headings (`Navigate`, `Actions`, `Research Papers`), `Ctrl+K` hint badge in `Topbar`, and focus restoration on close.
  - Verify responsive layout at mobile (`375px`), tablet (`768px`), and desktop (`1280px+`), light/dark parity, and `prefers-reduced-motion`.
- **Testing & Build Verification (Phase B)**:
  - Extend `src/__tests__/navigation.test.tsx` (sidebar collapse toggle + persisted width state), `src/__tests__/hover.test.tsx` (graph pan/reset/legend highlight), and `src/__tests__/components.test.tsx` (`Select` + `ChartTooltip`).
  - Run `npm run lint` (`tsc --noEmit`), `npm test` (`vitest run`), and `npm run build` (`tsc -b && vite build`) inside `frontend/`.

---

## 3. Summary Table of Planned File Changes

| Action | File | Purpose |
|---|---|---|
| Modify | `frontend/src/index.css` | `.rq-glass-card` glass surface utility & subtle edge highlights |
| Modify | `frontend/src/components/ui/card.tsx` | Add `variant="glass"` support to `Card` |
| Create | `frontend/src/components/ui/chart-tooltip.tsx` | Glassmorphic custom Recharts tooltip component |
| Create | `frontend/src/components/ui/select.tsx` | Consistent accessible styled `<Select>` wrapper |
| Modify | `frontend/src/components/layout/Sidebar.tsx` | Desktop collapsible rail mode (`w-[72px]` / `w-64`), `[` / button toggle, collapsed icon tooltips |
| Modify | `frontend/src/components/layout/AppLayout.tsx` | Persist `sidebarCollapsed` state & layout synchronization |
| Modify | `frontend/src/components/layout/CommandPalette.tsx` | Section group headers & focus restoration |
| Modify | `frontend/src/features/dashboard/DashboardPage.tsx` | Glass KPI cards, `<ChartTooltip />`, interactive chart legend toggles |
| Modify | `frontend/src/features/graph/KnowledgeGraphCanvas.tsx` | Drag pan, wheel zoom, reset/fit view, readable edge labels, interactive legend highlight |
| Modify | `frontend/src/features/graph/GraphPage.tsx` | Dynamic edge-relation filter & unified `<Select>` |
| Modify | `frontend/src/features/evaluation/EvaluationPage.tsx` | Glass KPI cards, `<ChartTooltip />`, legend toggles, `<Select>` |
| Modify | `frontend/src/features/papers/PapersPage.tsx`, `PaperDetailPage.tsx` | Unified `<Select>` & glass status cards |
| Modify | `frontend/src/features/assistant/AssistantPage.tsx`, `settings/SettingsPage.tsx` | Glass surface accents on inspector/readiness cards |
| Modify | `frontend/src/__tests__/navigation.test.tsx`, `hover.test.tsx`, `components.test.tsx` | Unit tests for collapsible sidebar, graph interactions, `<ChartTooltip />`, `<Select>` |

**No backend files (`backend/`), API endpoints, database models, or package dependencies will be altered.**
