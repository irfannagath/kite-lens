"use strict";

const loadRisk = document.querySelector("#load-risk");
if (loadRisk) {
  const stop = document.querySelector("#stop-risk");
  const progress = document.querySelector("#progress");
  const bar = document.querySelector("#download-progress");
  let stopped = false;
  stop.addEventListener("click", () => {
    stopped = true;
    stop.disabled = true;
    progress.textContent = "Stopping after the current instrument…";
  });

  loadRisk.addEventListener("click", async () => {
    const tokens = JSON.parse(loadRisk.dataset.tokens);
    const params = new URLSearchParams({
      csrf: document.querySelector("[name=csrf]").value,
      day: loadRisk.dataset.day,
      snapshot: loadRisk.dataset.snapshot
    });
    loadRisk.disabled = true;
    stop.hidden = false;
    stop.disabled = false;
    stopped = false;
    let disconnected = false;
    bar.max = tokens.length;
    bar.value = 0;
    bar.hidden = false;
    const failed = document.querySelector("#failed-load");
    if (failed) failed.hidden = true;
    for (const [index, token] of tokens.entries()) {
      if (stopped) break;
      progress.textContent = "Loading history " + (index + 1) + " of " + tokens.length + "…";
      try {
        const response = await fetch("/risk/load/" + token, {method: "POST", body: params});
        if (response.status === 409) return location.reload();
        if (!response.ok) throw new Error();
        const result = await response.json();
        if (result.reload) return location.reload();
        bar.value = index + 1;
      } catch {
        disconnected = true;
        break;
      }
    }
    if (!disconnected) return location.reload();
    bar.hidden = true;
    if (failed) failed.hidden = false;
    progress.textContent = "Unable to reach Kite Lens. Check the launcher and retry. Saved histories will be reused.";
    loadRisk.disabled = false;
    loadRisk.textContent = "Retry missing";
    stop.hidden = true;
  });
}

const order = document.querySelector("#risk-order");
if (order) {
  const body = document.querySelector(".contributions tbody");
  order.addEventListener("change", () => {
    const field = order.value;
    const sorted = Array.from(body.rows).sort((a, b) => Number(b.dataset[field]) - Number(a.dataset[field]));
    body.append(...sorted);
    body.parentElement.parentElement.scrollTop = 0;
  });
}

const matrix = document.querySelector(".matrix");
if (matrix) {
  const values = JSON.parse(matrix.dataset.correlations);
  matrix.removeAttribute("data-correlations");
  const focus = document.querySelector("#focus-instrument");
  const names = Array.from(focus.options).slice(1).map(option => option.textContent);
  const table = matrix.querySelector("table");
  const pages = document.querySelector("#matrix-pages");
  const [back, next] = pages.querySelectorAll("button");
  const pageSize = 12;
  let start = 0;

  function coefficient(i, j) {
    return values[Math.max(i, j)][Math.min(i, j)];
  }
  function header(row, text, scope) {
    const cell = document.createElement("th");
    cell.textContent = text;
    cell.scope = scope;
    row.append(cell);
  }
  function render() {
    const single = focus.value !== "";
    const indices = names.map((_, i) => i);
    const columns = single ? [Number(focus.value)] : indices.slice(start, start + pageSize);
    pages.hidden = single || names.length <= pageSize;
    back.disabled = start === 0;
    next.disabled = start + pageSize >= names.length;
    document.querySelector("#column-range").textContent =
      "Columns " + (start + 1) + "–" + (start + columns.length) + " of " + names.length;
    table.tHead.replaceChildren();
    const head = table.tHead.insertRow();
    header(head, "Instrument", "col");
    for (const j of columns) header(head, names[j], "col");
    if (single) {
      const j = columns[0];
      indices.splice(j, 1);
      indices.sort((a, b) => (coefficient(b, j) ?? -101) - (coefficient(a, j) ?? -101));
    }
    const fragment = document.createDocumentFragment();
    for (const i of indices) {
      const row = document.createElement("tr");
      header(row, names[i], "row");
      for (const j of columns) {
        const cell = row.insertCell();
        const v = coefficient(i, j);
        if (v === null) {
          cell.textContent = "—";
          cell.setAttribute("aria-label", "Unavailable");
        } else {
          cell.className = i === j ? "self" : v >= 0 ? "positive" : "inverse";
          cell.style.setProperty("--strength", Math.abs(v) * 0.38 + "%");
          cell.textContent = (v > 0 ? "+" : "") + (v / 100).toFixed(2);
        }
        cell.title = names[i] + " / " + names[j] + " · " + cell.textContent;
      }
      fragment.append(row);
    }
    table.tBodies[0].replaceChildren(fragment);
    matrix.scrollTo(0, 0);
  }
  back.addEventListener("click", () => { start -= pageSize; render(); });
  next.addEventListener("click", () => { start += pageSize; render(); });
  focus.addEventListener("change", render);
  render();
}
