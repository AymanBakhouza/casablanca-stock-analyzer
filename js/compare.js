// Comparación de dos empresas. Datos: contrato API v1 (js/api.js); presentación: js/common.js.
//
// Phase 4: la vista por defecto muestra la rentabilidad acumulada de precio de cada fecha
// (metrics.series.cumulative_price_return_pct), calculada en el backend desde el primer
// cierre: las dos empresas parten de 0 % aunque coticen a precios muy distintos.
// Aquí solo se alinean las series por fecha y se muestran; no se calcula nada.
const DEFAULT_PAIR = ['IAM', 'ATW'];

const VIEWS = {
  return: {
    hint: 'Rentabilidad acumulada de precio desde el primer cierre de 2024: ambas empresas ' +
          'parten de 0 %, aunque coticen a precios muy distintos.',
    describe: (a, b) => `Rentabilidad acumulada de precio de ${a} y ${b} en 2024, ` +
                        'desde el primer cierre (%)',
    series: company => ({ dates: company.metrics.series.dates,
                          values: company.metrics.series.cumulative_price_return_pct }),
    tick: v => CasaUI.fmtNumber(v, 0) + '%',
    label: (name, v) => `  ${name}: ${CasaUI.fmtPct(v)}`,
  },
  price: {
    hint: 'Precio de cierre en MAD. Con precios de niveles muy distintos, la empresa de ' +
          'menor precio aparece casi plana: usa la vista de rentabilidad para compararlas.',
    describe: (a, b) => `Precio de cierre diario de ${a} y ${b} en 2024 (MAD)`,
    series: company => ({ dates: company.rows.map(r => r.date), values: company.rows.map(r => r.close) }),
    tick: v => CasaUI.fmtNumber(v, 0) + ' MAD',
    label: (name, v) => `  ${name}: ${CasaUI.fmtMAD(v)}`,
  },
};

let chart = null;
let view = 'return';
let requestId = 0;
let current = null;        // última comparación cargada: { c1, c2, a, b }
let companiesList = [];

async function loadCompany(ticker) {
  const [prices, metrics] = await Promise.all([CasaAPI.getPrices(ticker), CasaAPI.getMetrics(ticker)]);
  return { ticker, rows: prices.rows, metrics };
}

async function loadData(t1, t2) {
  const [companies, a, b] = await Promise.all([CasaAPI.getCompanies(), loadCompany(t1), loadCompany(t2)]);
  const byTicker = Object.fromEntries(companies.map(c => [c.ticker, c]));
  return { c1: byTicker[t1], c2: byTicker[t2], a, b };
}

// Une las series por FECHA (no por posición): una fecha que falta en una empresa queda
// como hueco (null) en esa serie, sin desplazar el resto.
function alignByDate(seriesList) {
  const labels = [...new Set(seriesList.flatMap(s => s.dates))].sort();
  const data = seriesList.map(s => {
    const byDate = new Map(s.dates.map((d, i) => [d, s.values[i]]));
    return labels.map(d => (byDate.has(d) ? byDate.get(d) : null));
  });
  return { labels, data };
}

// ── Estados ──
function showNotice(message) { CasaUI.showNotice('pageNotice', message); }
function hideNotice() { CasaUI.hideNotice('pageNotice'); }

function destroyChart() {
  if (chart) { chart.destroy(); chart = null; }
}

function renderLoading() {
  document.getElementById('compareBody').innerHTML =
    `<tr><td colspan="3" class="loading-row">${CasaUI.MESSAGES.loading}</td></tr>`;
}

function renderLoadError() {
  destroyChart();
  current = null;
  // Texto fijo, sin datos externos: seguro como HTML.
  document.getElementById('compareBody').innerHTML =
    `<tr><td colspan="3" class="error-row">${CasaUI.MESSAGES.loadError}</td></tr>`;
}

// ── Tabla ──
function returnCell(value) {
  return `<td class="${CasaUI.signClass(value)}">${CasaUI.fmtPct(value)}</td>`;
}

function renderTable({ c1, c2 }) {
  document.getElementById('h1').textContent = c1.ticker;
  document.getElementById('h2').textContent = c2.ticker;
  document.getElementById('compareBody').innerHTML = `
    <tr><td>Rentabilidad (precio) 2024</td>${returnCell(c1.price_return_pct)}${returnCell(c2.price_return_pct)}</tr>
    <tr><td>Precio Inicial</td><td>${CasaUI.fmtMAD(c1.first_close)}</td><td>${CasaUI.fmtMAD(c2.first_close)}</td></tr>
    <tr><td>Precio Final</td><td>${CasaUI.fmtMAD(c1.last_close)}</td><td>${CasaUI.fmtMAD(c2.last_close)}</td></tr>
  `;
}

// ── Gráfico ──
function renderChart() {
  if (!current) return;
  const cfg = VIEWS[view];
  const { a, b } = current;
  const { labels, data } = alignByDate([cfg.series(a), cfg.series(b)]);

  destroyChart();
  const ctx = document.getElementById('compareChart').getContext('2d');
  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels.map(d => d.slice(5)),  // MM-DD
      datasets: [a, b].map((company, i) => ({
        label: company.ticker,
        data: data[i],
        borderColor: CasaUI.colorFor(company.ticker),
        backgroundColor: CasaUI.colorFor(company.ticker),
        borderWidth: 2,
        fill: false,
        tension: 0,
        pointRadius: 0,
        pointHoverRadius: 5,
        spanGaps: false,
      })),
    },
    options: CasaUI.chartOptions({
      plugins: {
        legend: { display: true, labels: { color: CasaUI.CHART_THEME.tickStrong, boxHeight: 2 } },
        tooltip: CasaUI.tooltip(item => cfg.label(item.dataset.label, item.parsed.y)),
      },
      scales: CasaUI.axes(cfg.tick),
    }),
  });
  CasaUI.describeChart('compareChart', cfg.describe(a.ticker, b.ticker));
  document.getElementById('chartHint').textContent = cfg.hint;
}

function updateViewButtons() {
  for (const [id, name] of [['viewReturn', 'return'], ['viewPrice', 'price']]) {
    const btn = document.getElementById(id);
    btn.classList.toggle('active', name === view);
    btn.setAttribute('aria-pressed', String(name === view));
  }
}

function setView(next) {
  if (!VIEWS[next]) return;
  view = next;
  updateViewButtons();
  renderChart();
}

// ── Selección ──
// Cada lista desactiva la empresa elegida en la otra: no se puede comparar una empresa consigo misma.
function syncSelects(t1, t2) {
  CasaUI.fillTickerSelect(document.getElementById('ticker1'), companiesList, { selected: t1, disabled: t2 });
  CasaUI.fillTickerSelect(document.getElementById('ticker2'), companiesList, { selected: t2, disabled: t1 });
}

async function renderComparison() {
  const t1 = document.getElementById('ticker1').value;
  const t2 = document.getElementById('ticker2').value;
  if (t1 && t1 === t2) {
    showNotice('Selecciona dos empresas distintas.');
    return;
  }
  hideNotice();
  const id = ++requestId;
  renderLoading();

  let data;
  try {
    data = await loadData(t1, t2);
    if (!data.c1 || !data.c2) throw new Error('Empresa no disponible');
  } catch (err) {
    if (id !== requestId) return;  // una selección más reciente ya está en curso
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  if (id !== requestId) return;    // respuesta antigua: no sobrescribe la selección actual

  current = data;
  renderTable(data);
  renderChart();
}

function onSelectChange() {
  syncSelects(document.getElementById('ticker1').value, document.getElementById('ticker2').value);
  return renderComparison();
}

async function init() {
  try {
    companiesList = await CasaAPI.getCompanies();
  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  const tickers = companiesList.map(c => c.ticker);
  const [t1, t2] = DEFAULT_PAIR.every(t => tickers.includes(t)) ? DEFAULT_PAIR : tickers.slice(0, 2);
  syncSelects(t1, t2);
  updateViewButtons();

  document.getElementById('ticker1').addEventListener('change', onSelectChange);
  document.getElementById('ticker2').addEventListener('change', onSelectChange);
  document.getElementById('viewReturn').addEventListener('click', () => setView('return'));
  document.getElementById('viewPrice').addEventListener('click', () => setView('price'));
  return renderComparison();
}

init();
