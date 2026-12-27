# Twiggy architecture

```mermaid
flowchart LR
  Browser -->|signup, login and streamed turns| API[FastAPI]
  API --> Genie
  Genie -->|optional meal parsing| Model[Tool-calling model]
  Genie -->|authenticated SDK client| MCP
  External[External MCP client] -->|Streamable HTTP and bearer| MCP
  MCP --> Core[Commerce and policy]
  API -->|REST resources| Core
  Core --> Catalog[v1 JSON catalogue]
  Core --> DB[(SQLite)]
  Simulator --> DB
```

## Runtime
The ASGI process serves the browser, HTTP API and MCP transport. The request middleware resolves the bearer credential to an internal owner. MCP tools and REST adapters call the same commerce functions. Each write opens an immediate SQLite transaction, so placement consumes a preview and creates an order atomically. Tool schemas are generated from Python signatures and Pydantic result models.

## Data model
- **Users** store a profile, password salt and scrypt digest for regular accounts, cart, pending preview and conversation state. Evaluator users have independent rows.
- **Tokens** store credential digests, owners and expiry. Tokens last 24 hours.
- **Orders** store the owner, line and price snapshot, creation time and current state. The simulator computes progress from elapsed time every two seconds and catches up after restarts. Cancellation stops progress.
- **Catalogue** rows preserve the v1 IDs. Server-side menu and search responses omit descriptions. Allergen and diet checks run in the same transaction as cart edits.

## Consent
A cart or profile edit invalidates the preview. The per-user preview contains a random ID and expiry. At placement the service rechecks eligibility, budget and expiry. Above ₹2,000 it returns a challenge. A second approved request with its response can consume the preview once. Genie accepts a standalone yes only after displaying a preview or challenge. External clients must prompt their own users.

## Trade-offs
Use one application worker and persistent local disk. SQLite serializes writes and the per-user dialogue lock lives in this process. A multi-instance service needs shared storage, distributed coordination and a migration plan. Delivery uses the city centroid, great-circle distance at 20 km/h and the longest prep time. Restaurant availability follows the supplied is_open flag. Address geocoding and time-of-day hours are future work.

Genie has a credential-free local interpreter and an optional OpenAI-compatible tool-calling interpreter. The optional provider receives the user's meal request and returns search preferences. The service retains authority over mutations and consent. The measured evaluation uses the local interpreter. The external provider path requires a configured endpoint, model ID and credentials.

## Walkthrough Q&A

1. **Why confirmation IDs are enforced in code:** Prompt instructions can be bypassed or misunderstood, and direct MCP or REST callers never see Genie's prompt. `preview_order` stores a random, user-bound, 300-second `confirmationId` in SQLite; any cart or profile edit clears it, and `place_order` consumes it atomically inside the transaction. Totals above `₹2,000` require a second `challengeResponse` from the server.
2. **How the agent decides to ask vs act:** When a request has no dish, cuisine, diet, spice, exclusion, price, or ETA signal (or is vague like `"Order dinner for me"`), Genie asks one clarifying question and leaves the cart untouched. When constraints are clear and an eligible match exists, it adds the item and immediately calls `preview_order` to ask for `"yes"` before placing. When nothing matches, it quotes one eligible substitute and waits for acceptance first.
3. **How prompt injection is prevented:** Restaurant `description` fields (8 injected records in v1: `R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) are stripped from all `search_restaurants` and `get_menu` responses so untrusted text never reaches the LLM or MCP caller. Even if an attacker sends arbitrary tool arguments, diet, allergen (`ALLERGEN_NORMALIZE`), budget, closed-restaurant, and confirmation checks run deterministically in `core.py`.
4. **One evaluation failure and what changed:** With no eligible dessert under `₹150` in Mumbai, Genie previously returned an empty cart (early eval scored `33/40`). Updating dessert matching and adding an explicit safe-substitute quote flow (requiring separate consent before preview and order placement) raised local evaluation to `39/40` with `0` violations. Only Case 5 (Pune) fails due to a fixture conflict (`₹400` hard budget cannot hit the `>₹2,000` challenge).
5. **How user data is isolated:** Regular accounts use salted `scrypt` password hashes; `POST /api/eval/token` creates a fresh independent user row per call. Tokens are stored as SHA-256 digests with 24-hour expiry and resolved to an internal `owner` ContextVar in middleware. Every cart, preview, order, and SSE stream query filters strictly by `owner`.
6. **Why Genie and external assistants share MCP tools:** Genie calls `/mcp` over Streamable HTTP using the official Python MCP SDK (`ClientSession` + `streamable_http_client`) with the user's bearer token—the exact same path Claude Desktop, Cursor, or MCP Inspector use. That guarantees identical schemas, auth, guardrails, and confirmation rules everywhere.
