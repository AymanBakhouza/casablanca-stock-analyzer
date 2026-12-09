// Utilidades de presentación compartidas por todas las páginas (Phase 4).
//
// Solo formatean y muestran datos: ninguna función calcula cifras financieras.
// Todas las cifras llegan calculadas del backend (docs/METHODOLOGY.md) a través de
// js/api.js. Se carga después de js/api.js y antes del script de cada página.

const CasaUI = (() => {
  const TICKER_COLORS = {
    IAM: '#00c896',
    ATW: '#3b82f6',
    BCP: '#f59e0b',
    CIH: '#a855f7',
    LBV: '#ef4444',
    MNG: '#06b6d4',
    TQM: '#f97316',
  };
  const DEFAULT_COLOR = '#00c896';

  const MESSAGES = {
    loading: 'Cargando datos...',
    loadError: 'No se pudieron cargar los datos. Inténtalo de nuevo más tarde.',
    unavailable: 'Datos no disponibles.',
  };

  function colorFor(ticker) {
    return TICKER_COLORS[ticker] || DEFAULT_COLOR;
  }

  // Escapa texto para insertarlo en plantillas HTML (nombres, sectores, tickers).
  function escapeHTML(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }

  function isMissing(value) {
    return value === null || value === undefined || Number.isNaN(value);
  }

  // Porcentaje ya calculado en el backend: solo se formatea.
  function fmtPct(value, decimals = 2, signed = true) {
    if (isMissing(value)) return '—';
    const sign = signed && value >= 0 ? '+' : '';
    return sign + value.toFixed(decimals) + '%';
  }

  function fmtNumber(value, decimals = 2) {
    return isMissing(value) ? '—' : value.toFixed(decimals);
  }

  function fmtMAD(value) {
    return isMissing(value) ? '—' : value.toFixed(2) + ' MAD';
  }

  // Clase de color para un valor con signo: 0 y ausencia son neutros.
  function signClass(value, prefix = 'roi') {
    if (isMissing(value) || value === 0) return `${prefix}-neutral`;
    return value > 0 ? `${prefix}-positive` : `${prefix}-negative`;
  }

  function prefersReducedMotion() {
    try {
      return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
        && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (_) {
      return false;
    }
  }

  // ── Gráficos: un solo tema para todas las páginas ──
  const CHART_THEME = {
    tick: '#73879a',       // --text-dim (contraste AA)
    tickStrong: '#8b9cab', // --text-muted (contraste AA)
    gridX: 'rgba(255,255,255,0.03)',
    gridY: 'rgba(255,255,255,0.04)',
    tooltipBg: '#0d1318',
    tooltipBorder: '#1a2530',
  };

  function tooltip(labelCallback, extra = {}) {
    return {
      backgroundColor: CHART_THEME.tooltipBg,
      borderColor: CHART_THEME.tooltipBorder,
      borderWidth: 1,
      titleColor: CHART_THEME.tickStrong,
      padding: 12,
      callbacks: { label: labelCallback },
      ...extra,
    };
  }

  function axes(yTickCallback) {
    return {
      x: {
        grid: { color: CHART_THEME.gridX },
        ticks: { color: CHART_THEME.tick, font: { family: 'DM Mono', size: 10 }, maxTicksLimit: 12 },
      },
      y: {
        grid: { color: CHART_THEME.gridY },
        ticks: { color: CHART_THEME.tickStrong, font: { family: 'DM Mono', size: 10 }, callback: yTickCallback },
      },
    };
  }

  // Opciones base comunes; cada página añade sus ejes y su tooltip.
  function chartOptions(extra = {}) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      animation: prefersReducedMotion() ? false : undefined,
      interaction: { mode: 'index', intersect: false },
      ...extra,
    };
  }

  // Nombre accesible del gráfico (los <canvas> llevan role="img").
  function describeChart(canvasId, label) {
    document.getElementById(canvasId).setAttribute('aria-label', label);
  }

  // ── Avisos ──
  function showNotice(id, message) {
    const el = document.getElementById(id);
    el.textContent = message;  // textContent: nunca se interpreta como HTML
    el.hidden = false;
  }

  function hideNotice(id) {
    const el = document.getElementById(id);
    el.textContent = '';
    el.hidden = true;
  }

  // ── Listas de empresas generadas desde la API (no hay tickers fijos en el HTML) ──
  function optionsHTML(companies, { selected = null, disabled = null, withName = true } = {}) {
    return companies.map(c => {
      const t = escapeHTML(c.ticker);
      const label = withName ? `${t} — ${escapeHTML(c.name)}` : t;
      return `<option value="${t}"${c.ticker === selected ? ' selected' : ''}` +
             `${c.ticker === disabled ? ' disabled' : ''}>${label}</option>`;
    }).join('');
  }

  function fillTickerSelect(select, companies, options = {}) {
    select.innerHTML = optionsHTML(companies, options);
    if (options.selected !== undefined && options.selected !== null) select.value = options.selected;
  }

  function chipsHTML(companies, active) {
    return companies.map(c => {
      const t = escapeHTML(c.ticker);
      const on = c.ticker === active;
      return `<button type="button" class="chip${on ? ' active' : ''}" data-ticker="${t}" ` +
             `aria-pressed="${on}">${t}</button>`;
    }).join('');
  }

  return {
    TICKER_COLORS, MESSAGES, CHART_THEME,
    colorFor, escapeHTML, fmtPct, fmtNumber, fmtMAD, signClass, prefersReducedMotion,
    tooltip, axes, chartOptions, describeChart,
    showNotice, hideNotice,
    optionsHTML, fillTickerSelect, chipsHTML,
  };
})();
