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
