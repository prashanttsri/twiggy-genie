# Build phases
1. Foundation — Python 3.14, FastAPI, SQLite on a persistent disk, v1 JSON catalogue, signup and evaluator profiles.
2. Commerce — shared policy, versioned previews, transactional orders, simulator and official Python MCP SDK over Streamable HTTP.
3. Web — responsive browser client, server-side dialogue, visible activity, cart and consent through authenticated MCP.
4. Verification — run the supplied intents over HTTP, inspect discovery with the SDK client, publish measured results and deployment steps.

These implementation choices use the brief's stack flexibility. One process and a local database make the full ordering path reproducible without cloud credentials. Horizontal deployment would require shared storage and coordinated scheduling.
