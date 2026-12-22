---
name: shadcn
description: Binding dark developer-first UI design system for Valentino Carmona's portfolio, implemented in modular Vanilla CSS consuming centralized tokens from src/css/tokens.css under WCAG 2.2 AA.
---

# Shadcn Dark Developer-First — Portfolio UI Design System

## 1. Authority & Scope

This skill is the binding operational visual guide mandated by `.specify/memory/constitution.md` (Principle V) for all user-facing pages, sections, and components (`src/index.html` and `src/projects/*.html`).

- **Single source of truth for token values:** `src/css/tokens.css`. Never duplicate raw hex codes, pixel radii, font families, or spacing literals in component stylesheets when a token exists.
- **Global foundation:** `src/css/base.css` owns the CSS reset, typography defaults, browser surface styling, `:focus-visible`, `.page`, and `.reveal-up` / `prefers-reduced-motion` rules.
- **Subordination of `impeccable`:** The `impeccable` skill MAY be used as an optional UX critique/audit aid, strictly subordinate to this skill and `src/css/tokens.css`.
- **Governance:** Departing from this dark developer-first system requires a formal constitutional amendment and an updated entry in `docs/producto/PORTFOLIO_TRACEABILITY.md`.

---

## 2. Stack & CSS Architecture

- **Permitted stack:** Pure `HTML5`, `Vanilla CSS`, and `Vanilla JavaScript` under `src/` (published directly to GitHub Pages via `.github/workflows/deploy-pages.yml`). Zero CSS frameworks, zero Tailwind, zero preprocessors, zero runtime UI libraries, and zero build steps.
- **Modular stylesheets:** Keep styles organized per section or layout unit (`src/css/hero.css`, `src/css/about.css`, `src/css/profile.css`, `src/css/projects.css`, `src/css/case-study.css`, etc.) using BEM-like class naming (`.block`, `.block__element`, `.block__element--modifier`).
- **Strict tokenization:** Consume all colors, typography, spacing, layout dimensions, radii, borders, and animation curves via `var(--...)` from `src/css/tokens.css`.
- **New tokens rule:** If a new `SPEC` genuinely needs a visual primitive not yet in `src/css/tokens.css`, add it to `src/css/tokens.css` first (with verified WCAG 2.2 AA contrast if it is a color), never as a scattered hardcoded literal.

---

## 3. Visual Foundations

All values below mirror `src/css/tokens.css` (do not hardcode them in component CSS; reference the custom property).

### 3.1 Color & Surface Hierarchy

| Role | Token | Value | Usage & Constraints |
|---|---|---|---|
| Base canvas | `--color-bg-base` | `#0b0b0d` | Page background, deepest surface |
| Raised surface | `--color-bg-raised` | `#111115` | Cards, panels, code blocks, elevated containers |
| Muted surface | `--color-bg-muted` | `#2a2a32` | Subtle hover fills, compact badges, table headers, dividers |
| Primary text | `--color-text-primary` | `#f0ede8` | Headings, primary copy, active labels (`16.84:1` on base) |
| Secondary text | `--color-text-secondary` | `#8a8a96` | Metadata, subdued copy, accessible default interactive borders (`5.76:1` on base) |
| Tertiary (decorative) | `--color-text-tertiary` | `#4a4a56` | Static hairline borders and decorative rules ONLY — **MUST NOT** be used for readable text or critical interactive borders |
| Accent | `--color-accent` | `#c9a96e` | Warm gold for sparing emphasis, active states, focus rings, key markers (`8.79:1` on base) |
| Accent tint | `--color-accent-dim` | `rgba(201, 169, 110, 0.18)` | Selection highlight, subtle active badge/pill backgrounds |
| Accent hover | `--color-accent-hover` | `#dbbf82` | Interactive hover elevation on gold controls/links |

### 3.2 Semantic Status Tokens

Muted dark-mode tones verified at **>= 4.5:1 WCAG 2.2 AA** across `base`, `raised`, and `muted` surfaces. Use strictly for verifiable technical signals (CI status, coverage indicators, engineering caveats, error/failure states) — never as decorative colors, and never convey state by color alone (always pair with explicit text).

| Status | Foreground Token | Value | Tint Surface Token | Contrast (base / raised / muted) |
|---|---|---|---|---|
| Success | `--color-status-success` | `#5fa87a` | `--color-status-success-dim` (`rgba(95, 168, 122, 0.14)`) | `6.90:1` / `6.61:1` / `4.99:1` |
| Warning | `--color-status-warning` | `#d99b43` | `--color-status-warning-dim` (`rgba(217, 155, 67, 0.14)`) | `8.17:1` / `7.82:1` / `5.91:1` |
| Danger | `--color-status-danger` | `#e07575` | `--color-status-danger-dim` (`rgba(224, 117, 117, 0.14)`) | `6.53:1` / `6.25:1` / `4.72:1` |

### 3.3 Typography

- **Primary UI, headings & body (`--font-sans`):** `Geist`, upright (`font-style: normal`), loaded weights `300`, `400`, `500`, `600`. Headings (`h1`–`h6`) use `--weight-semibold` (`600`), `--leading-tight` (`1.05`), and `--tracking-tight` (`-0.03em`).
- **Technical labels, metadata & code (`--font-mono`):** `DM Mono`, loaded weights `300`, `400`, `500`. Use for section kickers, badges, metrics, code blocks, terminal output, dates, and repository metadata.
- **Scale:** Consume `--text-xs` (`11px`) through `--text-6xl` (`160px`) and leading tokens (`--leading-tight`, `--leading-snug`, `--leading-normal`, `--leading-loose`). Avoid ad-hoc `font-size` values except intentional `clamp()` display titles anchored to the scale.
- **Forbidden fonts:** Do not reintroduce `EB Garamond`, `Fira Code`, or unapproved third-party fonts.

### 3.4 Geometry, Elevation & Layout

- **Borders & radii:** Crisp `1px` borders (`--rule-width: 1px`). Use `--radius-sm` (`4px`) for buttons, badges, inputs, inline code, compact controls, and focus rings; use `--radius-md` (`6px`) for cards, panels, code blocks, tables, and media/diagram frames.
- **Flat elevation:** Separate layers using surface contrast (`--color-bg-base` -> `--color-bg-raised` -> `--color-bg-muted`) and `1px` borders. Do **not** use diffuse drop shadows, glow effects, or glassmorphism.
- **Container primitive:** Wrap every section's inner layout in `.page` (`max-width: var(--page-width)` = `1200px`, centered, `--page-gutter: 2rem`, `--page-gutter-sm: 1.25rem` at `<= 480px`).
- **Responsive breakpoints:**
  - `>= 1440px`: wide/ultrawide breathing room if needed
  - `<= 1024px`: intermediate grid tightening
  - `<= 900px`: tablet / two-to-one column stacking
  - `<= 680px`: primary mobile layout switch
  - `<= 480px`: narrow mobile gutter (`--page-gutter-sm`)
  - `@media (hover: none)`: touch-device adjustments (never hide essential actions behind hover)
- **Motion:** Use `--ease-out-expo` / `--ease-out-quad` and `--duration-fast` (`300ms`), `--duration-base` (`500ms`), or `--duration-slow` (`700ms`). Reveal animations use `.reveal-up` / `.is-visible` and must degrade cleanly under `prefers-reduced-motion: reduce`.

---

## 4. Component Implementation Patterns

Every interactive component MUST define explicit `default`, `:hover`, `:focus-visible`, and `:active` states (plus `:disabled` or `aria-current` where applicable).

### 4.1 Section Framing

- Each major section uses a `<section id="...">` landmark with `aria-labelledby` pointing to its `<h2>`.
- Header rhythm: compact uppercase mono kicker (`--font-mono`, `--text-xs`, `--tracking-widest`, `--color-accent` or `--color-text-secondary`), crisp `Geist` `<h2>`, optional concise lead paragraph (`--color-text-secondary`, max-width `60–68ch`), separated from adjacent sections by a `1px` `--rule-color` rule or deliberate vertical spacing (`--space-16` to `--space-24`).

### 4.2 Panels & Project Summary Cards (`#projects`)

- **Surface:** `background-color: var(--color-bg-raised); border: var(--rule-width) solid var(--color-text-tertiary); border-radius: var(--radius-md);`.
- **Flagship vs. Personal distinction:** Differentiate flagship case studies from personal backend projects via layout prominence, an explicit mono category/context badge (`Flagship · Team (4)` vs. `Personal · Individual`), and a restrained gold border or top/left `1px` accent cue on flagship items — never flashy gradients.
- **Action clarity & valid HTML:** Expose direct external links (GitHub repo, Live Demo if available) alongside the internal case-study link (`projects/<slug>.html`). **Never nest interactive elements** (`<a>` inside `<a>` or `<button>`). Either place explicit sibling action links in the card footer or use an accessible stretched-link pattern where sibling links sit at a higher `z-index`.

### 4.3 Buttons & Action Links

- **Geometry:** `border-radius: var(--radius-sm);` (`4px`), `1px` border.
- **Default border contrast:** Interactive buttons/controls MUST use at least `--color-text-secondary` (or `--color-accent` for primary emphasis) for default borders so they pass WCAG 2.2 AA 1.4.11 (`>= 3:1` non-text contrast). Never use `--color-text-tertiary` as the sole boundary of an interactive button.
- **Variants:**
  - *Primary / Emphasis:* `--color-accent` border + `--color-accent` text on `--color-accent-dim` or transparent base; hover transitions to `--color-accent-hover` and slightly stronger contrast.
  - *Secondary / Ghost:* `--color-text-secondary` border + `--color-text-primary` text on `--color-bg-raised` or transparent; hover highlights border/text with `--color-accent` or `--color-bg-muted`.
- **Touch targets:** At least `24x24px` on desktop and `>= 44x44px` on mobile/touch viewports (`<= 680px` or `hover: none`).

### 4.4 Badges & Technical Tags

- **Style:** `--font-mono`, `--text-xs`, `border-radius: var(--radius-sm)`, `1px` border, compact padding (`--space-1` `--space-2`).
- **Skill-tier honesty (`Engineering Profile`):** Visually and textually separate practical project-proven stack (`--color-text-primary`, `--color-bg-raised`, stronger border) from academic familiarity (`--color-text-secondary`, transparent/base surface, subtle border + explicit group label).
- **Status badges:** Pair `--color-status-*` text and border with `--color-status-*-dim` background (e.g., verified CI passing or coverage badge). Always include clear text; never rely on a colored dot alone.

### 4.5 Case-Study Pages (`src/projects/<slug>.html`)

- **Structure:** Share `src/css/tokens.css`, `src/css/base.css`, and a dedicated `src/css/case-study.css` (referenced relatively from HTML as `../css/...`).
- **Top header block:** Breadcrumb / back link to Home (`../index.html#projects`), project kicker (`Flagship Case Study` / `Personal Project` + `Team` / `Individual`), `<h1>` title, concise engineering summary, and a redundant action bar (GitHub Repository, Live Deployment, Video Walkthrough when available).
- **Readable prose width:** Constrain narrative paragraphs and bullet lists to `60–72ch` while allowing architecture diagrams, tables, and code blocks to expand cleanly up to `--page-width`.
- **Structured depth (`F01`–`F06`):** Keep clear `<h2>`/`<h3>` landmarks following the canonical 8-block sequence (`US-R2-02`): `Overview & Context`, `Problem`, `Architecture`, `Ownership Matrix` (`F04`, supporting both team attribution and 100% solo-ownership variants), `Technical Deep Dive & Decisions` (`Why / Decision / Trade-off / Result`), `AI/SDD Process` (`F03`, strictly optional — omit block and TOC entry completely when not genuinely applied), `Testing & Debugging` (`F05`, evidence-adaptive — render only verifiable sub-blocks or omit cleanly), and `Lessons Learned & Limitations` (`F06`).

### 4.6 Technical Artifacts (Code, Terminal Output, Diagrams)

- **Code & terminal panels:** Wrap `<pre><code>` inside a `--radius-md` container (`--color-bg-raised` or `--color-bg-base` with `1px` `--rule-color` border), optional top metadata bar (`--font-mono`, `--text-xs`, filename/language/command) separated by a `1px` bottom rule.
- **Overflow containment:** Apply `overflow-x: auto` directly on `<pre>` with `tab-size: 2` and readable `--leading-normal` so long lines scroll inside the panel and never cause page-level horizontal overflow.
- **Diagrams & screenshots:** Display inside `--radius-md` bordered frames with `--color-bg-raised` backing, explicit `width`/`height` or aspect ratio to prevent layout shift, concise `<figcaption>` in `--font-mono`/`--text-sm`, and informative `alt` text describing the architecture/protocol flow.

### 4.7 Tables & Ownership Matrix (`F04`)

- Wrap every `<table>` inside a `.table-scroll` container (`overflow-x: auto; max-width: 100%; border: 1px solid var(--color-text-tertiary); border-radius: var(--radius-md);`) so narrow viewports never break layout.
- Style `<thead>` with `--color-bg-muted` or `--color-bg-raised`, `--font-mono`, `--text-xs`, uppercase tracking, and `1px` horizontal row rules (`--color-text-tertiary`).
- In `F04` Ownership Matrices, visually emphasize personal contribution columns/badges (`Implemented`, `Diagnosed`, `Proposed`, `Contributed to`) separately from team-owned deliverables so authorship boundaries are scannable in seconds.

### 4.8 Global Navigation (`SPEC-10`)

- Compact, restrained sticky/fixed bar (`--color-bg-base` with `1px` bottom `--rule-color`) that never crowds or obscures the Hero framing.
- Links use `--font-mono` or `--font-sans` at `--text-sm`, clear hover and `aria-current="page"` / active state in `--color-accent`, plus a skip-to-content link (`.skip-link`) targeting `#main-content`.
- On mobile (`<= 680px`), collapse cleanly into an accessible toggle button (`>= 44x44px`, `aria-expanded`, `aria-controls`, `Escape` closes menu, focus managed cleanly) with zero external JS libraries.

---

## 5. Accessibility Requirements (WCAG 2.2 AA — Non-Negotiable)

- **Text contrast:** `>= 4.5:1` for normal text, `>= 3:1` for large text (`>= 18pt` / `24px` or `>= 14pt` / `18.67px` bold). Never reduce text contrast via `opacity` tricks or `--color-text-tertiary`.
- **Non-text UI contrast (WCAG 1.4.11):** `>= 3:1` for interactive control borders, icons carrying meaning, and focus indicators.
- **Keyboard-first operability:** Every interactive element must be reachable and operable via keyboard (`Tab`, `Shift+Tab`, `Enter`, `Space`, `Escape`). Never remove `:focus-visible` (`2px solid var(--color-accent); outline-offset: 3px;`).
- **Landmarks & headings:** One `<h1>` per page, sequential heading levels (`h1` -> `h2` -> `h3` without skipping levels for styling), semantic landmarks (`<header>`, `<nav>`, `<main>`, `<section>`, `<footer>`), and `aria-live="polite"` for transient feedback (e.g., email copy confirmation).
- **Reduced motion:** Every section stylesheet that adds transitions or animations MUST include a `@media (prefers-reduced-motion: reduce)` block disabling movement/transitions.
- **Zero horizontal overflow:** Verified across `320px`, `375px`, `768px`, `1280px`, and `1440px+` viewports.

---

## 6. Anti-Patterns & Prohibited Implementations

- **NO light mode** (`#FFFFFF` canvases, dark-on-light shadcn defaults).
- **NO frameworks or utility libraries** (Tailwind, Bootstrap, React, icon CDNs, CSS-in-JS).
- **NO raw visual literals** scattered in component CSS when a token belongs in `src/css/tokens.css`.
- **NO blurry drop shadows, neon glows, gradients-as-decoration, or glassmorphism**.
- **NO generic stock photos, decorative illustrations without technical purpose, logo walls, or skill percentage bars**.
- **NO excessive, continuous, or attention-competing animations**.
- **NO nested clickable elements** or click-only `<div>` controls where native `<a>` / `<button>` belongs.
- **NO copy hype or unverified metrics** (enforced jointly with Constitution Principle I).

---

## 7. Per-SPEC Visual & Accessibility QA Checklist

Run this checklist before closing any `SPEC-xx` (Constitution Quality Gate #3):

- [ ] **Token compliance:** Zero unauthorized hardcoded hex colors, font families, or border radii in modified `src/css/*.css`; all primitives consumed via `var()` from `src/css/tokens.css`.
- [ ] **Visual consistency:** Dark surfaces (`#0b0b0d` / `#111115` / `#2a2a32`), `Geist` + `DM Mono`, `4px`/`6px` radii, `1px` borders, no drop shadows, `.page` `1200px` alignment preserved.
- [ ] **Contrast (WCAG 2.2 AA):** All readable text `>= 4.5:1`; all interactive borders/icons `>= 3:1`; `--color-text-tertiary` used strictly for decorative rules/static container borders.
- [ ] **Keyboard & focus:** Full `Tab` walkthrough passes with visible `--color-accent` focus ring, logical tab order, and working `Enter`/`Space`/`Escape` handlers.
- [ ] **Semantics & ARIA:** Valid landmarks, unbroken heading hierarchy (`h1` -> `h2` -> `h3`), informative `alt`/`aria-label`, `aria-live` on dynamic feedback.
- [ ] **Responsive & targets:** Tested in desktop (`1280px`+) and mobile (`375px`) viewports with zero horizontal overflow and `>= 44x44px` mobile touch targets.
- [ ] **Reduced motion & runtime:** Verified with `prefers-reduced-motion: reduce`, zero broken links (`404`), and zero browser console errors.
