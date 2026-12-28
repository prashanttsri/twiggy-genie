# Changelog

All notable changes in this repository are summarized from the actual git history on `main`. No GitHub Release has been published yet; `0.1.0` below is prepared release notes ready to tag after review and green CI.

## [0.1.0] - 2026-12-28 (Prepared — Not Yet Published)

### Added
- **Open-source governance & CI:** Added `CONTRIBUTING.md`, `SECURITY.md`, `ROADMAP.md`, `CHANGELOG.md`, GitHub issue/PR templates (`.github/ISSUE_TEMPLATE/`, `.github/PULL_REQUEST_TEMPLATE.md`), GitHub Actions CI (`.github/workflows/ci.yml`), and dataset licensing notices in `README.md` and `data/README.md`.
- **MIT License** (`f766e18`, `5768183`): Added `LICENSE` (source code only; competition dataset rights noted separately).
- **Time-of-day suggestions bonus** (`f2c9b3a`): Profile-aware morning, afternoon, evening, and late-night quick prompt chips.
- **Conversational intents & safety guards** (`434ad5d`): Profile-aware greetings, unsupported non-food scope refusals, temporary non-veg override refusal for `veg`/`jain` users, `"don't order yet"` guard, dish comparison (`"which one is cheaper?"`), Hinglish allergen Q&A with cross-contact disclaimer, authoritative cart queries, ambiguous-confirmation guard (`maybe`/`looks good`), and boundary tests (`test_conversational_intents_and_safety_guards`, `test_high_value_threshold_boundary`).
- **Anime-style dish illustrations** (`5f4ff40`): Added 8 local hand-painted style category illustrations under `web/images/` wired into dish cards.
- **Persistent conversations** (`97b2e42`): Added SQLite `conversations` and `messages` tables with user-isolated CRUD (`GET/POST /api/conversations`, `GET/PATCH/DELETE /api/conversations/{id}`), persisted Genie turns/traces/cards across refreshes, auto-expanding multiline composer (`Enter`/`Shift+Enter`, Stop button, editable voice transcript, Retry on error), smart auto-scroll, compact expandable `Agent activity`, and `test_conversations_persistence_and_isolation`.
- **3-panel warm-orange UI & rich MCP events** (`10ce7c3`): Modular ES component structure (`web/api.js`, `web/components/*.js`), `DELETE /api/cart`, `POST /api/chat/reset`, rich `trace` events (correlation ID, sanitized args, latency, status, result count), ranked `cards` with grounded reasons, previous-restaurant exclusion, interactive `+`/`-`/`Clear` cart controls, explicit `CONFIRMATION REQUIRED` card, mobile bottom tab bar, concurrency idempotency test, and all-8-injection stripping test.
- **Live Render deployment & health check** (`f2c1475`, `ba9c84d`): Unauthenticated `GET /healthz`, dynamic `${PORT:-8000}` support in `Dockerfile`, `render.yaml` blueprint, and verified live URL (`https://twiggy-genie-stvq.onrender.com`).
- **G2 Order history & reconnect** (`299d105`): Authenticated `GET /api/orders`, `"Your usual: <dish>"` quick chip, and active-order live tracker auto-reconnect on reload.
- **G3 Live order tracking via SSE** (`ef1531d`): Authenticated `GET /api/orders/{orderId}/stream`, 5-step status stepper, cancel button while `PLACED`, and live chat status pushes.
- **Voice ordering & Hinglish** (`2636388`, `96895c9`): Browser Web Speech API mic input and spoken reply toggle; Hinglish number/spice/budget/allergen alias parsing.
- **Core platform & MCP server** (`8551a0f`, `c4aece3`, `4110300`, `64b5eea`, `5a85631`, `8f9df64`): Seeded v1 catalogue (`120` restaurants, `3,000` dishes, `40` intents), SQLite identity/commerce engine (`core.py`), bearer-authenticated Streamable HTTP MCP server (`/mcp`) with 8 typed tools, `POST /api/eval/token`, optional OpenAI-compatible adapter (`language.py`), safe-substitute quote flow, and isolated 40-case evaluation harness (`verify.py`, `evaluate.py`).

### Changed & Fixed
- **Menu card layout** (`3d684c5`): Switched restaurant `View menu` dish results to `.dishes-stack` full-width horizontal rows to eliminate overlapping elements.
- **Genie lookup speedup** (`6d9ed74`): Added cuisine inference for dish searches (Veg Hakka Noodles `17` → `6` steps; overall mean MCP calls `9.5` → `7.05`).
- **Allergen normalization & dynamic PORT** (`7fee81e`): Added `ALLERGEN_NORMALIZE` in `core.py`, fixed dynamic `$PORT` fallback for `TWIGGY_INTERNAL_URL`, split granular violation counters in `evaluate.py`, and added Walkthrough Q&A in `ARCHITECTURE.md`.
- **UI polish** (`5f4ff40`, `97b2e42`): Fixed sidebar rename/delete overflow truncation, empty composer scrollbar, custom dark thin scrollbars, stage-pill sync (`PREVIEW` → `CART`), and `prefers-reduced-motion`.
