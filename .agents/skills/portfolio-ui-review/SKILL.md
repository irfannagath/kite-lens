---
name: portfolio-ui-review
description: Design or review Kite Lens Overview, Holdings, Risk and Settings screens for readability, responsive layout, accessibility and privacy. Skip backend-only changes.
---

# Review the dashboard

Read the [investor experience](../../../plan.md#investor-experience) and inspect existing templates and styles. Keep headings short. Check the default Review layout, Deep dive and custom selections. Make the primary figures and last sync easy to find in each layout.

Use synthetic data. Check the affected page at phone and desktop widths in light and dark themes when runnable.

- Try a long fund name, ₹12,34,567.89, a loss, fractional units, zero and an unavailable value. Check alignment, clipping, Indian grouping and IST labels. Convey gains and losses without relying on colour.
- In Overview's Portfolio breadth table, show At cost only when a matched instrument breaks even.
- In Overview's Holdings value change, show the selected window, actual elapsed calendar days, and both saved dates and values before explaining the split. Check a shorter actual span and no earlier snapshot. Label per-holding changes as net value changes, not gains or losses.
- Use the keyboard to reach relevant controls, sort columns and expand rows. Check focus visibility and accessible names. Provide a text equivalent for chart values.
- Toggle amount hiding and inspect expanded rows, charts, tooltips and accessible labels for exposed amounts. Check that freshness, missing-data and session warnings remain visible.
- Try empty holdings and failed refresh after a successful sync. Verify stale balances are clearly labelled. Check that disabled sections make no extra CLI calls using a fake adapter.

Check preset changes, preview, save, reset and persistence across launches. Verify both Holdings views and confirm the daily chart cache is shared between them. Use only temporary storage for the history deletion confirmation.

With Chrome and Playwright installed, run `python -m tests.smoke_ui` for a synthetic browser check. Inspect the layout visually as well. Verify that searches carry across Holdings views and that resetting settings only takes effect after saving.

Check Risk with no history, partial coverage and enough shared observations. Verify navigation alone requests no candles, explicit loads share the Holdings cache and stopping preserves completed work. Simulate a failed download and check that retry fetches only missing histories. With more than 12 instruments, check column paging, sticky matrix labels and the ranked comparison against one instrument. Verify Reset sort preserves Holdings filters and the Settings preview includes Risk.

Report concrete issues by page and state. If only source review was possible, identify the visual checks still outstanding.
