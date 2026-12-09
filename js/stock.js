// Phase 3: esta página solo MUESTRA resultados. Todas las cifras financieras
// (rentabilidad, volatilidad, medias móviles, drawdown, tendencia, variación diaria)
// llegan calculadas desde el backend (contrato API v1: prices + metrics).
// Metodología: docs/METHODOLOGY.md. Presentación compartida: js/common.js.

const TREND_LABELS = {
  alcista: 'Alcista',
  bajista: 'Bajista',
  mixta: 'Mixta',
  insufficient_data: 'Datos insuficientes',
};

const UNAVAILABLE_LABELS = {
  insufficient_observations: 'Observaciones insuficientes',
  period_under_one_year: 'Periodo inferior a un año: no se anualiza',
  insufficient_data: 'Datos insuficientes',
  data_gaps: 'Faltan sesiones en el periodo: no se anualiza',
  calendar_not_covered: 'Calendario bursátil no disponible para el periodo',
};

const { fmtPct, fmtMAD, fmtNumber, fmtInt, fmtDate, signClass } = CasaUI;

const SMA_COLOR = '#f59e0b';  // media móvil 20 días: mismo color en la línea y en la leyenda

// Color de texto según el signo (Phase 6.1): 0 y ausencia son neutros, como en el resto de páginas.
const SIGN_COLORS = {
  'roi-positive': 'var(--green)',
  'roi-negative': 'var(--red)',
  'roi-neutral': 'var(--text-muted)',
};

async function loadStock(ticker) {
  const [prices, metrics] = await Promise.all([CasaAPI.getPrices(ticker), CasaAPI.getMetrics(ticker)]);
  return { rows: prices.rows, metrics };
}

let chartInstance = null;

function renderChart(rows, metrics, ticker) {
  const color   = CasaUI.colorFor(ticker);
  const labels  = rows.map(r => r.date.slice(5));
  const prices  = rows.map(r => r.close);
  const maData  = metrics.series.sma_20;  // SMA 20 calculada en el backend

  const ctx = document.getElementById('stockChart').getContext('2d');
  if (chartInstance) chartInstance.destroy();

  const gradient = ctx.createLinearGradient(0, 0, 0, 380);
  gradient.addColorStop(0, color + '28');
  gradient.addColorStop(1, 'transparent');

  chartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: 'Precio cierre',
          data: prices,
          borderColor: color,
          borderWidth: 2,
          backgroundColor: gradient,
          fill: true,
          tension: 0,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: color,
          order: 2,
        },
        {
          label: 'Media móvil 20d',
          data: maData,
          borderColor: SMA_COLOR,
          borderWidth: 1.5,
          borderDash: [4, 4],
          fill: false,
          tension: 0,
          pointRadius: 0,
          spanGaps: false,
          order: 1,
        }
      ]
    },
    options: CasaUI.chartOptions({
      plugins: {
        legend: { display: false },
        tooltip: CasaUI.tooltip(ctx => `  ${ctx.dataset.label}: ${fmtMAD(ctx.parsed.y)}`),
      },
      scales: CasaUI.axes(v => fmtNumber(v, 0) + ' MAD'),
    })
  });
  // La leyenda (HTML) usa los mismos colores que las líneas del gráfico.
  document.getElementById('legendPrice').style.background = color;
  document.getElementById('legendSma').style.background = SMA_COLOR;
  CasaUI.describeChart('stockChart',
    `Precio de cierre diario de ${ticker} en 2024 y su media móvil de 20 días (MAD)`);
}

function setText(id, text, title = '') {
  const el = document.getElementById(id);
  el.textContent = text;
  el.title = title;
  return el;
}

function unavailableTitle(metrics, field) {
  const reason = metrics.unavailable && metrics.unavailable[field];
  return reason ? (UNAVAILABLE_LABELS[reason] || reason) : '';
}

function renderKPIs(m) {
  setText('kpiOpen',  fmtMAD(m.first_close));
  setText('kpiClose', fmtMAD(m.last_close));
  setText('kpiHigh',  fmtMAD(m.period_high));
  setText('kpiHighDate', m.period_high_date || '');
  setText('kpiLow',   fmtMAD(m.period_low));
  setText('kpiLowDate', m.period_low_date || '');
  setText('kpiVol',   fmtPct(m.volatility_annualized_pct, 2, false),
          unavailableTitle(m, 'volatility_annualized_pct'));

  const roiEl = setText('kpiROI', fmtPct(m.price_return_pct),
                        'Rentabilidad acumulada de precio (sin dividendos)');
  roiEl.style.color = SIGN_COLORS[signClass(m.price_return_pct)];

  // Rentabilidad anualizada: solo se muestra cuando existe (periodo >= 252 rentabilidades).
  const annEl = setText('kpiAnnualized',
    m.annualized_return_pct === null ? '' : 'Anualizada: ' + fmtPct(m.annualized_return_pct));
  annEl.hidden = m.annualized_return_pct === null;

  const ddEl = setText('kpiDrawdown', fmtPct(m.max_drawdown_pct, 2, false),
                       unavailableTitle(m, 'max_drawdown_pct'));
  if (m.max_drawdown_pct !== null && m.max_drawdown_pct < 0) ddEl.style.color = 'var(--red)';
  setText('kpiDrawdownDates', m.max_drawdown_peak_date
    ? `${m.max_drawdown_peak_date} → ${m.max_drawdown_trough_date}` : '');

  const trendEl = setText('kpiTrend', TREND_LABELS[m.trend_state.state] || m.trend_state.state, m.trend_state.rule);
  trendEl.className = 'kpi-value trend-' + m.trend_state.state;
}

function renderHero(m, ticker, company) {
  const daily  = m.series.daily_return_pct;
  const change = daily.length ? daily[daily.length - 1] : null;

  document.getElementById('companyBadge').textContent  = ticker;
  document.getElementById('companyName').textContent   = company.name;
  document.getElementById('companySector').textContent = company.sector || '—';
  document.getElementById('currentPrice').textContent  = fmtNumber(m.last_close);

  // La cifra es la variación del último día del periodo (no una cotización en vivo): se indica la fecha.
  const changeEl = document.getElementById('priceChange');
  changeEl.textContent = fmtPct(change);
  changeEl.className   = 'price-change ' + signClass(change);
  document.getElementById('priceCaption').textContent =
    `Cierre del ${fmtDate(m.end_date)} · variación diaria (datos simulados)`;

  document.title = `${ticker} · ${company.name} — CasaBourse`;
}

function renderTable(rows, m) {
  const daily  = m.series.daily_return_pct;  // alineada con rows (mismo orden de fechas)
  const tbody  = document.getElementById('dailyTableBody');
  tbody.innerHTML = '';

  for (let i = rows.length - 1; i >= Math.max(0, rows.length - 30); i--) {
    const row      = rows[i];
    const varPct   = daily[i];
    const varClass = signClass(varPct, 'variation');  // variation-positive / -negative / -neutral

    tbody.innerHTML += `
      <tr>
        <td style="font-family:var(--font-mono); color:var(--text-muted)">${row.date}</td>
        <td style="font-family:var(--font-mono)">${fmtNumber(row.open)}</td>
        <td style="font-family:var(--font-mono); color:var(--green)">${fmtNumber(row.high)}</td>
        <td style="font-family:var(--font-mono); color:var(--red)">${fmtNumber(row.low)}</td>
        <td style="font-family:var(--font-mono); font-weight:500">${fmtNumber(row.close)}</td>
        <td style="font-family:var(--font-mono); color:var(--text-muted)">${fmtInt(row.volume)}</td>
        <td class="${varClass}">${fmtPct(varPct)}</td>
      </tr>
    `;
  }

  document.getElementById('tableCount').textContent = `Últimos 30 días`;
}

// ── Actualizar todo ──
let requestId = 0;

async function updatePage(companies, ticker) {
  const company = companies[ticker];
  if (!company) return;
  const current = ++requestId;
  let stock;
  try {
    stock = await loadStock(ticker);
  } catch (err) {
    console.error('Error cargando datos:', err);
    showNotice(CasaUI.MESSAGES.loadError);
    renderEmptyState(CasaUI.MESSAGES.unavailable);
    return;
  }
  if (current !== requestId) return;  // el usuario ya eligió otra empresa
  renderHero(stock.metrics, ticker, company);
  renderKPIs(stock.metrics);
  renderChart(stock.rows, stock.metrics, ticker);
  renderTable(stock.rows, stock.metrics);

  const color = CasaUI.colorFor(ticker);
  document.getElementById('companyBadge').style.color       = color;
  document.getElementById('companyBadge').style.borderColor = color + '50';
  document.getElementById('companyBadge').style.background  = color + '15';
}

// ── Avisos y estados de error ──
// textContent (CasaUI.showNotice): el valor de la URL nunca se interpreta como HTML.
const showNotice = message => CasaUI.showNotice('pageNotice', message);
const hideNotice = () => CasaUI.hideNotice('pageNotice');

const KPI_IDS = ['kpiOpen', 'kpiClose', 'kpiROI', 'kpiHigh', 'kpiLow', 'kpiVol', 'kpiDrawdown', 'kpiTrend'];
const KPI_SUB_IDS = ['kpiAnnualized', 'kpiHighDate', 'kpiLowDate', 'kpiDrawdownDates'];

function renderEmptyState(tableMessage) {
  ['companyBadge', 'companyName', 'companySector', 'currentPrice', 'priceChange']
    .concat(KPI_IDS)
    .forEach(id => { document.getElementById(id).textContent = '—'; });
  KPI_SUB_IDS.concat(['priceCaption']).forEach(id => { document.getElementById(id).textContent = ''; });
  document.getElementById('kpiAnnualized').hidden = true;
  if (chartInstance) { chartInstance.destroy(); chartInstance = null; }
  document.getElementById('dailyTableBody').innerHTML =
    `<tr><td colspan="7" class="loading-row">${tableMessage}</td></tr>`;
}

// ── INIT ──
async function init() {
  const select = document.getElementById('tickerSelect');

  let companies;
  let list;
  try {
    list = await CasaAPI.getCompanies();
    companies = Object.fromEntries(list.map(c => [c.ticker, c]));
    CasaUI.fillTickerSelect(select, list);  // opciones desde la API, no fijas en el HTML
  } catch (err) {
    console.error('Error cargando datos:', err);
    showNotice(CasaUI.MESSAGES.loadError);
    renderEmptyState(CasaUI.MESSAGES.unavailable);
    return;
  }

  const params    = new URLSearchParams(window.location.search);
  // Sin ?ticker=: IAM si existe; si no, la primera empresa (Phase 6.1: nada fijo a IAM).
  const requested = (params.get('ticker') || CasaUI.defaultTicker(list) || '').trim();
  const ticker    = requested.toUpperCase();

  if (companies[ticker]) {
    select.value = ticker;
    await updatePage(companies, ticker);
  } else {
    select.value = '';
    showNotice(`Empresa no encontrada: «${requested.slice(0, 20)}». Selecciona una empresa de la lista.`);
    renderEmptyState('Selecciona una empresa.');
  }

  select.addEventListener('change', () => {
    hideNotice();
    history.replaceState(null, '', `?ticker=${encodeURIComponent(select.value)}`);
    return updatePage(companies, select.value);
  });
}

init();
