# FastAPI and SQLite

Adapted from OpenAI's FastAPI security guide for Kite Lens.

- Bind to `127.0.0.1`. Validate Host and origin against the local application. Avoid wildcard CORS.
- Require CSRF protection for mutations, including refresh, preference updates and history deletion. Keep GET requests free of user-directed mutations.
- Validate request fields and bind SQL parameters. Derive account scope from the verified CLI identity. Apply it to reads, writes and deletion.
- Test failed sync and account switches with two synthetic accounts. Preserve the last good snapshot without displaying another account's balances.
- Serve only bundled assets from the static directory. Keep databases, logs and runtime files outside it. Return only the fields the view needs and suppress tracebacks and raw CLI output.
