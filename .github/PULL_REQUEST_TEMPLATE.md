## Summary

<!-- Briefly describe what this PR changes and why. -->

## Related Issue

<!-- e.g. Fixes #12 -->

## Checklist

- [ ] Preserves `POST /api/eval/token` and bearer-authenticated `/mcp` contract
- [ ] Preserves the 8 exact MCP tool names and typed schemas
- [ ] Guardrails (diet, allergen, budget, closed restaurant, confirmation ID) remain enforced in `core.py`
- [ ] No secrets, `.env` files, bearer tokens, or SQLite databases committed
- [ ] Tests added/updated for behavioral or security changes
- [ ] `python verify.py` passes locally (paste actual summary output below)

## Verification Output

```text
<!-- Paste actual verify.py output here -->
```
