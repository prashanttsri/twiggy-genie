# Security Policy

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through GitHub:
1. Open the repository's **Security** tab on GitHub: https://github.com/prashanttsri/twiggy-genie/security
2. Click **Report a vulnerability** (GitHub Private Vulnerability Reporting).
3. Include a clear description, affected file(s) or endpoint(s), steps to reproduce, and expected vs. actual impact.

If Private Vulnerability Reporting is not yet enabled on the repository, please contact the repository maintainer via GitHub (`@prashanttsri`) before disclosing exploit details publicly.

As this is a solo open-source project, response times are best-effort. Please allow reasonable time for triage and remediation before public disclosure.

## Supported Versions

Only the latest commit on the `main` branch receives security fixes.

## Security Architecture & Known Boundaries

Twiggy Genie enforces critical invariants in deterministic server-side code (`core.py`):
- **Authentication & Storage:** Passwords use salted `scrypt` (`n=16384, r=8, p=1`). Bearer tokens are random URL-safe strings stored as SHA-256 digests with 24-hour expiry.
- **Per-User Isolation:** Every cart, preview, order, conversation, message, and SSE order stream query is scoped to the authenticated `owner`.
- **Guardrails in Code:** Diet (`veg`, `jain`, `eggetarian`, `nonveg`), normalized allergens (`ALLERGEN_NORMALIZE`), saved budget, closed-restaurant blocking, and single-restaurant cart checks run atomically inside SQLite transactions.
- **Confirmation State Machine:** `place_order` requires a valid, unexpired (300s), single-use `confirmationId` bound to the user and invalidated on any cart or profile edit. Totals above `₹2,000` require an additional server-issued `challengeResponse`.
- **Prompt-Injection Defense:** Restaurant `description` fields (including 8 prompt-injected entries in the v1 dataset) are stripped from all `search_restaurants` and `get_menu` responses so untrusted catalogue text never enters LLM context.

### Known Limitations & Out-of-Scope Risks
- **Render Free Tier Ephemerality:** The public demo deployment uses ephemeral SQLite storage that resets on redeploy or idle sleep.
- **Allergen Data Accuracy:** Safety checks enforce the structured allergen labels provided in the dataset and do not guarantee protection against real-world kitchen cross-contact.
- **No Built-In Rate Limiting:** Rate limiting and WAF controls should be applied at your reverse proxy or hosting provider when exposing a self-hosted instance publicly.
- **Single-Worker Process:** SQLite write serialization and per-user dialogue locks assume a single ASGI worker process.
