"use strict";

const panels = document.querySelectorAll(".positions");
const switches = document.querySelectorAll("[data-view]");
const filtersByPanel = new Map();
switches.forEach(button => button.addEventListener("click", () => {
  const active = document.querySelector(".positions:not([hidden])");
  const selection = filtersByPanel.get(active).read();
  panels.forEach(panel => {
    panel.hidden = panel.id !== button.dataset.view;
    if (!panel.hidden) filtersByPanel.get(panel).apply(selection);
  });
  switches.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
}));
for (const panel of panels) {
  const table = panel.querySelector("table");
  const search = panel.querySelector("input");
  const filters = panel.querySelectorAll(".filters button");
  const columns = table.querySelectorAll("thead th");
  const select = panel.querySelector("select");
  const direction = panel.querySelector(".direction");
  const empty = panel.querySelector(".no-match");
  const count = panel.querySelector(".count");
  const rows = Array.from(table.tBodies, (body, order) => {
    const button = body.querySelector(".expand");
    const details = body.querySelector(".detail");
    body.rows[0].addEventListener("click", event => {
      if (!event.target.closest("button") && !window.getSelection().toString()) button.click();
    });
    button.addEventListener("click", () => {
      details.hidden = !details.hidden;
      if (!details.hidden) details.dispatchEvent(new Event("expanded", {bubbles: true}));
      button.setAttribute("aria-expanded", String(!details.hidden));
    });
    return {
      body, order,
      ranks: JSON.parse(body.dataset.ranks),
      text: (button.querySelector("span").textContent + " " + body.dataset.id).toLowerCase()
    };
  });

  let kind = "";
  const defaultColumn = panel.id === "impact" ? -1 : 4;
  const reset = panel.querySelector(".reset-sort");
  let column = defaultColumn;
  let ascending = false;

  function filter() {
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    for (const {body, text} of rows) {
      body.hidden = Boolean(kind && body.dataset.kind !== kind) || !text.includes(query);
      if (!body.hidden) visible++;
    }
    for (const button of filters) {
      button.setAttribute("aria-pressed", String(button.dataset.kind === kind));
    }
    const noun = panel.id === "impact" ? "instrument" : "position";
    count.textContent = (visible === rows.length ? "" : visible + " of ") +
      rows.length + " " + noun + (rows.length === 1 ? "" : "s");
    empty.hidden = visible !== 0;
  }

  filtersByPanel.set(panel, {
    read: () => ({query: search.value, kind}),
    apply(selection) {
      search.value = selection.query;
      kind = selection.kind;
      filter();
    }
  });

  function sort(index, asc) {
    column = index;
    ascending = asc;
    select.value = String(column);
    direction.textContent = ascending ? "Asc ↑" : "Desc ↓";
    direction.setAttribute("aria-label", ascending ? "Sort descending" : "Sort ascending");
    panel.querySelector(".sort-status").textContent =
      select.selectedOptions[0].textContent + (ascending ? " · Ascending" : " · Descending");
    columns.forEach((header, i) => {
      if (i === column) header.setAttribute("aria-sort", ascending ? "ascending" : "descending");
      else header.removeAttribute("aria-sort");
    });
    columns[4].classList.toggle("absolute", index === -1);
    columns[4].classList.toggle("smallest-first", index === -1 && ascending);
    reset.hidden = column === defaultColumn && !ascending;
    if (index === -1) columns[4].setAttribute("aria-sort", "other");
    rows.sort((a, b) => {
      if (column === -1) return (ascending ? -1 : 1) * (a.order - b.order);
      const x = a.ranks[column], y = b.ranks[column];
      if (x === null || y === null) return Number(x === null) - Number(y === null);
      return (ascending ? x - y : y - x) || a.ranks[0] - b.ranks[0];
    });
    for (const row of rows) table.append(row.body);
  }

  search.addEventListener("input", filter);
  filters.forEach(button => button.addEventListener("click", () => {
    kind = button.dataset.kind;
    filter();
  }));
  empty.querySelector("button").addEventListener("click", () => {
    search.value = "";
    kind = "";
    filter();
    search.focus();
  });
  columns.forEach((header, i) => header.querySelector("button").addEventListener("click",
    () => sort(i, i === column ? !ascending : i === 0)));
  select.addEventListener("change", () => sort(Number(select.value), select.value === "0"));
  direction.addEventListener("click", () => sort(column, !ascending));
  reset.addEventListener("click", () => {
    sort(defaultColumn, false);
    if (select.offsetWidth) select.focus();
    else columns[4].querySelector("button").focus();
  });
  if (panel.id === "impact") select.add(new Option("Absolute P&L", "-1"));
  sort(defaultColumn, false);
  filter();
}
