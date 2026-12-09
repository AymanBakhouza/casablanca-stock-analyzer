// Utilidades de presentación compartidas por todas las páginas (Phase 4).
//
// Solo formatean y muestran datos: ninguna función calcula cifras financieras.
// Todas las cifras llegan calculadas del backend (docs/METHODOLOGY.md) a través de
// js/api.js. Se carga después de js/api.js y antes del script de cada página.

const CasaUI = (() => {
  // Colores de empresa (Phase 6.2, D1): solo para las líneas de los gráficos y su leyenda.
  // Ninguno coincide con el verde de ganancia ni con el rojo de pérdida (css/style.css):
  // IAM y LBV se cambiaron por ese motivo. Contraste ≥ 3:1 sobre el fondo (tests).
  const TICKER_COLORS = {
    IAM: '#ec4899',
    ATW: '#3b82f6',
    BCP: '#f59e0b',
    CIH: '#a855f7',
    LBV: '#d4a373',
    MNG: '#06b6d4',
    TQM: '#f97316',
  };
  const DEFAULT_COLOR = '#94a3b8';  // empresa sin color asignado: neutro

  const MESSAGES = {
    loading: 'Cargando datos...',
    loadError: 'No se pudieron cargar los datos. Inténtalo de nuevo más tarde.',
    unavailable: 'Datos no disponibles.',
  };

  function colorFor(ticker) {
    return TICKER_COLORS[ticker] || DEFAULT_COLOR;
  }

  // Empresa por defecto: la preferida si está en la lista; si no, la primera (null si no hay).
  function defaultTicker(companies, preferred = 'IAM') {
    if (!companies || !companies.length) return null;
    return companies.some(c => c.ticker === preferred) ? preferred : companies[0].ticker;
  }

  // Escapa texto para insertarlo en plantillas HTML (nombres, sectores, tickers).
  function escapeHTML(value) {
    return String(value ?? '').replace(/[&<>"']/g, ch => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }

  function isMissing(value) {
    return value === null || value === undefined || Number.isNaN(value);
  }

  // ── Formato numérico español (Phase 6.1): coma decimal y punto de miles ──
  // Mismo formato en cualquier navegador, sea cual sea su idioma: 457,10 · 230.270.
  // Regla de la RAE: los números de cuatro cifras no llevan separador (1722).
  const LOCALE = 'es-ES';
  const numberFormats = new Map();

  function numberFormat(decimals) {
    if (!numberFormats.has(decimals)) {
      numberFormats.set(decimals, new Intl.NumberFormat(LOCALE, {
        minimumFractionDigits: decimals, maximumFractionDigits: decimals,
      }));
    }
    return numberFormats.get(decimals);
  }

  // -0 (o un valor que redondea a cero por debajo) se muestra como 0, nunca como "-0,00".
  function fmtNumber(value, decimals = 2) {
    if (isMissing(value)) return '—';
    const text = numberFormat(decimals).format(value);
    return /^-0(,0*)?$/.test(text) ? text.slice(1) : text;
  }

  function fmtInt(value) {
    return fmtNumber(value, 0);
  }

  // Porcentaje ya calculado en el backend: solo se formatea.
  function fmtPct(value, decimals = 2, signed = true) {
    if (isMissing(value)) return '—';
    const text = fmtNumber(value, decimals);
    const sign = signed && !text.startsWith('-') ? '+' : '';
    return sign + text + '%';
  }

  function fmtMAD(value) {
    return isMissing(value) ? '—' : fmtNumber(value, 2) + ' MAD';
  }

  // Fecha ISO (AAAA-MM-DD) → DD/MM/AAAA, partiendo el texto: sin Date ni zonas horarias.
  function fmtDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso ?? ''));
    return match ? `${match[3]}/${match[2]}/${match[1]}` : '—';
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
    tooltipBg: '#0d1318',  // --bg-2
    tooltipBorder: 'rgba(255,255,255,0.14)',  // --border-strong
    sma: '#c9d4df',        // media móvil (D2): neutra y discontinua, nunca un color de empresa
    // Phase 6.3: SMA 50 y SMA 200, también neutras; se distinguen por tono y por trazo.
    sma50: '#8fa3b5',
    sma200: '#f1f5f9',
    heroLine: '#8b9cab',   // gráfico decorativo de la portada: neutro (D1)
    // Marcadores del mejor y del peor día: significado de ganancia y pérdida (--gain, --loss).
    gain: '#00c896',
    loss: '#ef4444',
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
    colorFor, defaultTicker, escapeHTML, fmtPct, fmtNumber, fmtInt, fmtMAD, fmtDate,
    signClass, prefersReducedMotion,
    tooltip, axes, chartOptions, describeChart,
    showNotice, hideNotice,
    optionsHTML, fillTickerSelect, chipsHTML,
  };
})();
