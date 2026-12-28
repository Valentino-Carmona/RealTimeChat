# Cross-Module Domain Contract: `blocking` Port & Cross-Sprint Closures

**Feature**: `006-blocking-and-privacy` | **Date**: 2026-12-27 | **Scope**: Backend Modular Monolith (`Constitution Principle III & V`)

This document defines the authoritative internal Python contract exposed by `backend/app/modules/blocking/` (`BlockingQueryPort` and `BlockingService`) for `conversations`, `messaging`, and downstream Sprints 5, 6, and 8 (`007`, `008`, `010`), preserving the strictly acyclic module DAG:

```text
messaging ──► conversations ──► blocking ──► realtime ──► accounts
                                                ▲
                                  (010 injects BlockStateChecker via app.state)
```

---

## 1. Authoritative Domain Types (`app/modules/blocking/domain/entities.py`)

```python
@dataclass(frozen=True, slots=True)
class BlockPairState:
    viewer_blocks_partner: bool
    partner_blocks_viewer: bool

    @property
    def is_blocked_between(self) -> bool:
        """True iff either user currently blocks the other (INV-7)."""
        return self.viewer_blocks_partner or self.partner_blocks_viewer
```

---

## 2. Authoritative Query Port (`app/modules/blocking/domain/ports.py`)

```python
class BlockingQueryPort(Protocol):
    async def is_blocked(self, *, blocker_id: UUID, blocked_id: UUID) -> bool:
        """Return True iff blocker_id currently blocks blocked_id (directional)."""
        ...

    async def is_blocked_between(self, *, user_a_id: UUID, user_b_id: UUID) -> bool:
        """Return True iff blocks(A, B) OR blocks(B, A) (bidirectional, INV-7)."""
        ...

    async def get_block_state_between(
        self,
        *,
        viewer_id: UUID,
        partner_id: UUID,
    ) -> BlockPairState:
        """Return both directional flags for server-side decision making.
        Callers MUST NEVER expose partner_blocks_viewer to clients (INV-2).
        """
        ...

    async def get_blocked_partner_ids(
        self,
        *,
        blocker_id: UUID,
        candidate_ids: set[UUID],
    ) -> set[UUID]:
        """Batch lookup of candidate_ids blocked by blocker_id (avoids N+1 queries)."""
        ...
```

---

## 3. Active Consumers in `006-blocking-and-privacy`

| Consumer Module | Method / Query Used | Enforced Invariant |
| --- | --- | --- |
| `messaging` (`send_message`) | `get_block_state_between(sender_id, partner_id)` under `conversations` `FOR UPDATE` lock | Rejects `403 conversation_blocked` when `viewer_blocks_partner`; persists isolated `visible_only_to_user_id = sender_id` when `partner_blocks_viewer` (`INV-2`, `INV-3`, `INV-4`). |
| `conversations` (`list_visible_dms`, `get_conversation_for_member`, `search_combined`) | SQL `EXISTS (SELECT 1 FROM user_blocks WHERE blocker_user_id = :user_id AND blocked_user_id = u.id)` (or `get_blocked_partner_ids`) | Populates viewer-only `is_blocked_by_me` without ever leaking `partner_blocks_viewer` (`INV-2`, `INV-3`). |

---

## 4. Downstream Cross-Sprint Closures (`INV-7`, `A-004`)

`006-blocking-and-privacy` establishes and verifies `BlockingQueryPort` with unit and PostgreSQL integration tests so downstream sprints enforce block boundaries against one single source of truth without schema changes to `user_blocks`:

| Downstream Spec | Backlog Story | Port Call | Required Enforcement |
| --- | --- | --- | --- |
| **Sprint 5 (`007-message-actions-and-search`)** | `US-06` Scenario 4, `US-31`, `US-32` | `is_blocked_between(user_id, partner_id)` | In any DM where `is_blocked_between == True`, editing or deleting prior messages is disabled and authoritatively refused on the server even within the 15-minute UTC window. Restores when `is_blocked_between == False`. |
| **Sprint 6 (`008-groups-creation-and-membership`)** | `US-06` Story, `US-07`, `US-09` Scenario 1 | `is_blocked(blocker_id=target_user_id, blocked_id=actor_user_id)` | If `target` blocks `actor`, `actor` cannot add `target` to any new or existing group; already-shared groups continue operating normally for both. Restores when `target` unblocks `actor`. |
| **Sprint 8 (`010-presence-typing-and-receipts`)** | `US-06` Scenario 3, `US-09` Scenario 1, `US-14`, `US-36`–`US-38` | `is_blocked_between(user_a_id, user_b_id)` (injected via `app.state` to avoid `realtime -> blocking` import cycle) + `messages.visible_only_to_user_id IS NOT NULL` | Hide `"Online"`, `"Last seen"`, and typing indicators bidirectionally whenever `is_blocked_between == True`; hold messages with `visible_only_to_user_id IS NOT NULL` permanently at `"Sent"` (never `Delivered` or `Read`). Presence/typing restore when `is_blocked_between == False`. |
