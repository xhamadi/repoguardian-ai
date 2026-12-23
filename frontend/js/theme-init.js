// Runs before first paint to avoid a flash of the wrong theme.
(function () {
  try {
    var saved = JSON.parse(localStorage.getItem("rg.theme"));
    if (saved === "light" || saved === "dark") {
      document.documentElement.setAttribute("data-theme", saved);
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) {
      document.documentElement.setAttribute("data-theme", "light");
    }
  } catch (e) {
    /* storage unavailable: keep the default dark theme */
  }
})();
