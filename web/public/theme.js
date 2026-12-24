// Runs before first paint so the saved theme never flashes.
try { document.documentElement.dataset.theme = localStorage.getItem("shelf.theme") === "light" ? "light" : "dark"; } catch {}
