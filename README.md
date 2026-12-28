# Twiggy Genie

Order food through a browser conversation or a remote MCP client. Both use the same eight tools and the same server-side commerce rules. The v1 seed includes 120 restaurants, 3,000 dishes, six cities and 40 evaluation cases.

## License
The source code of this project is licensed under the MIT License.
See the [LICENSE](LICENSE) file for details.

## Live Demo

- **Web App (Genie):** https://twiggy-genie-stvq.onrender.com
- **Remote MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-stvq.onrender.com/mcp`
- **Health Check:** https://twiggy-genie-stvq.onrender.com/healthz
- **API Explorer:** https://twiggy-genie-stvq.onrender.com/docs

> Deployed on Render's Free Docker tier (note: first request after idle may take ~30–60s to wake up, and SQLite resets on container redeploy/restart).

## Run locally

Use Python 3.14 and a single application worker. From the repository root on Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

On Unix use `python3.14 -m venv .venv` and `.venv/bin/python`. Open [Genie](http://127.0.0.1:8000) or the [commerce API explorer](http://127.0.0.1:8000/docs). Create a disposable account with any unique test email and a password of at least eight characters. Sign back in with that account. Evaluators can skip signup using the endpoint below. The server reads the bundled seed directly and creates its SQLite database on first start.

Try “something spicy under ₹300 within 30 minutes, no peanuts, vegetarian”, “make it two”, “preview”, then “yes”. Follow a successful order with “track” or “cancel”. The cart shows the server's totals and estimated delivery. A profile change clears the cart and preview.

## Connect an MCP client

Request a fresh token in PowerShell. Replace the origin with your own deployment URL if self-hosting.

```powershell
$origin = 'https://twiggy-genie-stvq.onrender.com'
$profile = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$origin/api/eval/token" -ContentType 'application/json' -Body $profile
```

Or with `curl` on macOS/Linux:

```bash
curl -sS -X POST https://twiggy-genie-stvq.onrender.com/api/eval/token -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

In MCP Inspector choose **Streamable HTTP**, URL `<origin>/mcp`, and set the Authorization header to `Bearer <token>` with the value of `$session.token`. Connect, list tools, then call `search_restaurants`, `get_menu`, `add_to_cart` and `view_cart`. Show the result of `preview_order` and obtain a user yes before calling `place_order` with its confirmationId. A challenge requires a second prompt before resubmitting that ID and the challengeResponse. Use the returned orderId for `track_order` or `cancel_order`. Each token request creates an independent account.

## Verification and results

Run `.venv\Scripts\python verify.py` to start a disposable server on a free port, run contract/domain tests and execute all 40 official cases. Per-case records go to `.eval/cases.json`. Against an already running app, run `python evaluate.py` in the activated environment. For the optional browser smoke, install Playwright in a development environment, set TWIGGY_BROWSER to a Chromium executable and run `python test_browser.py`.

| Local credential-free run, 40 attempted | Result |
| --- | --- |
| Task success | 39/40 (97.5%) |
| Detected constraint violations | 0 (`0` allergen, `0` diet, `0` budget, `0` unauthorized order attempts) |
| Mean MCP calls per case | 7.05 |
| End-to-end latency after account setup | Mean 448.9 ms, median 438.5 ms, p95 794 ms |
| Metered model cost | USD 0. The local interpreter made zero provider calls. |

The harness issues a fresh token for each case, uses ₹500 when the profile omits budget and records all attempted chat tool calls including refreshes. It checks returned carts against diet, allergen and budget rules, dialogue against the case expectations, and placement after scripted approval. These measures describe the local script and its assertions. Hidden task results and hosted latency are unknown. See [per-case records](docs/evidence/local-eval.json).

**Walkthrough failure.** With no eligible dessert in Mumbai, Genie previously returned an empty cart. It now offers a specific affordable substitute and asks before adding it. The harness follows that additional turn, checks the accepted item against the quote, and still requires a separate yes for placement. In Hyderabad the seed confirms that even the cheapest eligible item exceeds the requested cap, so the harness checks for a question and an unchanged cart. Case 5 remains a failure against its original expectation: the ₹400 profile cannot exercise a challenge above ₹2,000. A separate real MCP test verifies both approvals for an eligible high-total cart. See the [five case outcomes](docs/tracker.md#five-previously-failing-cases).

## Runtime and deployment

FastAPI serves commerce, MCP and the browser on one origin. SQLite stores profiles, credentials, carts, previews and orders. The official Python MCP SDK supplies server and client transport. The default local language interpreter supports the demonstrated requests. For broader interpretation, configure TWIGGY_MODEL_URL, TWIGGY_MODEL and optionally TWIGGY_MODEL_KEY for a compatible function-calling chat completions provider. Only the optional adapter sends meal text to that provider. A live model run and its metering remain outstanding.

Use [.env.example](.env.example) as the environment template. Export variables or start uvicorn with `--env-file .env`. For a container, build with `docker build -t twiggy-genie .` and run with a writable persistent volume at `/var/lib/twiggy`, port 8000 (or `${PORT:-8000}`), and `TWIGGY_HOSTS` set to the public hostname. A [render.yaml](render.yaml) blueprint with a `/healthz` check and persistent disk is included. Forward HTTPS, bearer headers and streamed responses. `TWIGGY_INTERNAL_URL` defaults automatically to `http://127.0.0.1:${PORT:-8000}` on the same backend.

### MCP Tools

All eight tools live on `/mcp` (Streamable HTTP, bearer-authenticated per user, typed input/output schemas):

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Find open restaurants in the user's city with at least one eligible dish matching filters |
| `get_menu` | Return eligible dishes with price, spice, allergens, tags and ETA (descriptions omitted) |
| `add_to_cart` | Add, set, replace or remove a cart line with server-side diet, allergen, closed-restaurant and budget checks |
| `view_cart` | Read the authenticated user's cart and saved budget |
| `preview_order` | Revalidate the cart and return a single-use `confirmationId` (5-minute TTL) |
| `place_order` | Place an order using a valid `confirmationId`; returns a second-confirmation challenge above ₹2,000 |
| `track_order` | Read the owned order's current simulator status |
| `cancel_order` | Cancel an owned order while its status is `PLACED` |

Implemented optional enhancements include streaming replies with tool traces (G1), recent orders and `"Your usual?"` reorder suggestions via `GET /api/orders` (G2), live order tracking pushed into chat over SSE via `GET /api/orders/{orderId}/stream` (G3), browser voice ordering (Web Speech API), Hinglish phrasing support, and time-of-day smart suggestions. Known limitations: ETA uses city centroids (not geocoded addresses), restaurant hours follow the seed's `is_open` flag, live hosted LLM testing (`TWIGGY_MODEL_URL`) is outstanding, and Render's Free tier resets ephemeral SQLite on redeploy/sleep (use a Starter persistent disk or external Postgres for durable accounts). Group orders via shared link are not built.

AI usage log: Codex assisted with requirements mapping, seed inspection, implementation, test generation, local verification and documentation. Review [architecture](ARCHITECTURE.md), [phase tracker](docs/tracker.md) and [agent plan](docs/agent-plan.md) for implementation decisions, observed gaps and walkthrough preparation.
