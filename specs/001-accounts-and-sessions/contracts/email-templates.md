# Contract: Transactional Email Port & Templates (`001-accounts-and-sessions`)

**Date**: 2026-12-22  
**Port location**: `backend/app/modules/accounts/domain/ports.py` (`EmailSender`)  
**Production adapter**: `backend/app/modules/accounts/infrastructure/brevo_email.py` (**Brevo** transactional HTTP Email API via `httpx`)  
**Test adapter**: `backend/app/modules/accounts/infrastructure/fake_email.py` (strictly restricted to `APP_ENV=test`)  
**Language**: English only (`A-010`, Constitution Principle II).

---

## `EmailSender` Port Interface

```python
class EmailMessage(Protocol / frozen dataclass):
    to_email: str
    to_name: str
    subject: str
    text_content: str
    html_content: str
    email_type: Literal["password_recovery", "welcome", "sign_in_alert", "password_changed"]

class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None:
        """Deliver one transactional email or raise EmailDeliveryError."""
```

- **Fail-fast boot guard**: On application startup, if `APP_ENV != "test"`, `EMAIL_PROVIDER` MUST equal `"brevo"` and both `BREVO_API_KEY` and `EMAIL_FROM_ADDRESS` MUST be non-empty. Otherwise the application refuses to start (enforces Constitution Principle VI and `A-012`).
- **Delivery policy (`R-02`)**:
  - Dispatched post-commit via FastAPI `BackgroundTasks`.
  - `httpx` timeouts: `connect=5.0s`, `read=10.0s`, `write=5.0s`, `pool=5.0s`.
  - Bounded retries: up to 2 retries with backoff (`0.5s`, `1.5s`) exclusively on network errors, timeouts, HTTP `429`, or HTTP `5xx`. No retry on HTTP `400`/`401`/`403`.
  - Structured JSON log fields permitted: `event`, `email_type`, `provider="brevo"`, `attempt`, `status_code`, `outcome`.
  - **Forbidden in logs (`FR-033`)**: `BREVO_API_KEY`, `to_email` (optional hash or omit), `html_content`, `text_content`, recovery token, recovery link URL.

---

## Brevo HTTP API Mapping

- **Method & URL**: `POST https://api.brevo.com/v3/smtp/email`
- **Headers**:
  - `api-key: <BREVO_API_KEY>`
  - `Content-Type: application/json`
  - `Accept: application/json`
- **Request JSON Payload**:
  ```json
  {
    "sender": {
      "name": "<EMAIL_FROM_NAME>",
      "email": "<EMAIL_FROM_ADDRESS>"
    },
    "to": [
      {
        "email": "<message.to_email>",
        "name": "<message.to_name>"
      }
    ],
    "subject": "<message.subject>",
    "textContent": "<message.text_content>",
    "htmlContent": "<message.html_content>"
  }
  ```
- **HTML escaping**: Every dynamic user string inserted into `html_content` (such as `display_name`, `username`, and `reset_url`) MUST be escaped via `html.escape(..., quote=True)` to prevent HTML injection in email clients. Plain-text `text_content` is always included alongside `html_content`.

---

## Transactional Email Catalog

| `email_type` | Trigger | Blocking? | Subject | Required Content |
| --- | --- | --- | --- | --- |
| `welcome` | `POST /api/v1/auth/register` (`201 Created`). **Only** email sent on registration (no `sign_in_alert`, per Clarification 2026-12-22). | Non-blocking (`INV-8`, `FR-009`, `SC-006`) | `Welcome to RealTimeChat` | Greets user by `display_name`, confirms account creation with their `username` (original casing), notes no further verification step is needed. Zero secrets or tokens. |
| `sign_in_alert` | `POST /api/v1/auth/login` (`200 OK`) — explicit sign-ins only (`US-02`). | Non-blocking (`INV-8`, `FR-013`, `SC-006`) | `New sign-in to your RealTimeChat account` | Greets user by `display_name`, reports UTC timestamp (`YYYY-MM-DD HH:MM UTC`) of the new sign-in, and advises resetting password via `{FRONTEND_BASE_URL}/forgot-password` if unauthorized. |
| `password_recovery` | `POST /api/v1/auth/password-recovery/request` when `email_normalized` matches an account. | Post-response background dispatch (`INV-5`, `A-007`) | `Reset your RealTimeChat password` | Contains single-use recovery URL `{FRONTEND_BASE_URL}/reset-password?token={raw_token}`, states exact expiration of **30 minutes**, clarifies that requesting a newer link invalidates earlier ones, and advises ignoring if not requested. |
| `password_changed` | `POST /api/v1/auth/password-recovery/confirm` (`200 OK`). | Non-blocking (`INV-8`, `FR-028`, `SC-006`) | `Your RealTimeChat password was changed` | Greets user by `display_name`, confirms password update at UTC timestamp (`YYYY-MM-DD HH:MM UTC`), notes all active sessions across devices were signed out, and advises requesting another password reset immediately via `{FRONTEND_BASE_URL}/forgot-password` if they did not make this change. |

---

## Anti-Leakage & Neutrality Rules

- `welcome`, `sign_in_alert`, and `password_changed` errors MUST NEVER fail, delay, or roll back the primary HTTP request (`SC-006`).
- `password_recovery` is never sent for unregistered emails; the HTTP endpoint response body and timing remain indistinguishable (`INV-5`, `SC-002`).
- Recovery URLs (`{FRONTEND_BASE_URL}/reset-password?token=...`) are constructed strictly from server config `FRONTEND_BASE_URL`, never from client-supplied `Origin` or `Host` headers (prevents Host-header poisoning / phishing link injection).
