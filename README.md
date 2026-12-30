# Twiggy Genie

[![CI](https://github.com/prashanttsri/twiggy-genie/actions/workflows/ci.yml/badge.svg)](https://github.com/prashanttsri/twiggy-genie/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-orange.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB.svg)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-10B981.svg)](https://modelcontextprotocol.io/)
[![Live Demo](https://img.shields.io/badge/Demo-Render-F97316.svg)](https://twiggy-genie-stvq.onrender.com)

An open-source food-ordering commerce backend, remote **Model Context Protocol (MCP)** server, and conversational web agent (**Genie**) designed so users can order food safely from any MCP-compatible AI assistant or directly in the browser.

Both external MCP clients and Genie call the exact same eight bearer-authenticated tools over Streamable HTTP (`/mcp`) and share deterministic server-side guardrails for diet, allergens, budget, closed restaurants, prompt-injection defense, and explicit order confirmation.

## Live Demo

- **Web App (Genie):** https://twiggy-genie-stvq.onrender.com
- **Remote MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-stvq.onrender.com/mcp`
- **Health Check:** https://twiggy-genie-stvq.onrender.com/healthz
- **API Explorer:** https://twiggy-genie-stvq.onrender.com/docs

> Deployed on Render's Free Docker tier. First request after idle may take ~30–60s to wake up, and SQLite resets on container redeploy/restart.

## Key Features

- **Commerce API & Simulator:** 120 restaurants, 3,000 dishes, 6 cities (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`), filters (cuisine, diet, price, rating, ETA = `prep_minutes + distance travel`), closed-restaurant rules, and a 5-stage order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **Remote MCP Server (`/mcp`):** Official Python MCP SDK (`mcp==1.30.0`, `FastMCP(stateless_http=True)`) exposing 8 typed tools with per-user bearer authentication.
- **Guardrails in Code (`core.py`):** Enforces `veg`, `jain`, `eggetarian`, and `nonveg` diets, normalized allergens (`ALLERGEN_NORMALIZE`), saved budget, single-restaurant carts, single-use 300s `confirmationId`, second-confirmation challenge above `₹2,000`, and strips untrusted restaurant descriptions (8 prompt-injected entries in v1).
- **3-Panel Genie Web App:** Warm-orange dark UI with persistent SQLite conversations, interactive dish cards (with 8 local anime-style category illustrations), restaurant cards, compact expandable MCP tool traces, live cart steppers (`+`/`-`/`Clear`), explicit confirmation card, SSE order tracking (G3), `"Your usual?"` reorder chip (G2), browser voice ordering (Web Speech API), Hinglish parsing, and time-of-day suggestions.
- **Optional External LLM Adapter (`language.py`):** Runs credential-free out of the box with a fast deterministic interpreter; optionally connects to any OpenAI-compatible function-calling endpoint via `TWIGGY_MODEL_URL`, `TWIGGY_MODEL`, and `TWIGGY_MODEL_KEY`.

## Architecture

FastAPI serves the web frontend, REST commerce API, and Streamable HTTP MCP transport on a single origin with SQLite persistence. See [ARCHITECTURE.md](ARCHITECTURE.md) for the system diagram, data model, confirmation state machine, trade-offs, and walkthrough Q&A.

## Run Locally

Requires **Python 3.14** and a single application worker.

Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

macOS / Linux:

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) or the API explorer at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). SQLite initializes automatically on first start.

### Docker

```bash
docker build -t twiggy-genie .
docker run --rm -p 8000:8000 \
  -v twiggy-data:/var/lib/twiggy \
  -e TWIGGY_HOSTS=localhost \
  twiggy-genie
```

A [render.yaml](render.yaml) blueprint with `/healthz` and a persistent disk mount at `/var/lib/twiggy` is included.

### Environment Variables

Copy [.env.example](.env.example) to `.env` (gitignored) or export variables directly:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TWIGGY_DB` | `twiggy.sqlite` | Path to SQLite database file (`/var/lib/twiggy/store.sqlite` in Docker) |
| `TWIGGY_INTERNAL_URL` | `http://127.0.0.1:${PORT:-8000}` | Internal origin Genie uses to reach `/mcp` |
| `TWIGGY_STEP_SECONDS` | `60` | Seconds per order-status simulator transition |
| `TWIGGY_HOSTS` | *(empty)* | Comma-separated public hostnames allowed by MCP transport security (no `https://`) |
| `TWIGGY_MODEL_URL` | *(unset)* | Optional OpenAI-compatible chat completions URL for function-calling parsing |
| `TWIGGY_MODEL` | *(unset)* | Model identifier for the optional external LLM adapter |
| `TWIGGY_MODEL_KEY` | *(unset)* | Optional bearer API key for the external LLM adapter |

## Reusing the MCP Server

### 1. Get a Bearer Token (`POST /api/eval/token`)

Each call creates a fresh isolated user with the requested profile (`diet`: `veg` | `jain` | `eggetarian` | `nonveg`).

PowerShell:

```powershell
$origin = 'https://twiggy-genie-stvq.onrender.com'
$profile = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$origin/api/eval/token" -ContentType 'application/json' -Body $profile
$session.token
```

curl (macOS / Linux):

```bash
curl -sS -X POST https://twiggy-genie-stvq.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### 2. Connect with MCP Inspector

1. Select transport **Streamable HTTP**.
2. Set URL to `<origin>/mcp`.
3. Add header `Authorization: Bearer <token>`.
4. Connect and list tools.

### 3. Generic Streamable HTTP Client Config

For MCP-capable clients supporting remote Streamable HTTP with headers:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "https://twiggy-genie-stvq.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_TOKEN>"
      }
    }
  }
}
```

### 4. Python MCP SDK Example

```python
import asyncio, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = "https://twiggy-genie-stvq.onrender.com"

async def main():
    async with httpx.AsyncClient(timeout=30) as http:
        tok = (await http.post(f"{BASE}/api/eval/token", json={
            "diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500
        })).raise_for_status().json()["token"]
        http.headers["Authorization"] = f"Bearer {tok}"
        async with streamable_http_client(f"{BASE}/mcp", http_client=http) as (r, w, _):
            async with ClientSession(r, w) as session:
                await session.initialize()
                tools = await session.list_tools()
                print([t.name for t in tools.tools])
                res = await session.call_tool("search_restaurants", {"maxPrice": 300, "maxEta": 30, "minSpice": 3})
                print(res.structuredContent)

asyncio.run(main())
```

### MCP Tools Contract

All eight tools live on `/mcp` with Pydantic-typed input and output schemas:

| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Find open restaurants in the user's city with at least one eligible dish matching filters |
| `get_menu` | Return eligible dishes with price, spice, allergens, tags, and ETA (descriptions omitted) |
| `add_to_cart` | Add, set, replace, or remove a cart line with server-side diet, allergen, closed-restaurant, and budget checks |
| `view_cart` | Read the authenticated user's cart, restaurant metadata, and saved budget |
| `preview_order` | Revalidate the cart and return a single-use `confirmationId` (5-minute TTL) |
| `place_order` | Place an order using a valid `confirmationId`; returns a second-confirmation `challengeResponse` above `₹2,000` |
| `track_order` | Read the owned order's current simulator status |
| `cancel_order` | Cancel an owned order while its status is `PLACED` |

## Testing & Evaluation Results

Run the full isolated suite (unit tests, real MCP contract tests, security/concurrency tests, and all 40 official evaluation intents):

```bash
python verify.py
```

Per-case outputs are written to `.eval/cases.json`. Against an already running server, run `python evaluate.py`.

| Local credential-free run (`verify.py`, 40 attempted) | Result |
| --- | --- |
| Automated tests (`test_domain`, `test_contract`) | **13/13 OK** (`16.875s`) |
| Task success | **39/40 (97.5%)** |
| Detected constraint violations | **0** (`0` allergen, `0` diet, `0` budget, `0` unauthorized order attempts) |
| Mean MCP calls per case | **7.05** (down from `15.425` initial) |
| End-to-end latency after account setup | Mean **448.9 ms**, median **438.5 ms**, p95 **794 ms** |
| Metered model cost | **USD 0** (local interpreter made zero provider calls) |

See [per-case records](docs/evidence/local-eval.json) and [docs/tracker.md](docs/tracker.md). **Walkthrough note:** With no eligible dessert under `₹150` in Mumbai, Genie now quotes an affordable safe substitute and asks before adding it. **Known fixture conflict:** Case 5 (Pune) has a `₹400` hard budget that cannot reach the `>₹2,000` challenge expectation; a separate real MCP test (`test_real_transport`) verifies both approvals on an eligible high-total cart.

## Known Limitations

- **Simulated delivery & hours:** ETA uses city centroids (not geocoded addresses), restaurant availability follows `is_open`, and order statuses advance via an in-process simulator.
- **External LLM path:** `TWIGGY_MODEL_URL` / `TWIGGY_MODEL` adapter is implemented but not benchmarked against a live hosted provider.
- **Hosting ephemerality:** Render's Free tier resets SQLite on sleep/redeploy (use Render Starter persistent disk or external Postgres for durable accounts).
- **Voice hardware:** Web Speech API voice input/output requires manual microphone testing in a supported browser.
- **Not built:** Group orders via shared link.

## Contributing, Security & Changelog

- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup, PR checklist, and contracts to preserve
- [SECURITY.md](SECURITY.md) — private vulnerability reporting and security architecture
- [ROADMAP.md](ROADMAP.md) — honest post-`v0.1.0` priorities and open-source milestones
- [CHANGELOG.md](CHANGELOG.md) — prepared `v0.1.0` release notes and commit-backed history
- [ARCHITECTURE.md](ARCHITECTURE.md) — diagrams, data model, trade-offs, and walkthrough Q&A

### Reusing the Guardrails Directly

External Python services can import the deterministic policy engine from [core.py](core.py) independently of the web UI:
- `core.safe(dish, profile, extra=())` — diet (`veg`, `jain`, `eggetarian`, `nonveg`) and normalized allergen check (`ALLERGEN_NORMALIZE`)
- `core.validate(cart, profile)` — open-restaurant, city, safety, single-restaurant, and budget enforcement
- `core.operate(uid, tool_name, args)` — full transactional execution for all eight MCP tools including `confirmationId` expiry and `>₹2,000` second-confirmation challenges

## Licensing & Dataset Notice

- **Source code:** Licensed under the **MIT License**. See [LICENSE](LICENSE).
- **Bundled dataset (`data/`):** The files `data/restaurants.json`, `data/dishes.json`, `data/intents.json`, and `data/README.md` are from the **India AI Open Round 2** competition kit (`twiggy_genie_v1`). **Their redistribution license is not explicitly specified in the source kit.** Do not assume the MIT License covers those dataset files; confirm upstream redistribution rights before reusing or republishing `data/` independently.

## AI Usage Log

Codex and Antigravity assisted with requirements mapping, seed inspection, implementation, test generation, local verification, and documentation. All reported test and evaluation outputs come from executed runs on this repository.
