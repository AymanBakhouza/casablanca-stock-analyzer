

// Phase 3: esta página solo MUESTRA resultados. Todas las cifras financieras
// (rentabilidad, volatilidad, medias móviles, drawdown, tendencia, variación diaria)
// llegan calculadas desde el backend (contrato API v1: prices + metrics).
// Metodología: docs/METHODOLOGY.md.

const TICKER_COLORS = {
  IAM: '#00c896',
  ATW: '#3b82f6',
  BCP: '#f59e0b',
  CIH: '#a855f7',
  LBV: '#ef4444',
  MNG: '#06b6d4',
  TQM: '#f97316',
};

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

// Formato de presentación (no calcula nada).
function fmtPct(value, decimals = 2, signed = true) {
  if (value === null || value === undefined) return '—';
  const sign = signed && value >= 0 ? '+' : '';
  return sign + value.toFixed(decimals) + '%';
}

function fmtMAD(value) {
  return value === null || value === undefined ? '—' : value.toFixed(2) + ' MAD';
}

async function loadStock(ticker) {
  const [prices, metrics] = await Promise.all([CasaAPI.getPrices(ticker), CasaAPI.getMetrics(ticker)]);
  return { rows: prices.rows, metrics };
}

let chartInstance = null;

function renderChart(rows, metrics, ticker) {
  const color   = TICKER_COLORS[ticker] || '#00c896';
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
          tension: 0.4,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: color,
          order: 2,
        },
        {
          label: 'Media móvil 20d',
          data: maData,
          borderColor: '#f59e0b',
          borderWidth: 1.5,
          borderDash: [4, 4],
          fill: false,
          tension: 0.4,
          pointRadius: 0,
          spanGaps: false,
          order: 1,
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: '#0d1318',
          borderColor: '#1a2530',
          borderWidth: 1,
          titleColor: '#6b7f8f',
          padding: 12,
          callbacks: {
            label: ctx => `  ${ctx.dataset.label}: ${ctx.parsed.y?.toFixed(2) ?? '—'} MAD`
          }
        }
      },
      scales: {
        x: {
          grid: { color: 'rgba(255,255,255,0.03)' },
          ticks: {
            color: '#3d5060',
            font: { family: 'DM Mono', size: 10 },
            maxTicksLimit: 12,
          }
        },
        y: {
          grid: { color: 'rgba(255,255,255,0.04)' },
          ticks: {
            color: '#6b7f8f',
            font: { family: 'DM Mono', size: 10 },
            callback: v => v.toFixed(0) + ' MAD',
          }
        }
      }
    }
  });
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
  if (m.price_return_pct !== null) {
    roiEl.style.color = m.price_return_pct >= 0 ? 'var(--green)' : 'var(--red)';
  }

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
  document.getElementById('currentPrice').textContent  = m.last_close.toFixed(2);

  const changeEl = document.getElementById('priceChange');
  changeEl.textContent = fmtPct(change);
  changeEl.className   = 'price-change ' + (change !== null && change < 0 ? 'negative' : 'positive');

  document.title = `${ticker} · ${company.name} — CasaBourse`;
}

function renderTable(rows, m) {
  const daily  = m.series.daily_return_pct;  // alineada con rows (mismo orden de fechas)
  const tbody  = document.getElementById('dailyTableBody');
  tbody.innerHTML = '';

  for (let i = rows.length - 1; i >= Math.max(0, rows.length - 30); i--) {
    const row      = rows[i];
    const varPct   = daily[i];
    const varClass = varPct === null ? 'variation-neu'
      : varPct > 0 ? 'variation-pos' : varPct < 0 ? 'variation-neg' : 'variation-neu';

    tbody.innerHTML += `
      <tr>
        <td style="font-family:var(--font-mono); color:var(--text-muted)">${row.date}</td>
        <td style="font-family:var(--font-mono)">${row.open.toFixed(2)}</td>
        <td style="font-family:var(--font-mono); color:var(--green)">${row.high.toFixed(2)}</td>
        <td style="font-family:var(--font-mono); color:var(--red)">${row.low.toFixed(2)}</td>
        <td style="font-family:var(--font-mono); font-weight:500">${row.close.toFixed(2)}</td>
        <td style="font-family:var(--font-mono); color:var(--text-muted)">${row.volume.toLocaleString()}</td>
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
    showNotice('No se pudieron cargar los datos. Inténtalo de nuevo más tarde.');
    renderEmptyState('Datos no disponibles.');
    return;
  }
  if (current !== requestId) return;  // el usuario ya eligió otra empresa
  renderHero(stock.metrics, ticker, company);
  renderKPIs(stock.metrics);
  renderChart(stock.rows, stock.metrics, ticker);
  renderTable(stock.rows, stock.metrics);

  const color = TICKER_COLORS[ticker] || '#00c896';
  document.getElementById('companyBadge').style.color       = color;
  document.getElementById('companyBadge').style.borderColor = color + '50';
  document.getElementById('companyBadge').style.background  = color + '15';
}

// ── Avisos y estados de error ──
function showNotice(message) {
  const el = document.getElementById('pageNotice');
  el.textContent = message;  // textContent: el valor de la URL nunca se interpreta como HTML
  el.hidden = false;
}

function hideNotice() {
  const el = document.getElementById('pageNotice');
  el.textContent = '';
  el.hidden = true;
}

const KPI_IDS = ['kpiOpen', 'kpiClose', 'kpiROI', 'kpiHigh', 'kpiLow', 'kpiVol', 'kpiDrawdown', 'kpiTrend'];
const KPI_SUB_IDS = ['kpiAnnualized', 'kpiHighDate', 'kpiLowDate', 'kpiDrawdownDates'];

function renderEmptyState(tableMessage) {
  ['companyBadge', 'companyName', 'companySector', 'currentPrice', 'priceChange']
    .concat(KPI_IDS)
    .forEach(id => { document.getElementById(id).textContent = '—'; });
  KPI_SUB_IDS.forEach(id => { document.getElementById(id).textContent = ''; });
  document.getElementById('kpiAnnualized').hidden = true;
  if (chartInstance) { chartInstance.destroy(); chartInstance = null; }
  document.getElementById('dailyTableBody').innerHTML =
    `<tr><td colspan="7" class="loading-row">${tableMessage}</td></tr>`;
}

// ── INIT ──
async function init() {
  const select = document.getElementById('tickerSelect');

  let companies;
  try {
    const list = await CasaAPI.getCompanies();
    companies = Object.fromEntries(list.map(c => [c.ticker, c]));
  } catch (err) {
    console.error('Error cargando datos:', err);
    showNotice('No se pudieron cargar los datos. Inténtalo de nuevo más tarde.');
    renderEmptyState('Datos no disponibles.');
    return;
  }

  const params    = new URLSearchParams(window.location.search);
  const requested = (params.get('ticker') || 'IAM').trim();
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
