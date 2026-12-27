// =========================================================================
// Theme: Theme-System (Phase 7) (C2-Modularisierung von app.js — reine Code-Verschiebung).
// =========================================================================

// =========================================================================
// Theme-System (Phase 7): Themes ändern ausschließlich Farben.
// data-theme auf <html>, gespeichert in localStorage (gw_theme, try/catch).
// ECharts liest seine Farben aus den CSS-Variablen und wird bei
// Theme-Wechsel neu gezeichnet.
// =========================================================================
const THEME_NAMES = ['auto', 'dark', 'light', 'ocean', 'forest', 'sunset'];

let currentTheme = (() => {
  try {
    const stored = localStorage.getItem('gw_theme');
    if (stored && THEME_NAMES.indexOf(stored) !== -1) return stored;
  } catch (e) { /* ignorieren */ }
  return 'auto';
})();

function applyTheme(themeName) {
  if (THEME_NAMES.indexOf(themeName) === -1) themeName = 'auto';
  currentTheme = themeName;
  document.documentElement.setAttribute('data-theme', themeName);
  try { localStorage.setItem('gw_theme', themeName); } catch (e) {}
  const select = document.getElementById('theme-select');
  if (select) select.value = themeName;
  // ECharts neu zeichnen (Farben aus CSS-Variablen)
  redrawCharts();
}

function redrawCharts() {
  if (!statsData) return;
  const p = statsProfile;
  const dayUpstream = p ? (statsData.profile_by_day_upstream || {})[p] || {} : statsData.by_day_upstream || {};
  const hourUpstream = p ? (statsData.profile_by_hour_upstream || {})[p] || {} : statsData.by_hour_upstream || {};
  drawDayUpstreamChart(dayUpstream);
  drawHourUpstreamChart(hourUpstream);
}

// System-Theme-Erkennung (nur für "auto" relevant; theme-init.js setzt
// bereits data-theme, hier nur Reaktion auf prefers-color-scheme-Wechsel)
function detectSystemTheme() {
  const darkModeQuery = window.matchMedia('(prefers-color-scheme: dark)');
  darkModeQuery.addEventListener('change', () => {
    if (currentTheme === 'auto') {
      document.documentElement.setAttribute('data-theme', 'auto');
      redrawCharts();
    }
  });
}
