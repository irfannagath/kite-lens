"use strict";
function plot(canvas, series, labels) {
  const colors = getComputedStyle(document.documentElement);
  const ink = colors.getPropertyValue("--muted");
  const palette = ["--accent", "--fund"];
  const format = new Intl.NumberFormat("en-IN", {maximumFractionDigits: 2});
  new Chart(canvas, {
    type: "line",
    data: {
      labels: series.map(row => row[0]),
      datasets: labels.map((label, i) => ({
        label, data: series.map(row => row[i + 1]), borderWidth: 2,
        borderColor: colors.getPropertyValue(palette[i]), pointRadius: series.length > 24 ? 1 : 3,
        borderDash: i ? [5, 4] : [], spanGaps: false
      }))
    },
    options: {
      locale: "en-IN", color: ink, animation: false, maintainAspectRatio: false,
      interaction: {mode: "index", intersect: false},
      scales: {
        x: {ticks: {color: ink, maxTicksLimit: 6}, grid: {display: false}},
        y: {ticks: {color: ink, callback: value => "₹" + format.format(value)},
            grid: {color: colors.getPropertyValue("--border")}}
      }
    }
  });
}
const historyCanvas = document.querySelector("#history");
if (historyCanvas) plot(historyCanvas, JSON.parse(historyCanvas.dataset.series), ["Holdings value", "Open cost"]);

document.addEventListener("expanded", async event => {
  const box = event.target.querySelector(".instrument");
  if (!box || box.dataset.loaded) return;
  box.dataset.loaded = "yes";
  box.textContent = "Loading daily closes…";
  try {
    const response = await fetch("/prices/" + box.dataset.token + "?hidden=" + box.dataset.hidden, {
      method: "POST", body: new URLSearchParams({csrf: document.querySelector("[name=csrf]").value})
    });
    if (response.status === 409) return location.reload();
    const data = await response.json();
    if (data.reload) return location.reload();
    if (data.error) {
      box.textContent = data.error;
      delete box.dataset.loaded;
      return;
    }
    const heading = document.createElement("h3");
    heading.textContent = "Instrument price history · 90 calendar days";
    const summary = document.createElement("p");
    summary.textContent = data.start + " to " + data.end + " · Close-to-close " + data.change +
      " · Maximum drawdown " + data.decline + ". Independent of ownership dates.";
    box.replaceChildren(heading, summary);
    if (data.series.length) {
      const graph = document.createElement("div");
      graph.className = "plot";
      const canvas = document.createElement("canvas");
      graph.append(canvas);
      const daily = document.createElement("details");
      daily.className = "neutral";
      const title = document.createElement("summary");
      title.textContent = "Daily closes";
      daily.append(title);
      for (const [day, price] of data.series) {
        const line = document.createElement("p");
        line.textContent = day + " · ₹" + Number(price).toLocaleString("en-IN", {maximumFractionDigits: 4});
        daily.append(line);
      }
      box.append(graph, daily);
      plot(canvas, data.series, ["Closing price"]);
    }
  } catch {
    box.textContent = "Could not load prices. Reopen this row to retry.";
    delete box.dataset.loaded;
  }
});
