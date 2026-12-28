# Roadmap

This roadmap reflects actual remaining gaps and planned open-source milestones for Twiggy Genie. Items are listed by priority without fabricated dates or commitments.

## v0.1.0 — Current Release Preparation
- Core FastAPI + SQLite commerce engine (`120` restaurants, `3,000` dishes, `6` cities, ETA calculation, 5-stage order simulator)
- Remote Streamable HTTP MCP server (`/mcp`) with 8 typed tools and `POST /api/eval/token`
- Deterministic server-side guardrails (diet, normalized allergens, budget, closed restaurants, prompt-injection stripping, single-use 300s `confirmationId`, `>₹2,000` second confirmation)
- 3-panel Genie web UI (persistent SQLite conversations, anime-style dish category illustrations, live cart steppers, compact MCP tool traces, SSE order tracking, voice ordering, Hinglish, time-of-day suggestions)
- Community health files (`CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md`, issue/PR templates, GitHub Actions CI)

## Near-Term (Open-Source Readiness)
- **Dataset licensing resolution:** Confirm upstream redistribution rights for `data/*.json` or provide a deterministic synthetic dataset generator (`scripts/generate_seed.py`) with zero third-party licensing ambiguity.
- **Dependency & CI automation:** Verify GitHub Actions CI passes on `main`, enable Dependabot alerts/updates, and run `pip-audit` in CI.
- **Durable persistence option:** Add an optional PostgreSQL backend (via `DATABASE_URL`) alongside SQLite so deployments on ephemeral free tiers preserve accounts, conversations, and orders across restarts.

## Medium-Term (Agent & Commerce Depth)
- **Live LLM evaluation benchmark:** Benchmark the optional OpenAI-compatible adapter (`language.py`) against a hosted provider and publish honest latency, token cost, and accuracy comparisons alongside the local interpreter.
- **Real geocoding & opening hours:** Optional address geocoding for ETA (replacing city centroids) and parsing restaurant `open_hours` alongside `is_open`.
- **Rate limiting & observability:** Add configurable request rate limiting and structured JSON logging for self-hosted deployments.

## Exploratory / Optional
- **Group ordering:** Shared-link collaborative carts with explicit per-participant and host confirmation rules.
- **Evaluation fixture cleanup:** Track Case 5 (Pune) separately until upstream fixture expectations align with the saved hard-budget policy.
