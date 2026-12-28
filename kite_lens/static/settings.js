"use strict";
const form = document.querySelector("#preferences");
const options = Array.from(form.querySelectorAll('[name="section"]'));
const initial = new URLSearchParams(new FormData(form)).toString();
const saved = document.querySelector(".notice");
function dirty() {
  return initial !== new URLSearchParams(new FormData(form)).toString();
}
function preventLoss(event) {
  event.preventDefault();
  event.returnValue = true;
}
function preview() {
  const unsaved = dirty();
  document.querySelector("#dirty").textContent = unsaved ? "Unsaved changes" : "";
  if (saved && unsaved) saved.hidden = true;
  if (unsaved) window.addEventListener("beforeunload", preventLoss);
  else window.removeEventListener("beforeunload", preventLoss);
  const box = document.querySelector("#preview");
  box.replaceChildren();
  const fixed = {Overview: "Current balances", Holdings: "Position details",
                 Risk: "Concentration and on-demand price analysis"};
  for (const [group, first] of Object.entries(fixed)) {
    const heading = document.createElement("h3");
    heading.textContent = group;
    box.append(heading);
    const list = document.createElement("ul");
    const selected = options.filter(item => item.checked && item.dataset.group === group);
    const labels = [first, ...selected.map(item => item.parentElement.textContent.trim())];
    for (const label of labels) {
      const line = document.createElement("li");
      line.textContent = label;
      list.append(line);
    }
    box.append(list);
  }
}
form.addEventListener("submit", () => window.removeEventListener("beforeunload", preventLoss));
document.querySelector("#reset").addEventListener("click", () => {
  form.elements.preset.value = "review";
  form.elements.theme.value = "system";
  form.querySelector("[name=hidden]").checked = false;
  form.elements.sync.checked = true;
  document.documentElement.dataset.theme = "system";
  form.querySelector("[value=review]").dispatchEvent(new Event("change", {bubbles: true}));
});
form.addEventListener("change", event => {
  if (event.target.name === "preset") {
    for (const item of options) {
      item.checked = event.target.value === "deep" || item.dataset.review === "yes";
    }
  }
  if (event.target.name === "theme") document.documentElement.dataset.theme = event.target.value;
  preview();
});
preview();
