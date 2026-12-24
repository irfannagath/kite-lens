---
name: security-best-practices
description: Use for explicit security reviews or secure coding requests involving the Kite Lens launcher, CLI adapter, FastAPI, SQLite or dashboard.
---

# Kite Lens security

Follow the [local application contract](../../../plan.md#build-and-run). Review the affected code paths with synthetic data.

- For launcher changes, check locked dependencies and checksum verification before running a downloaded Kite CLI release.
- For the adapter, compare subprocess arguments with the [command allowlist](../../../plan.md#verified-kite-cli-contract). Check timeouts, shell-free execution and sanitised errors. Reject candle requests for instruments outside the active account's holdings.
- For routes and storage, check [FastAPI and SQLite](references/python-fastapi-web-server-security.md).
- For templates and charts, check [Jinja2 and browser JavaScript](references/javascript-general-web-frontend-security.md).

Prioritise confirmed findings by impact. Include the file and line, affected behaviour, proposed fix and regression check. Distinguish verified issues from untested assumptions.

Adapted for Kite Lens from [OpenAI Skills](https://github.com/openai/skills/tree/main/skills/.curated/security-best-practices).
