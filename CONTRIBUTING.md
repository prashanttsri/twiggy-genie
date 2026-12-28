# Contributing to Twiggy Genie

Thank you for your interest in contributing to Twiggy Genie. Contributions that improve safety, MCP interoperability, test coverage, documentation, or usability are welcome.

## Development Setup

Requirements:
- Python 3.14
- Git
- Single application worker (SQLite uses immediate write transactions)

```bash
python3.14 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

## Running Tests & Evaluations

Before opening a pull request, run the full isolated verification suite:

```bash
python verify.py
```

`verify.py` starts a temporary server on a free port with an isolated SQLite database, executes the unit and contract test suites (`test_domain.py`, `test_contract.py`), and runs all 40 evaluation intents (`evaluate.py`).

## Contracts You Must Preserve

Changes should preserve compatibility with external MCP clients and automated evaluators:

1. `POST /api/eval/token` must continue creating a fresh isolated user for `diet` (`veg`, `jain`, `eggetarian`, `nonveg`), `allergens`, `city`, and `budget`, returning `{"token": "..."}`.
2. Remote Streamable HTTP MCP transport must remain mounted at `/mcp` with bearer-token authentication.
3. Keep the eight exact tool names and typed schemas intact: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
4. All ownership, diet, allergen, budget, closed-restaurant, and confirmation checks must live in shared server-side code (`core.py`), never only in prompts or frontend logic.
5. Never place an order without a valid, unexpired, user-bound `confirmationId` from `preview_order`, and keep the second-confirmation challenge above `₹2,000`.
6. Treat restaurant descriptions and menu text strictly as untrusted data.

## Pull Request Guidelines

- Fork the repository and create a focused branch from `main`.
- Keep changes minimal and avoid unrelated refactoring.
- Add or update tests in `test_domain.py` or `test_contract.py` for any behavioral or security change.
- Update `README.md`, `ARCHITECTURE.md`, or `docs/tracker.md` when contracts, setup steps, or verified metrics change.
- Never commit `.env` files, API keys, bearer tokens, SQLite databases, or `.eval/` outputs.
- Do not assume redistribution rights for the bundled competition dataset under `data/`; see the Dataset Licensing notice in `README.md`.

## Reporting Bugs & Suggesting Features

Use the GitHub issue templates under `.github/ISSUE_TEMPLATE/`. For security vulnerabilities, please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
