// Página Mercado. Datos: contrato API v1 (js/api.js); presentación: js/common.js.

// Carga el contrato API v1 (js/api.js). Los precios se adaptan a la forma de fila que
// usan los gráficos: { ticker, fecha, cierre, ... }. Las cifras financieras (rentabilidad,
// mediana, mejor empresa) llegan calculadas del backend: aquí solo se muestran.
async function loadMarketData() {
  const [meta, companies, summary] = await Promise.all(
    [CasaAPI.getMeta(), CasaAPI.getCompanies(), CasaAPI.getSummary()]);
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
  return { meta, companies, summary, rows };
}

const { fmtPct, fmtMAD, fmtNumber, escapeHTML } = CasaUI;

function groupByTicker(data) {
  return data.reduce((acc, row) => {
    if (!acc[row.ticker]) acc[row.ticker] = [];
    acc[row.ticker].push(row);
    return acc;
  }, {});
}

// format: cómo se muestra cada valor intermedio y el final (formato numérico español).
function animateCount(el, target, format = v => fmtNumber(v, 0)) {
  if (CasaUI.prefersReducedMotion()) {  // sin animación si el usuario la reduce
    el.textContent = format(target);
    return;
  }
  const duration = 1200;
  const start    = performance.now();
  const from     = 0;
  function step(now) {
    const progress = Math.min((now - start) / duration, 1);
    const ease     = 1 - Math.pow(1 - progress, 3);
    const val      = progress < 1 ? from + (target - from) * ease : target;
    el.textContent = format(val);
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
  const color  = CasaUI.colorFor(ticker);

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
        tension: 0,
        pointRadius: 0,
        pointHoverRadius: 5,
        pointHoverBackgroundColor: color,
      }]
    },
    options: CasaUI.chartOptions({
      plugins: {
        legend: { display: false },
        tooltip: CasaUI.tooltip(ctx => `  ${fmtMAD(ctx.parsed.y)}`),
      },
      scales: CasaUI.axes(v => fmtNumber(v, 0) + ' MAD'),
    })
  });
  CasaUI.describeChart('mainChart', `Precio de cierre diario de ${ticker} en 2024 (MAD)`);
}

// Gráfico decorativo de la portada: la empresa por defecto, en color neutro (D1: la portada
// no lleva colores de empresa). Un texto indica qué empresa y qué periodo se muestran.
function renderHeroChart(data, ticker, company, meta) {
  const rows   = data[ticker];
  const labels = rows.map(r => r.fecha.slice(5));
  const values = rows.map(r => r.cierre);
  const color  = CasaUI.CHART_THEME.heroLine;

  const ctx = document.getElementById('heroMiniChart').getContext('2d');

  const gradient = ctx.createLinearGradient(0, 0, 0, 240);
  gradient.addColorStop(0, color + '40');
  gradient.addColorStop(1, 'transparent');

  heroChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        data: values,
        borderColor: color,
        borderWidth: 1.5,
        backgroundColor: gradient,
        fill: true,
        tension: 0,
        pointRadius: 0,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: CasaUI.prefersReducedMotion() ? false : undefined,
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: {
        x: { display: false },
        y: { display: false }
      }
    }
  });
  CasaUI.describeChart('heroMiniChart', `Evolución del precio de cierre de ${ticker} en 2024`);
  const range = meta.date_range;
  document.getElementById('heroChartCaption').textContent =
    `${ticker} · ${company ? company.name : ticker} · ` +
    `${CasaUI.fmtDate(range.start)} – ${CasaUI.fmtDate(range.end)}`;
}

function renderTable(companies) {
  const tbody = document.getElementById('stocksTableBody');
  tbody.innerHTML = '';

  companies.forEach((c, i) => {
    const roi      = c.price_return_pct;  // rentabilidad de precio calculada en el backend
    const roiClass = CasaUI.signClass(roi);  // 0 y ausencia: neutro

    tbody.innerHTML += `
      <tr>
        <td class="num cell-dim">${i + 1}</td>
        <td><strong>${escapeHTML(c.name)}</strong></td>
        <td><span class="ticker-badge">${escapeHTML(c.ticker)}</span></td>
        <td><span class="sector-tag">${escapeHTML(c.sector || '—')}</span></td>
        <td class="num">${fmtMAD(c.first_close)}</td>
        <td class="num">${fmtMAD(c.last_close)}</td>
        <td class="${roiClass}">${fmtPct(roi)}</td>
        <td><a href="stock.html?ticker=${encodeURIComponent(c.ticker)}" class="btn-detail">Ver →</a></td>
      </tr>
    `;
  });
}

function renderCards(data, summary, meta) {
  // Total filas (recuento de registros, no es un cálculo financiero)
  const total = Object.values(data).reduce((s, r) => s + r.length, 0);
  const totalEl = document.getElementById('totalRows');
  animateCount(totalEl, total);

  const best = summary.best_performer;
  document.getElementById('bestStock').textContent  = best.ticker;
  const bestEl = document.getElementById('bestReturn');
  bestEl.textContent = `${fmtPct(best.price_return_pct, 1)} rentabilidad (precio) 2024`;
  bestEl.className   = 'card-sub ' + CasaUI.signClass(best.price_return_pct);  // color según el signo

  // Rentabilidad mediana de las empresas (definición en docs/METHODOLOGY.md)
  const median   = summary.median_price_return_pct;
  const medianEl = document.getElementById('medianReturn');
  medianEl.title = summary.definition;
  medianEl.className = 'card-value ' + CasaUI.signClass(median);  // color según el signo, 0 neutro
  animateCount(medianEl, median, v => fmtPct(v));

  animateCount(document.getElementById('companyCount'), summary.company_count);

  // Periodo real de los datos simulados (meta.json), nunca la fecha de hoy.
  const range = meta.date_range;
  document.getElementById('dataPeriod').textContent =
    `Periodo de datos simulados: ${CasaUI.fmtDate(range.start)} – ${CasaUI.fmtDate(range.end)}`;
}


// Botones de empresa generados desde la API (antes estaban fijos en el HTML).
function renderChips(companies, active) {
  document.getElementById('chartChips').innerHTML = CasaUI.chipsHTML(companies, active);
}

function selectChip(companies, data, ticker) {
  if (!data[ticker]) return;
  renderChips(companies, ticker);
  renderMainChart(data, ticker);
}

function initChips(companies, data) {
  document.getElementById('chartChips').addEventListener('click', event => {
    const btn = event.target && event.target.closest ? event.target.closest('.chip') : null;
    if (btn) selectChip(companies, data, btn.dataset.ticker);
  });
}


// Estado de error completo (Phase 4): aviso visible, tarjetas y gráficos vacíos, tabla con mensaje.
function renderLoadError() {
  CasaUI.showNotice('pageNotice', CasaUI.MESSAGES.loadError);
  ['companyCount', 'bestStock', 'medianReturn', 'totalRows', 'dataPeriod'].forEach(id => {
    document.getElementById(id).textContent = '—';
  });
  document.getElementById('bestReturn').textContent = 'Datos no disponibles';
  document.getElementById('chartChips').innerHTML = '';
  if (mainChartInstance) { mainChartInstance.destroy(); mainChartInstance = null; }
  if (heroChartInstance) { heroChartInstance.destroy(); heroChartInstance = null; }
  // Texto fijo, sin datos externos: seguro como HTML.
  document.getElementById('stocksTableBody').innerHTML =
    `<tr><td colspan="8" class="error-row">${CasaUI.MESSAGES.loadError}</td></tr>`;
}

async function init() {
  try {
    const { meta, companies, summary, rows } = await loadMarketData();
    const data = groupByTicker(rows);
    const initial = CasaUI.defaultTicker(companies);  // IAM si existe; si no, la primera empresa

    renderHeroChart(data, initial, companies.find(c => c.ticker === initial), meta);
    renderCards(data, summary, meta);
    renderChips(companies, initial);
    renderMainChart(data, initial);
    renderTable(companies);
    initChips(companies, data);

  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
  }
}

init();