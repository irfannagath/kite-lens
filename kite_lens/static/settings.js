"use strict";
const form = document.querySelector("#preferences");
const options = Array.from(form.querySelectorAll('[name="section"]'));
function preview() {
  const box = document.querySelector("#preview");
  box.replaceChildren();
  for (const group of ["Overview", "Holdings"]) {
    const heading = document.createElement("h3");
    heading.textContent = group;
    box.append(heading);
    const list = document.createElement("ul");
    const selected = options.filter(item => item.checked && item.dataset.group === group);
    const labels = [group === "Overview" ? "Current balances" : "Position details",
                    ...selected.map(item => item.parentElement.textContent.trim())];
    for (const label of labels) {
      const line = document.createElement("li");
      line.textContent = label;
      list.append(line);
    }
    box.append(list);
  }
}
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
