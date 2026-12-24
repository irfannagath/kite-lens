"use strict";

// Keep the original submitter intact for reset, confirmation and CSRF fields.
document.querySelectorAll('form[action*="/refresh"]').forEach(form => {
  form.addEventListener("submit", event => {
    if (event.defaultPrevented) return;
    if (form.getAttribute("aria-busy") === "true") {
      event.preventDefault();
      return;
    }
    const button = form.querySelector("button");
    const label = button.innerHTML;
    form.setAttribute("aria-busy", "true");
    button.disabled = true;
    button.textContent = "Refreshing…";
    // A Settings navigation can be cancelled by the unsaved-changes prompt.
    window.addEventListener("beforeunload", () => {
      setTimeout(() => {
        form.removeAttribute("aria-busy");
        button.disabled = false;
        button.innerHTML = label;
      }, 0);
    }, {once: true});
  });
});

// Browser history can otherwise restore a portfolio from before a privacy change.
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});
