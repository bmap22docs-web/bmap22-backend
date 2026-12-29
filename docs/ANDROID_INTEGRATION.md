# Android integration plan

The current BMAP22 Android app uses Kotlin, XML, ViewBinding, Fragments and a SharedPreferences-backed local Store. The backend must be introduced incrementally. It must not delete or upload local accounts, passwords, conversations, posts, applications or media automatically.

## Base URL and authentication

Use a build-time or environment-provided API base URL ending at the deployed service root. All application routes use `/api/v1/`. Register with `POST /api/v1/auth/register`, log in with `POST /api/v1/auth/login`, refresh with `POST /api/v1/auth/refresh`, and load the signed-in account with `GET /api/v1/auth/me`.

Access tokens are short-lived bearer tokens. Refresh tokens are rotated and stored as securely as the Android app permits. The current local password and SharedPreferences records must not be sent to the backend without a separately approved migration flow.

## Screen mapping

| Android area | Backend routes | Transition note |
|---|---|---|
| Accounts / onboarding | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/me` | Keep local mode selection; server account creation is explicit and error-aware. |
| Profile | `/profiles/me`, `/auth/me` | Map saved profile fields after authenticated sync; preserve offline editing. |
| Jobs | `GET /jobs`, `POST /jobs`, `GET /jobs/{id}`, `PATCH`, `DELETE` | Server results must be distinguished from local posts and show loading/error/offline states. |
| Applications | `POST /applications/jobs/{id}`, `GET /applications/me`, `GET /applications/jobs/{id}` | Only server-confirmed application states become accepted; local drafts remain local. |
| Messages | Future `/conversations` and authenticated WebSocket | Do not connect the current voice-note UI until attachment storage and message persistence are implemented. |
| Community | Future `/community/feed` and post routes | Keep current local posts until pagination, ownership and moderation routes exist. |
| Notifications | Future `/notifications` | In-app local notifications remain valid when push is unconfigured. |
| Profile safety | `POST /reports` | Reports become server-submitted only after network confirmation; local report records should remain available offline. |

## Required future client work

Use a repository boundary between local Store and remote API. Add explicit sync status rather than replacing local data. Handle 401 refresh once, then require sign-in. Use idempotency keys for create/apply operations when their backend contracts are finalized. Add certificate and network policy decisions before production.
