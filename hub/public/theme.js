// Runs before the first paint so a saved theme never flashes. External because the CSP blocks inline scripts.
try {
  const theme = localStorage.getItem("tara-theme")
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme
} catch { /* Storage can be blocked. The system theme still applies. */ }
