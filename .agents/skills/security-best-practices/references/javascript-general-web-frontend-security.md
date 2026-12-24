# Jinja2 and browser JavaScript

Adapted from OpenAI's frontend security guide for Kite Lens.

- Keep Jinja2 HTML autoescaping enabled. Use `tojson` for data embedded in script blocks and `textContent` for dynamic labels. Test a synthetic fund name containing HTML characters.
- Load scripts, styles and Chart.js locally. Keep requests on the application origin and include CSRF protection on mutations.
- Keep portfolio data out of browser storage, URLs and console output. Check that hidden amounts stay hidden in chart tooltips, expanded rows and accessible labels.
