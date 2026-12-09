// Comparación de 2 a 4 empresas (Phase 6.4). Datos: contrato API v1 (js/api.js:
// companies, summary, prices y metrics); presentación: js/common.js.
//
// Phase 4: la vista por defecto muestra la rentabilidad acumulada de precio de cada fecha
// (metrics.series.cumulative_price_return_pct), calculada en el backend desde el primer
// cierre: todas las empresas parten de 0 % aunque coticen a precios muy distintos.
// Aquí solo se alinean series por fecha, se formatean valores servidos y se comparan entre
// sí (mayor, menor, empates); no se calcula ninguna cifra financiera.
const DEFAULT_PAIR = ['IAM', 'ATW'];
const MIN_SELECTED = 2;
const MAX_SELECTED = 4;

const { fmtPct, fmtMAD, fmtNumber, fmtDate, signClass, escapeHTML } = CasaUI;

// Distinción entre líneas además del color (los colores de empresa no cambian): cada
// posición tiene su forma, la misma en la leyenda HTML y en el tooltip.
const POINT_STYLES = ['circle', 'rect', 'triangle', 'rectRot'];

const TREND_LABELS = { alcista: 'Alcista', bajista: 'Bajista', mixta: 'Mixta',
                       insufficient_data: 'Datos insuficientes' };
const UNAVAILABLE_LABELS = {
  insufficient_observations: 'Observaciones insuficientes',
  period_under_one_year: 'No se anualiza (periodo < 1 año)',
  data_gaps: 'No se anualiza (faltan sesiones)',
  calendar_not_covered: 'Calendario bursátil no disponible',
};

const joinList = items => (items.length > 1
  ? items.slice(0, -1).join(', ') + ' y ' + items[items.length - 1] : (items[0] || ''));

const VIEWS = {
  return: {
    hint: 'Rentabilidad acumulada de precio desde el primer cierre de 2024: todas las empresas ' +
          'parten de 0 %, aunque coticen a precios muy distintos.',
    describe: tickers => `Rentabilidad acumulada de precio de ${joinList(tickers)} en 2024, ` +
                         'desde el primer cierre (%)',
    series: company => ({ dates: company.metrics.series.dates,
                          values: company.metrics.series.cumulative_price_return_pct }),
    tick: v => fmtNumber(v, 0) + '%',
    value: v => fmtPct(v),
  },
  price: {
    hint: 'Precio de cierre en MAD. Con precios de niveles muy distintos, las empresas de ' +
          'menor precio aparecen casi planas: usa la vista de rentabilidad para compararlas.',
    describe: tickers => `Precio de cierre diario de ${joinList(tickers)} en 2024 (MAD)`,
    series: company => ({ dates: company.rows.map(r => r.date), values: company.rows.map(r => r.close) }),
    tick: v => fmtNumber(v, 0) + ' MAD',
    value: v => fmtMAD(v),
  },
};

let chart = null;
let bars = [];
let view = 'return';
let requestId = 0;
let current = null;        // última comparación cargada: lista de { ticker, info, rows, metrics }
let companiesList = [];
let companiesByTicker = {};
let summary = null;        // medianas de todas las empresas (null si no se pudo cargar)
let selected = [];         // tickers elegidos, en el orden de la lista de empresas
const cache = new Map();   // ticker → promesa de { ticker, rows, metrics } (una descarga por empresa)

function loadCompany(ticker) {
  if (!cache.has(ticker)) {
    const request = Promise.all([CasaAPI.getPrices(ticker), CasaAPI.getMetrics(ticker)])
      .then(([prices, metrics]) => ({ ticker, rows: prices.rows, metrics }));
    request.catch(() => cache.delete(ticker));  // un fallo no queda guardado
    cache.set(ticker, request);
  }
  return cache.get(ticker);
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

const isMissing = v => v === null || v === undefined;

// ── Estados ──
function showNotice(message) { CasaUI.showNotice('pageNotice', message); }
function hideNotice() { CasaUI.hideNotice('pageNotice'); }

function destroyCharts() {
  if (chart) { chart.destroy(); chart = null; }
  bars.forEach(b => b.destroy());
  bars = [];
}

function columnCount() {
  return selected.length + 1 + (summary ? 1 : 0);
}

function renderLoading() {
  document.getElementById('compareBody').innerHTML =
    `<tr><td colspan="${columnCount()}" class="loading-row">${CasaUI.MESSAGES.loading}</td></tr>`;
}

function renderLoadError() {
  destroyCharts();
  current = null;
  renderLegend([]);
  // Texto fijo, sin datos externos: seguro como HTML.
  document.getElementById('compareBody').innerHTML =
    `<tr><td colspan="${columnCount()}" class="error-row">${CasaUI.MESSAGES.loadError}</td></tr>`;
  document.getElementById('summaryList').innerHTML = `<li>${CasaUI.MESSAGES.unavailable}</li>`;
}

// ── Selección (D1): chips de todas las empresas, de 2 a 4 elegidas ──
function renderChips(focusTicker = null) {
  const full = selected.length >= MAX_SELECTED;
  const box = document.getElementById('companyChips');
  box.innerHTML = companiesList.map(c => {
    const t = escapeHTML(c.ticker);
    const on = selected.includes(c.ticker);
    const off = !on && full;
    return `<button type="button" class="chip${on ? ' active' : ''}" data-ticker="${t}" ` +
           `aria-pressed="${on}"${off ? ' disabled' : ''} title="${escapeHTML(c.name)}">${t}</button>`;
  }).join('');
  if (focusTicker) {  // el teclado conserva el foco tras redibujar los botones
    const btn = box.querySelector(`[data-ticker="${focusTicker}"]`);
    if (btn) btn.focus();
  }
  updateSelectionHint();
}

function updateSelectionHint(extra = '') {
  const n = selected.length;
  document.getElementById('selectionHint').textContent =
    `${n} de ${MAX_SELECTED} empresas seleccionadas (mínimo ${MIN_SELECTED}).` + (extra ? ' ' + extra : '');
}

function orderLikeList(tickers) {
  return companiesList.map(c => c.ticker).filter(t => tickers.includes(t));
}

function updateUrl() {
  history.replaceState(null, '', `?tickers=${selected.map(encodeURIComponent).join(',')}`);
}

function toggleCompany(ticker) {
  if (!companiesByTicker[ticker]) return Promise.resolve();
  if (selected.includes(ticker)) {
    if (selected.length <= MIN_SELECTED) {
      updateSelectionHint(`Se necesitan al menos ${MIN_SELECTED} empresas.`);
      return Promise.resolve();
    }
    selected = selected.filter(t => t !== ticker);
  } else {
    if (selected.length >= MAX_SELECTED) {
      updateSelectionHint(`Máximo ${MAX_SELECTED} empresas.`);
      return Promise.resolve();
    }
    selected = orderLikeList(selected.concat(ticker));
  }
  hideNotice();
  renderChips(ticker);
  updateUrl();
  return renderComparison();
}

// Selección completa (URL o pruebas): se ignoran duplicados y empresas desconocidas.
function setSelection(tickers) {
  selected = orderLikeList(tickers.filter(t => companiesByTicker[t]));
  renderChips();
  return renderComparison();
}

// ?tickers=IAM,ATW → selección válida y, si hace falta, un aviso de lo que se ignoró.
function selectionFromUrl() {
  const raw = new URLSearchParams(window.location.search).get('tickers');
  const tickers = companiesList.map(c => c.ticker);
  const fallback = DEFAULT_PAIR.every(t => tickers.includes(t)) ? DEFAULT_PAIR : tickers.slice(0, MIN_SELECTED);
  if (raw === null) return { tickers: fallback, notice: '' };
  const asked = [...new Set(raw.split(',').map(t => t.trim().toUpperCase()).filter(Boolean))];
  const unknown = asked.filter(t => !companiesByTicker[t]);
  let valid = asked.filter(t => companiesByTicker[t]);
  const notes = [];
  if (unknown.length) {
    notes.push(`Empresas no encontradas: ${unknown.slice(0, MAX_SELECTED).map(t => `«${t.slice(0, 20)}»`).join(', ')}.`);
  }
  if (valid.length > MAX_SELECTED) {
    notes.push(`Se muestran las ${MAX_SELECTED} primeras: el máximo es ${MAX_SELECTED}.`);
    valid = valid.slice(0, MAX_SELECTED);
  }
  if (valid.length < MIN_SELECTED) {
    notes.push(`Se necesitan al menos ${MIN_SELECTED} empresas: se muestra la comparación por defecto.`);
    valid = fallback;
  }
  return { tickers: valid, notice: notes.join(' ') };
}

// ── Tabla (D4: columna de mediana de todas las empresas, neutra) ──
function cell(text, cls = '', sub = '', title = '') {
  const attrs = (cls ? ` class="${cls}"` : '') + (title ? ` title="${escapeHTML(title)}"` : '');
  const subHTML = sub ? `<span class="cell-sub">${escapeHTML(sub)}</span>` : '';
  return `<td${attrs}>${escapeHTML(text)}${subHTML}</td>`;
}

const negClass = v => (!isMissing(v) && v < 0 ? 'roi-negative' : '');
const dateRange = (a, b) => (a && b ? `${fmtDate(a)} → ${fmtDate(b)}` : '');

const ROWS = [
  { group: 'Rentabilidad' },
  { label: 'Rentabilidad (precio) 2024', median: 'median_price_return_pct', medianFmt: v => fmtPct(v),
    cell: m => cell(fmtPct(m.price_return_pct), signClass(m.price_return_pct)) },
  { label: 'Rentabilidad anualizada',
    cell: m => (isMissing(m.annualized_return_pct)
      ? cell('—', 'cell-muted', UNAVAILABLE_LABELS[(m.unavailable || {}).annualized_return_pct] || '')
      : cell(fmtPct(m.annualized_return_pct), signClass(m.annualized_return_pct))) },
  { label: 'Precio inicial', cell: m => cell(fmtMAD(m.first_close)) },
  { label: 'Precio final', cell: m => cell(fmtMAD(m.last_close)) },
  { label: 'Cierre más alto', cell: m => cell(fmtMAD(m.highest_close)) },
  { label: 'Cierre más bajo', cell: m => cell(fmtMAD(m.lowest_close)) },
  { group: 'Riesgo' },
  { label: 'Volatilidad anualizada', median: 'median_volatility_annualized_pct', medianFmt: v => fmtPct(v, 2, false),
    cell: m => cell(fmtPct(m.volatility_annualized_pct, 2, false)) },
  { label: 'Máx. drawdown', median: 'median_max_drawdown_pct', medianFmt: v => fmtPct(v, 2, false),
    cell: m => cell(fmtPct(m.max_drawdown_pct, 2, false), negClass(m.max_drawdown_pct),
                    dateRange(m.max_drawdown_peak_date, m.max_drawdown_trough_date)) },
  { label: 'Drawdown actual',
    cell: m => cell(fmtPct(m.current_drawdown_pct, 2, false), negClass(m.current_drawdown_pct)) },
  { group: 'Sesiones' },
  { label: 'Mejor día', cell: m => cell(fmtPct(m.best_day_return_pct), signClass(m.best_day_return_pct),
                                        m.best_day_date ? fmtDate(m.best_day_date) : '') },
  { label: 'Peor día', cell: m => cell(fmtPct(m.worst_day_return_pct), signClass(m.worst_day_return_pct),
                                       m.worst_day_date ? fmtDate(m.worst_day_date) : '') },
  { label: 'Sesiones al alza', cell: m => cell(fmtPct(m.positive_days_pct, 2, false), '',
                                               isMissing(m.daily_returns) ? '' : `de ${m.daily_returns}`) },
  { group: 'Tendencia' },
  { label: 'Tendencia (SMA 50/200)',
    cell: m => cell(TREND_LABELS[m.trend_state.state] || m.trend_state.state,
                    'trend-' + m.trend_state.state, 'Estado actual', m.trend_state.rule) },
];

function renderTable(companies) {
  const medianHead = summary
    ? `<th scope="col" class="median-col">Mediana (${summary.company_count} empresas)</th>` : '';
  document.getElementById('compareHead').innerHTML =
    `<tr><th scope="col">Métrica</th>` +
    companies.map(c => `<th scope="col" title="${escapeHTML(c.info.name)}">${escapeHTML(c.ticker)}</th>`).join('') +
    `${medianHead}</tr>`;
  document.getElementById('compareBody').innerHTML = ROWS.map(row => {
    if (row.group) {
      return `<tr class="group-row"><th scope="rowgroup" colspan="${columnCount()}"><span>${row.group}</span></th></tr>`;
    }
    const median = !summary ? ''
      : row.median && !isMissing(summary[row.median])
        ? `<td class="median-col">${row.medianFmt(summary[row.median])}</td>`
        : '<td class="median-col">—</td>';
    return `<tr><th scope="row">${row.label}</th>${companies.map(c => row.cell(c.metrics)).join('')}${median}</tr>`;
  }).join('');
}

// ── Gráfico principal: hasta 4 líneas con su color y su forma ──
function renderLegend(companies) {
  for (let i = 0; i < MAX_SELECTED; i++) {
    const company = companies[i];
    document.getElementById(`legendItem${i}`).hidden = !company;
    document.getElementById(`legendLabel${i}`).textContent =
      company ? `${company.ticker} · ${company.info.name}` : '';
  }
}

function renderChart() {
  if (!current) return;
  const cfg = VIEWS[view];
  const companies = current;
  const { labels, data } = alignByDate(companies.map(cfg.series));

  if (chart) { chart.destroy(); chart = null; }
  const ctx = document.getElementById('compareChart').getContext('2d');
  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: labels.map(d => fmtDate(d).slice(0, 5)),  // DD/MM (D6)
      datasets: companies.map((company, i) => ({
        label: company.ticker,
        companyName: company.info.name,
        data: data[i],
        borderColor: CasaUI.colorFor(company.ticker),
        backgroundColor: CasaUI.colorFor(company.ticker),
        borderWidth: 2,
        fill: false,
        tension: 0,
        pointRadius: 0,
        pointHoverRadius: 6,
        pointStyle: POINT_STYLES[i],
        spanGaps: false,
      })),
    },
    options: CasaUI.chartOptions({
      plugins: {
        legend: { display: false },  // leyenda HTML (#compareLegend), con nombre y forma
        tooltip: CasaUI.tooltip(null, {
          usePointStyle: true,
          callbacks: {
            title: items => (items.length ? fmtDate(labels[items[0].dataIndex]) : ''),
            label: item => `  ${item.dataset.label}` +
              (item.dataset.companyName ? ` · ${item.dataset.companyName}` : '') +
              `: ${cfg.value(item.parsed.y)}`,
          },
        }),
      },
      scales: CasaUI.axes(cfg.tick),
    }),
  });
  // La leyenda HTML usa el mismo color que cada línea.
  companies.forEach((company, i) => {
    document.getElementById(`legendDot${i}`).style.background = CasaUI.colorFor(company.ticker);
  });
  renderLegend(companies);
  CasaUI.describeChart('compareChart', cfg.describe(companies.map(c => c.ticker)));
  document.getElementById('chartHint').textContent = cfg.hint;
}

// ── Barras (D2): rentabilidad, volatilidad y máximo drawdown ──
const BAR_METRICS = [
  { canvas: 'barReturn', field: 'price_return_pct', title: 'Rentabilidad de precio 2024', fmt: v => fmtPct(v) },
  { canvas: 'barVolatility', field: 'volatility_annualized_pct', title: 'Volatilidad anualizada',
    fmt: v => fmtPct(v, 2, false) },
  { canvas: 'barDrawdown', field: 'max_drawdown_pct', title: 'Máximo drawdown', fmt: v => fmtPct(v, 2, false) },
];

function renderBars() {
  bars.forEach(b => b.destroy());
  bars = [];
  if (!current) return;
  const companies = current;
  const theme = CasaUI.CHART_THEME;
  BAR_METRICS.forEach(metric => {
    const values = companies.map(c => c.metrics[metric.field]);
    const colors = companies.map(c => CasaUI.colorFor(c.ticker));
    const ctx = document.getElementById(metric.canvas).getContext('2d');
    bars.push(new Chart(ctx, {
      type: 'bar',
      data: {
        labels: companies.map(c => c.ticker),
        datasets: [{ label: metric.title, data: values, backgroundColor: colors, borderColor: colors,
                     borderWidth: 0, borderRadius: 3, barThickness: 14 }],
      },
      options: CasaUI.chartOptions({
        indexAxis: 'y',
        interaction: { mode: 'nearest', intersect: true },
        plugins: {
          legend: { display: false },
          tooltip: CasaUI.tooltip(item =>
            `  ${companies[item.dataIndex].ticker} · ${companies[item.dataIndex].info.name}: ` +
            metric.fmt(item.parsed.x)),
        },
        scales: {
          x: { grid: { color: theme.gridY }, ticks: { color: theme.tick, callback: v => fmtNumber(v, 0) + '%' } },
          y: { grid: { display: false }, ticks: { color: theme.tickStrong } },
        },
      }),
    }));
    CasaUI.describeChart(metric.canvas, `${metric.title} 2024: ` +
      companies.map((c, i) => `${c.ticker} ${metric.fmt(values[i])}`).join(', '));
  });
}

// ── Resumen de la selección (D5) ──
// Mayor / menor entre los valores servidos; los empates nombran a TODAS las empresas.
function extreme(companies, field, isBefore) {
  const valid = companies.filter(c => !isMissing(c.metrics[field]));
  if (!valid.length) return null;
  let top = valid[0].metrics[field];
  valid.forEach(c => { if (isBefore(c.metrics[field], top)) top = c.metrics[field]; });
  const tickers = valid.filter(c => c.metrics[field] === top).map(c => c.ticker);
  return { value: top, tickers, allEqual: tickers.length === companies.length };
}

const higher = (a, b) => a > b;
const lower = (a, b) => a < b;
// Drawdown (Phase 6.3, D1): se compara la PROFUNDIDAD. Más negativo = más profundo
// (|a| > |b| ⇔ a < b, porque los dos son ≤ 0); nunca el orden numérico con signo como "mayor".
const deeper = (a, b) => a < b;
const shallower = (a, b) => a > b;

function phrase(intro, group, fmt) {
  const names = joinList(group.tickers);
  return group.tickers.length > 1
    ? `${intro}, empatadas: ${names} (${fmt(group.value)}).`
    : `${intro}: ${names} (${fmt(group.value)}).`;
}

function buildSummary(companies) {
  const out = [];
  const n = companies.length;
  const pairs = [
    ['price_return_pct', 'la misma rentabilidad de precio', v => fmtPct(v),
     ['Mayor rentabilidad de precio', higher], ['Menor rentabilidad de precio', lower]],
    ['volatility_annualized_pct', 'la misma volatilidad anualizada', v => fmtPct(v, 2, false),
     ['Mayor volatilidad anualizada', higher], ['Menor volatilidad anualizada', lower]],
    ['max_drawdown_pct', 'la misma profundidad de máximo drawdown', v => fmtPct(v, 2, false),
     ['Caída máxima más profunda', deeper], ['Caída máxima menos profunda', shallower]],
  ];
  pairs.forEach(([field, sameText, fmt, [topIntro, topRule], [bottomIntro, bottomRule]]) => {
    const top = extreme(companies, field, topRule);
    if (!top) return;
    if (top.allEqual) {
      out.push(`Las ${n} empresas seleccionadas tienen ${sameText} (${fmt(top.value)}).`);
      return;
    }
    out.push(phrase(topIntro, top, fmt));
    out.push(phrase(bottomIntro, extreme(companies, field, bottomRule), fmt));
  });
  return out;
}

function renderSummary(companies) {
  const items = buildSummary(companies);
  document.getElementById('summaryList').innerHTML = items.length
    ? items.map(text => `<li>${escapeHTML(text)}</li>`).join('')
    : `<li>${CasaUI.MESSAGES.unavailable}</li>`;
}

// ── Vista ──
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

// ── Comparación ──
async function renderComparison() {
  const tickers = selected.slice();
  if (tickers.length < MIN_SELECTED) {
    showNotice(`Selecciona al menos ${MIN_SELECTED} empresas.`);
    return;
  }
  const id = ++requestId;
  renderLoading();

  let loaded;
  try {
    loaded = await Promise.all(tickers.map(loadCompany));
  } catch (err) {
    if (id !== requestId) return;  // una selección más reciente ya está en curso
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  if (id !== requestId) return;    // respuesta antigua: no sobrescribe la selección actual

  current = loaded.map(c => ({ ...c, info: companiesByTicker[c.ticker] }));
  renderTable(current);
  renderChart();
  renderBars();
  renderSummary(current);
}

async function init() {
  try {
    // El resumen solo aporta la columna de medianas: si falla, la página sigue sin ella.
    [companiesList, summary] = await Promise.all([CasaAPI.getCompanies(),
                                                  CasaAPI.getSummary().catch(() => null)]);
  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  companiesByTicker = Object.fromEntries(companiesList.map(c => [c.ticker, c]));
  const { tickers, notice } = selectionFromUrl();
  selected = orderLikeList(tickers);
  renderChips();
  updateViewButtons();
  if (notice) showNotice(notice);

  document.getElementById('companyChips').addEventListener('click', event => {
    const btn = event.target && event.target.closest ? event.target.closest('button[data-ticker]') : null;
    if (btn && !btn.disabled) toggleCompany(btn.dataset.ticker);
  });
  document.getElementById('viewReturn').addEventListener('click', () => setView('return'));
  document.getElementById('viewPrice').addEventListener('click', () => setView('price'));
  return renderComparison();
}

init();
