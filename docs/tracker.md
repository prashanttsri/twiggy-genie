# Implementation tracker

Start here for the current build. The SRS plan in agent-plan.md describes scope and proposals. This file records implementation and checks.

| Phase | Commit | Status and handoff |
| --- | --- | --- |
| Foundation | 8551a0f | v1 JSON files, runtime dependencies, SQLite identity and transaction logic in core.py. |
| Commerce and MCP | c4aece3 | Eight typed tools and FastAPI authentication in api.py. The web phase supplies the imported Genie router and static assets. |
| Genie and UI | 4110300 | Browser calls /api/chat. Genie uses an authenticated MCP SDK client. Signup, clarification, preview, yes, track and cancel were exercised in Chrome. |
| Verification | 64b5eea | Initial real-client and domain tests, disposable-server harness, evaluator and Dockerfile. First evaluation scored 33/40. Fixed dessert matching. |
| Release handoff | See branch HEAD | Local profile editor, optional tool-calling language adapter, setup guide, architecture, browser smoke and measured evidence. Remote branch is `origin/codex/twiggy-build`. |

## Evidence for the next contributor

- Run `python verify.py` in the project environment. It creates a temporary database and server, verifies identity, tool discovery, schemas, isolation, consent and simulator behavior, then runs all 40 cases through chat and authenticated MCP.
- Local evaluation passed 35/40 with zero detected constraint violations. See [the per-case tool counts, failures and timings](evidence/local-eval.json) and [metric definitions and setup](../README.md).
- A Chromium smoke exercised signup, one clarification, the live cart, visible preview, approval, tracking, cancellation and a profile budget change. The optional external model requires provider-specific testing. Published evaluation numbers use the local interpreter.
- The configured GitHub repository was observable as public. Code and dataset live on the feature branch. The local app address is `http://127.0.0.1:8000`.

## Remaining work in priority order

1. **Commerce and Genie:** cases 5, 15, 20, 29 and 34 remain red. Compare requested dishes with the actual city catalogue and budgets. Offer a specific safe alternative and wait for selection before changing the order. Keep the supplied expectations and report infeasible requests explicitly.
2. **Verification:** broaden ambiguity, location, synonyms and request-only exclusion coverage. Case 6 names an absent restaurant. A separate direct MCP regression exercises R007, checks other restaurants remain visible, and checks that its injected claim is excluded from results.
3. **Release:** provision an HTTPS application host and persistent disk. Set the allowed hostname, test from a separate machine using MCP Inspector and a clean browser, and record the live URL. Public hosting, hosted model quality/cost and competition submission are outstanding.

## Decisions already in code

One Python worker with SQLite and an in-process simulator replaces the proposed multi-host TypeScript stack. The server uses the city's centroid for ETA, the seed's open flag for availability and a hard saved budget. Editing the profile resets the cart. High-total challenges require an eligible cart and a second approval. The service supports one restaurant per cart, five-minute previews and cancellation while PLACED.
