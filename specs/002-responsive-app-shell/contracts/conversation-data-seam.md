# Contract: Frontend Conversation-Data Integration Seam (`002-responsive-app-shell`)

**Date**: 2026-12-25  
**Module**: `frontend/src/features/shell/conversation-data.tsx`  
**Scope**: Frontend-only cross-module & automated-verification seam (`FR-015`, `FR-016`, `INV-5`). Zero backend endpoints, WebSocket events, or database changes in Sprint 1.

---

## 1. Public TypeScript Interface

```ts
export interface ConversationSummary {
  readonly id: string;
  readonly title: string;
}

export interface ConversationDataProviderProps {
  readonly value: readonly ConversationSummary[];
  readonly children: React.ReactNode;
}

export function ConversationDataProvider(props: ConversationDataProviderProps): React.JSX.Element;
export function useConversations(): readonly ConversationSummary[];
```

- **Channel / Boundary**: In-process React Context (`ConversationDataContext`).
- **Validation**:
  - Production builds return a frozen empty array (`EMPTY_CONVERSATIONS: readonly ConversationSummary[] = Object.freeze([])`) when no provider is mounted.
  - When a caller provides `value` via `ConversationDataProvider` (Vitest unit tests in Sprint 1; real TanStack Query conversation list starting in `003-direct-messages-and-text-core`), `useConversations()` returns that array directly.
  - Items with duplicate `id` values are expected to be deduplicated by the supplier (the test-seam normalizer enforces deduplication automatically, keeping first occurrence).

---

## 2. E2E-Only Runtime Seam (Build-Time Gated)

- **Gate flag**: `import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true"`
  - **Evaluation rule**: Read `import.meta.env.VITE_ENABLE_SHELL_TEST_SEAM === "true"` **inside the hook/helper** (never hoisted to a module-top-level constant) so Vitest `vi.stubEnv` toggles work cleanly without module resets while Vite still statically replaces the flag and dead-code-eliminates the test branch in production builds.
  - **Production Render Static Site**: MUST NOT set `VITE_ENABLE_SHELL_TEST_SEAM`. Vite statically replaces the flag so the runtime hook is tree-shaken out of the production bundle; `useConversations()` strictly returns `[]` even if someone modifies `window` in DevTools.
  - **CI E2E job (`.github/workflows/ci.yml`) & local Playwright runs**: set `VITE_ENABLE_SHELL_TEST_SEAM="true"` during `npm run build` / `vite preview`.
- **Window property & event** (active ONLY when `VITE_ENABLE_SHELL_TEST_SEAM === "true"` and no `ConversationDataProvider` wraps the tree):
  - Property: `window.__RTC_SHELL_TEST_CONVERSATIONS__?: unknown`
  - Change notification event: `window.dispatchEvent(new CustomEvent("rtc:test-conversations-change"))`
  - Input normalization: accepts an array of plain objects (`Object.prototype` or `null` prototype; property reads wrapped in `try/catch`) where `typeof item.id === "string" && item.id.trim().length > 0` and `item.id` is URL-segment-safe (not `"."`, not `".."`, no `"/"`, and encodable with `encodeURIComponent`), and `typeof item.title === "string" && item.title.trim().length > 0`, deduplicated by `id`. Returned arrays and items are deeply frozen (`Object.freeze`). Any missing, non-array, throwing-getter, or invalid value normalizes safely to `[]` (no thrown errors).
  - Default when unset: `[]` (preserves 100% of `001` Playwright tests expecting zero conversations).

---

## 3. Forward Compatibility Seam (`003-direct-messages-and-text-core` & Later)

- Starting in `003-direct-messages-and-text-core`, the application wraps `AppShell` (or the authenticated route branch) in `<ConversationDataProvider value={realConversations}>` sourced from TanStack Query (`GET /api/v1/conversations`), keeping `AppShell`'s layout, responsive switching, history invariants, focus handling, and empty-state logic intact.
- `002`'s active conversation panel body exposes a dedicated open container ready to host the message feed and composer in `003` without altering header or navigation contracts.
- When `003` replaces the empty Sprint 1 seam with real conversations, the build-time `VITE_ENABLE_SHELL_TEST_SEAM` hook may be retired cleanly in favor of real PostgreSQL-backed E2E fixtures.

---

## 4. Compatibility & Security Guarantees

- **Zero backend / API changes**: Existing `/api/v1/auth/*`, `/api/v1/users/me`, `/health`, and `/api/v1/__test__/*` endpoints from `001` remain completely unchanged.
- **Zero demo leakage**: Real production users strictly see `[]` with zero synthetic data, zero placeholder messages, and zero non-functional controls (`INV-5`).
- **Error semantics**: Invalid seam payloads degrade silently to `[]` without throwing or exposing stack traces.
