// Loading indicator and double-submit protection
document.addEventListener("submit", e => {
  const button = e.submitter;
  if (!button) return;
  setTimeout(() => {
    e.target.querySelectorAll("button").forEach(b => b.disabled = true);
    button.innerHTML = '<span class="spinner-border spinner-border-sm"></span> Please wait';
  });
});
window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
document.querySelector("[data-print]")?.addEventListener("click", () => window.print());
