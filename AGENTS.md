# Kite Lens development

Follow [plan.md](plan.md) for scope, stack, delivery order and the Kite CLI contract. Update affected docs and skills when behaviour changes.

- Keep the app local and read-only. Leave login and credentials to Kite CLI. Never inspect its configuration.
- Keep CLI access, normalisation, decimal calculations, storage and rendering separate. Validate account identity and both holdings responses before replacing a snapshot.
- Use synthetic CLI responses and temporary SQLite databases for tests. Keep private data out of logs, screenshots and commits. Compare live totals only with the account owner's consent.
- Run focused tests with `python -m pytest`. For launcher changes, check first and repeat starts. Report any checks you could not run.

## Skills

- [Portfolio validation](.agents/skills/portfolio-validation/SKILL.md) for calculations and snapshot dates
- [UI review](.agents/skills/portfolio-ui-review/SKILL.md) for dashboard changes
- [Security best practices](.agents/skills/security-best-practices/SKILL.md) for explicit security requests
- [Systematic debugging](.agents/skills/systematic-debugging/SKILL.md) for bugs and failing tests
