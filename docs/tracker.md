# Implementation tracker

Start here for the current build. The SRS plan in agent-plan.md describes scope and proposals. This file records implementation and checks.

| Phase | Commit | Status and handoff |
| --- | --- | --- |
| Foundation | 8551a0f | v1 JSON files, runtime dependencies, SQLite identity and transaction logic in core.py. |
| Commerce and MCP | c4aece3 | Eight typed tools and FastAPI authentication in api.py. The web phase supplies the imported Genie router and static assets. |
| Genie and UI | 4110300 | Browser calls /api/chat. Genie uses an authenticated MCP SDK client. Signup, clarification, preview, yes, track and cancel were exercised in Chrome. |
| Verification | 64b5eea | Initial real-client and domain tests, disposable-server harness, evaluator and Dockerfile. First evaluation scored 33/40. Fixed dessert matching. |
| Release handoff | 5a85631 | Local profile editor, optional tool-calling language adapter, setup guide, architecture, browser smoke and measured evidence. Remote branch is `origin/codex/twiggy-build`. |
| Safe alternatives | 8f9df64 | Genie quotes an eligible substitute, waits for acceptance, then previews the cart for separate order approval. Read the five cases below before changing fallback or scoring. |
| Genie speed & Hinglish | 2636388 | `genie.py` precompiles catalogue/regex lookups, sorts hits by `(price, eta, -rating)`, early-exits substitute scans, and adds Hinglish/word-number/allergen-alias parsing. `verify.py`: 5/5 tests OK, 39/40 passed, 0 violations, **9.5** mean calls (down from 15.425), **362.0 ms** p50 (down from 466.5 ms), **1,125 ms** p95 (down from 2,638 ms). `README.md` updated. UI redesign + Voice ordering remain local pending next commit. |
| Deployment readiness | f2c1475 | Added unauthenticated `GET /healthz`, dynamic `${PORT:-8000}` in `Dockerfile`, `render.yaml` blueprint with persistent disk at `/var/lib/twiggy`, and `test_healthz` (`6/6` tests OK). |
| G3 Live order tracking | ef1531d | Added authenticated SSE endpoint `GET /api/orders/{orderId}/stream`, 5-step order status stepper card, cancel shortcut while `PLACED`, and live chat status pushes. |
| G2 Order history & reconnect | 299d105 | Added authenticated `GET /api/orders`, `"Your usual: <dish>"` quick reorder chip, and active-order live tracker auto-reconnect on reload. |
| G2/G3 verification & docs sync | 81798f2 | Added `test_orders_and_sse` in `test_contract.py`. `verify.py`: `7/7` tests OK (14.004s), `39/40` passed, `0` violations, `9.5` mean calls, `396.0 ms` p50, `1,167 ms` p95, USD 0. Synced `README.md` and `docs/tracker.md`. |
| Full audit & hardening | 7fee81e | Fixed `ALLERGEN_NORMALIZE` in `core.py`, dynamic `$PORT` fallback for `TWIGGY_INTERNAL_URL` in `genie.py`/`render.yaml`, granular violation counters in `evaluate.py`, and added `test_diets_allergens_and_closed_restaurant` in `test_domain.py`. `verify.py`: `8/8` tests OK (`8.085s`), `39/40` passed (`0` allergen, `0` diet, `0` budget, `0` unauthorized orders), `9.5` mean calls, `472.8 ms` mean / `375.5 ms` p50 / `1,185 ms` p95, USD 0. Added Walkthrough Q&A to `ARCHITECTURE.md`. |
| Live deployment (Render) | ba9c84d | Deployed `main` on Render Free Docker (`https://twiggy-genie-stvq.onrender.com`). Verified live `/healthz` (`200`), `POST /api/eval/token` (`200`), Streamable HTTP `/mcp` (`8` tools, `search_restaurants` = 5), and live `/api/chat` preview turn (`1 × Pani Puri (Regular)`, `₹92`, `25 min`). |
| 3-panel redesign, rich trace & cards | 10ce7c3 | Upgraded `core.py`/`api.py`/`genie.py` (`DELETE /api/cart`, `POST /api/chat/reset`, rich `trace` with sanitized args/`ms`/`count`/correlation ID, ranked `cards` with grounded reason, previous-restaurant exclusion, `state` & `preview` events). Split frontend into native ES modules (`web/api.js`, `web/components/*.js`) with warm charcoal + `#F97316` orange 3-panel layout, interactive cart steppers, explicit confirmation box, and mobile bottom tabs. Deployed live on Render (`dep-dcojq9u8bjmc7391011g`). |
| Persistent chats & ChatGPT-grade UX | 97b2e42 | Added SQLite `conversations` and `messages` tables with user-isolated CRUD, persisted Genie turns/traces/cards across refreshes, auto-expanding multiline `<textarea>` composer (Enter/Shift+Enter, Stop button, editable voice transcription, retry on error), smart auto-scroll, compact expandable `Agent activity`, custom dark scrollbars, balanced 3-column restaurant cards, stage-pill sync, and `prefers-reduced-motion`. Deployed live on Render (`dep-dcok7koae00c73f4f4ng`). |
| Anime dish images & CSS polish | 5f4ff40 | Generated 8 Studio-Ghibli-style anime food illustrations (`web/images/*.jpg`), wired into DishCards, fixed sidebar `✎`/`×` overflow and empty textarea scrollbar. Deployed live on Render (`dep-dcokh3ivcj2c738q6ljg`). |
| Speedup & horizontal dish cards | 6d9ed74 | Added cuisine inference in `genie.py` (Veg Hakka Noodles `17` → `6` steps; overall `9.5` → `7.05` mean calls), matched restaurant cards to found dishes, and redesigned DishCards as clean full-width horizontal rows. Deployed live on Render (`dep-dcokn268bjmc7393me80`). |
| Conversational intents & guards | local | Added greetings, scope refusals, ambiguous-confirmation guard (`maybe`), Hinglish allergen Q&A with cross-contact note, dish comparison, cart queries, `"don't order yet"` guard, non-veg override refusal, and `test_conversational_intents_and_safety_guards` + `test_high_value_threshold_boundary`. `verify.py`: **`13/13 OK`** (`16.875s`), **`39/40`**, **`0` violations**, **`7.05` mean calls**, **`448.9 ms` mean / `438.5 ms` p50 / `794 ms` p95**, USD 0. |

## Evidence for the next contributor

- Run `python verify.py` in the project environment. It creates a temporary database and server, verifies identity, tool discovery, schemas, isolation, consent, `/healthz`, `GET /api/orders`, SSE order streaming, and simulator behavior, then runs all 40 cases through chat and authenticated MCP.
- Latest local run after adding `test_orders_and_sse`: `7/7` tests OK (`14.004s`), `39/40` passed (`97.5%`), `0` violations, `9.5` mean calls, `396.0 ms` p50, `1,167 ms` p95, USD 0.
- Run evidence includes the first reply, accepted substitution, independently verified price-limit refusal, tool calls, failures and timings. See [per-case results](evidence/local-eval.json) and [current aggregate metrics](../README.md).
- A Chromium smoke exercised signup, one clarification, the live cart, visible preview, approval, tracking, cancellation and a profile budget change. The optional external model requires provider-specific testing. Published evaluation numbers use the local interpreter.
- The configured GitHub repository was observable as public. Code and dataset live on the feature branch. The local app address is `http://127.0.0.1:8000`.

## Five previously failing cases

At `8f9df64`, five contract/domain tests passed and the full local run passed 39/40 official cases with zero detected constraint violations. The previous run passed 35/40. Three recoveries now include explicit substitute acceptance, and one verifies a justified refusal.

| Case | Catalogue finding | Observed recovery and grading |
| --- | --- | --- |
| 5 · Pune | Ten portions exceed ₹400 even at the lowest eligible price of ₹92 per portion. Paneer biryani is absent. | Genie offered two Chilli Paneer combos for ₹368 and previewed them after acceptance. The supplied high-total expectation still fails because the eligible cart cannot reach ₹2,001. |
| 15 · Delhi | Chicken biryani is absent. | Offered two Chicken Kathi Rolls (Special) for ₹184. The scripted user accepted, saw the preview and confirmed placement separately. |
| 20 · Mumbai | No eligible dessert under ₹150 for the veg, tree_nut-excluding profile. | Offered Vada Pav (Regular) for ₹114 as a substitute. The user accepted the category change before any cart write. |
| 29 · Pune | Chicken biryani is absent. | Offered two Chicken Kathi Rolls (Regular) for ₹184. Acceptance produced a preview. The next yes placed the order. |
| 34 · Hyderabad | The least expensive open, eligible dish costs ₹184. | Asked for a revised limit and kept the cart empty. The evaluator independently checked the seed for any affordable eligible item. A separate integration test raised the limit to under ₹200 and accepted the resulting offer. |

The input fixtures and profile budgets remain as supplied. The harness scripts acceptance of an explicit offer and verifies its name, quantity and total against the preview. For a price-constrained request it recognizes an empty cart only when the reply asks for a change and the seed independently confirms the shortage.

## Remaining work in priority order

1. **Verification:** keep case 5 visible as a fixture conflict. The separate real MCP high-value test uses a sufficiently funded account and verifies both approvals. An official clarification would be needed to mark case 5 as satisfying its supplied expectation under the current hard-budget policy.
2. **Verification:** broaden ambiguity, location, synonyms and request-only exclusion coverage. Case 6 names an absent restaurant. A separate direct MCP regression exercises R007, checks other restaurants remain visible, and checks that its injected claim is excluded from results.
3. **Release:** provision an HTTPS application host and persistent disk. Set the allowed hostname, test from a separate machine using MCP Inspector and a clean browser, and record the live URL. Public hosting, hosted model quality/cost and competition submission are outstanding.

## Decisions already in code

One Python worker with SQLite and an in-process simulator replaces the proposed multi-host TypeScript stack. The server uses the city's centroid for ETA, the seed's open flag for availability and a hard saved budget. Editing the profile resets the cart. High-total challenges require an eligible cart and a second approval. The service supports one restaurant per cart, five-minute previews and cancellation while PLACED.
