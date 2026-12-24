---
name: systematic-debugging
description: Investigate Kite Lens bugs, unexpected behaviour and failing tests before proposing a fix.
---

# Trace a failure

1. Reproduce the smallest failing case with synthetic CLI responses and temporary storage. Record the expected and observed behaviour.
2. Compare with a working case. Trace the first difference through the relevant layers, from CLI response to normalisation, calculation, snapshot and rendered view. Use sanitised status information.
3. Test one explanation at a time. For intermittent failures, isolate shared state and wait for an observable condition with a timeout instead of a fixed delay.
4. Add a regression test that reproduces the failure. Fix the cause, rerun the test and check related behaviour with `python -m pytest`.

Report the cause, fix and verification. If the cause remains uncertain, state what the evidence rules out.

Adapted from [Superpowers](https://github.com/obra/superpowers/tree/main/skills/systematic-debugging).
