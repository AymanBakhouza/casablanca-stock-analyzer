
const TICKER_COLORS = {
  IAM: '#00c896',
  ATW: '#3b82f6',
  BCP: '#f59e0b',
  CIH: '#a855f7',
  LBV: '#ef4444',
  MNG: '#06b6d4',
  TQM: '#f97316',
};

const SECTORS = {
  IAM: 'Telecomunicaciones',
  ATW: 'Banca',
  BCP: 'Banca',
  CIH: 'Banca',
  LBV: 'Distribución',
  MNG: 'Minería',
  TQM: 'Energía',
};

// Carga el contrato API v1 (js/api.js). Los precios se adaptan a la forma de fila que
// usan los gráficos: { ticker, fecha, cierre, ... }. Las cifras financieras (rentabilidad,
// mediana, mejor empresa) llegan calculadas del backend: aquí solo se muestran.
async function loadMarketData() {
  const [companies, summary] = await Promise.all([CasaAPI.getCompanies(), CasaAPI.getSummary()]);
  const histories = await Promise.all(companies.map(c => CasaAPI.getPrices(c.ticker)));
  const rows = histories.flatMap((history, i) => history.rows.map(r => ({
    ticker:         companies[i].ticker,
    nombre_empresa: companies[i].name,
    sector:         companies[i].sector,
    fecha:          r.date,
    apertura:       r.open,
    maximo:         r.high,
    minimo:         r.low,
    cierre:         r.close,
    volumen:        r.volume,
  })));
  return { companies, summary, rows };
}

// Formato de presentación (no calcula nada).
function fmtPct(value, decimals = 2) {
  if (value === null || value === undefined) return '—';
  return (value >= 0 ? '+' : '') + value.toFixed(decimals) + '%';
}

function groupByTicker(data) {
  return data.reduce((acc, row) => {
    if (!acc[row.ticker]) acc[row.ticker] = [];
    acc[row.ticker].push(row);
    return acc;
  }, {});
}

function animateCount(el, target, decimals = 0, prefix = '', suffix = '') {
  const duration = 1200;
  const start    = performance.now();
  const from     = 0;
  function step(now) {
    const progress = Math.min((now - start) / duration, 1);
    const ease     = 1 - Math.pow(1 - progress, 3);
    const val      = from + (target - from) * ease;
    el.textContent = prefix + val.toFixed(decimals) + suffix;
    if (progress < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

let mainChartInstance = null;
let heroChartInstance = null;

function renderMainChart(data, ticker) {
  const rows   = data[ticker];
  const labels = rows.map(r => r.fecha.slice(5)); // MM-DD
  const values = rows.map(r => r.cierre);
  const color  = TICKER_COLORS[ticker];

  const ctx = document.getElementById('mainChart').getContext('2d');

  if (mainChartInstance) mainChartInstance.destroy();

  const gradient = ctx.createLinearGradient(0, 0, 0, 350);
  gradient.addColorStop(0,   color + '30');
  gradient.addColorStop(1,   'transparent');

  mainChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: ticker,
        data: values,
        borderColor: color,
        borderWidth: 2,
        backgroundColor: gradient,
        fill: true,
        tension: 0.4,
        pointRadius: 0,
        pointHoverRadius: 5,
        pointHoverBackgroundColor: color,
      }]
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
          bodyColor: color,
          padding: 12,
          callbacks: {
            label: ctx => `  ${ctx.parsed.y.toFixed(2)} MAD`
          }
        }
      },
      scales: {
        x: {
          grid: { color: 'rgba(255,255,255,0.03)' },
          ticks: {
            color: '#3d5060', font: { family: 'DM Mono', size: 10 },
            maxTicksLimit: 12,
          }
        },
        y: {
          grid: { color: 'rgba(255,255,255,0.04)' },
          ticks: {
            color: '#6b7f8f', font: { family: 'DM Mono', size: 10 },
            callback: v => v.toFixed(0) + ' MAD',
          }
        }
      }
    }
  });
}

function renderHeroChart(data) {
  const rows   = data['IAM'];
  const labels = rows.map(r => r.fecha.slice(5));
  const values = rows.map(r => r.cierre);

  const ctx = document.getElementById('heroMiniChart').getContext('2d');

  const gradient = ctx.createLinearGradient(0, 0, 0, 240);
  gradient.addColorStop(0, 'rgba(0,200,150,0.25)');
  gradient.addColorStop(1, 'transparent');

  heroChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        data: values,
        borderColor: '#00c896',
        borderWidth: 1.5,
        backgroundColor: gradient,
        fill: true,
        tension: 0.4,
        pointRadius: 0,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: {
        x: { display: false },
        y: { display: false }
      }
    }
  });
}

function renderTable(companies) {
  const tbody = document.getElementById('stocksTableBody');
  tbody.innerHTML = '';

  companies.forEach((c, i) => {
    const roi      = c.price_return_pct;  // rentabilidad de precio calculada en el backend
    const roiClass = roi >= 0 ? 'roi-positive' : 'roi-negative';

    tbody.innerHTML += `
      <tr>
        <td style="color: var(--text-dim); font-family: var(--font-mono)">${i + 1}</td>
        <td><strong>${c.name}</strong></td>
        <td><span class="ticker-badge">${c.ticker}</span></td>
        <td><span class="sector-tag">${c.sector || SECTORS[c.ticker] || '—'}</span></td>
        <td style="font-family:var(--font-mono)">${c.first_close.toFixed(2)} MAD</td>
        <td style="font-family:var(--font-mono)">${c.last_close.toFixed(2)} MAD</td>
        <td class="${roiClass}">${fmtPct(roi)}</td>
        <td><a href="stock.html?ticker=${c.ticker}" class="btn-detail">Ver →</a></td>
      </tr>
    `;
  });
}

function renderCards(data, summary) {
  // Total filas (recuento de registros, no es un cálculo financiero)
  const total = Object.values(data).reduce((s, r) => s + r.length, 0);
  const totalEl = document.getElementById('totalRows');
  animateCount(totalEl, total);

  const best = summary.best_performer;
  document.getElementById('bestStock').textContent  = best.ticker;
  document.getElementById('bestReturn').textContent = `${fmtPct(best.price_return_pct, 1)} rentabilidad (precio) 2024`;

  // Rentabilidad mediana de las empresas (definición en docs/METHODOLOGY.md)
  const median   = summary.median_price_return_pct;
  const medianEl = document.getElementById('medianReturn');
  medianEl.title = summary.definition;
  animateCount(medianEl, median, 2, median >= 0 ? '+' : '', '%');

  const countEl = document.querySelector('[data-count="7"]');
  animateCount(countEl, summary.company_count);

  document.getElementById('fechaHoy').textContent =
    new Date().toLocaleDateString('es-ES', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
}


function initChips(data) {
  document.querySelectorAll('.chip').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.chip').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      renderMainChart(data, btn.dataset.ticker);
    });
  });
}


function renderLoadError() {
  const tbody = document.getElementById('stocksTableBody');
  // Texto fijo, sin datos externos: seguro como HTML.
  tbody.innerHTML = '<tr><td colspan="8" class="error-row">' +
    'No se pudieron cargar los datos del mercado. Inténtalo de nuevo más tarde.</td></tr>';
}

async function init() {
  try {
    const { companies, summary, rows } = await loadMarketData();
    const data = groupByTicker(rows);

    renderHeroChart(data);
    renderCards(data, summary);
    renderMainChart(data, 'IAM');
    renderTable(companies);
    initChips(data);

  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
  }
}

init();