// Runs before the first paint, so the chosen theme doesn't flash.
(() => {
  const t = localStorage.getItem("theme");
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
})();
