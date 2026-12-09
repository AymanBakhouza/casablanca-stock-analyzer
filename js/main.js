// Página Mercado. Datos: contrato API v1 (js/api.js); presentación: js/common.js.
//
// Phase 6.5: todas las cifras llegan calculadas del backend (companies, summary y metrics de
// cada empresa). Aquí solo se formatean y se ordenan entre sí (mayor, menor, empates); no se
// calcula ninguna cifra financiera.
//
// Carga (D4): meta, companies y summary son imprescindibles; si fallan, la página muestra el
// estado de error completo. Las métricas de cada empresa y los precios del gráfico se cargan
// aparte: un fallo solo vacía su parte (columnas de riesgo o gráfico), nunca tarjetas ni tabla.

const { fmtPct, fmtMAD, fmtNumber, fmtDate, signClass, escapeHTML } = CasaUI;
const isMissing = v => v === null || v === undefined;

const UNAVAILABLE_LABELS = {
  insufficient_observations: 'Observaciones insuficientes',
  period_under_one_year: 'No se anualiza (periodo < 1 año)',
  data_gaps: 'Faltan sesiones',
  calendar_not_covered: 'Calendario bursátil no disponible',
};

const joinList = items => (items.length > 1
  ? items.slice(0, -1).join(', ') + ' y ' + items[items.length - 1] : (items[0] || ''));

let mainChartInstance = null;
let heroChartInstance = null;
let barsInstance = null;
let companiesList = [];
let metricsByTicker = null;        // ticker → métricas (null por empresa si falló); null: cargando
let activeTicker = null;
let chartRequest = 0;              // descarta respuestas de precios que llegan tarde
let sortState = { key: null, dir: null };
const priceCache = new Map();      // ticker → promesa de precios (un fallo se borra para reintentar)

// ── Carga ──

async function loadCore() {
  const [meta, companies, summary] = await Promise.all(
    [CasaAPI.getMeta(), CasaAPI.getCompanies(), CasaAPI.getSummary()]);
  return { meta, companies, summary };
}

function loadPrices(ticker) {
  if (!priceCache.has(ticker)) {
    const request = CasaAPI.getPrices(ticker);
    request.catch(() => priceCache.delete(ticker));
    priceCache.set(ticker, request);
  }
  return priceCache.get(ticker);
}

async function loadMetrics(companies) {
  const results = await Promise.all(companies.map(c =>
    CasaAPI.getMetrics(c.ticker).catch(err => {
      console.error(`Error cargando métricas de ${c.ticker}:`, err);
      return null;
    })));
  const out = {};
  companies.forEach((c, i) => { out[c.ticker] = results[i]; });
  return out;
}

// ── Tarjetas (D1) ──

// Mayor / menor rentabilidad de la lista servida; los empates nombran a TODAS las empresas.
function extreme(companies, isBefore) {
  const valid = companies.filter(c => !isMissing(c.price_return_pct));
  if (!valid.length) return null;
  let top = valid[0].price_return_pct;
  valid.forEach(c => { if (isBefore(c.price_return_pct, top)) top = c.price_return_pct; });
  return { value: top, tickers: valid.filter(c => c.price_return_pct === top).map(c => c.ticker) };
}

function renderPair(tickersId, valueId, group) {
  const tickersEl = document.getElementById(tickersId);
  const valueEl = document.getElementById(valueId);
  if (!group) {
    tickersEl.textContent = '—';
    valueEl.textContent = '—';
    valueEl.className = 'card-pair-value';
    return;
  }
  tickersEl.textContent = joinList(group.tickers) + (group.tickers.length > 1 ? ' (empate)' : '');
  valueEl.textContent = fmtPct(group.value);
  valueEl.className = 'card-pair-value ' + signClass(group.value);
}

function renderCards(companies, summary, meta) {
  const median = summary.median_price_return_pct;
  const medianEl = document.getElementById('medianReturn');
  medianEl.title = summary.definition || '';
  medianEl.className = 'card-value ' + signClass(median);  // color según el signo, 0 neutro
  animateCount(medianEl, median, v => fmtPct(v));

  renderPair('bestStock', 'bestReturn', extreme(companies, (a, b) => a > b));
  renderPair('worstStock', 'worstReturn', extreme(companies, (a, b) => a < b));

  // Volatilidad: sin signo ni color. Drawdown: rojo si hubo caída, como en Análisis y Comparar.
  document.getElementById('medianVolatility').textContent =
    fmtPct(summary.median_volatility_annualized_pct, 2, false);
  const dd = summary.median_max_drawdown_pct;
  const ddEl = document.getElementById('medianDrawdown');
  ddEl.textContent = fmtPct(dd, 2, false);
  ddEl.className = 'card-value' + (!isMissing(dd) && dd < 0 ? ' roi-negative' : '');

  document.getElementById('companyCount').textContent = `${summary.company_count} empresas`;
  // Periodo real de los datos simulados (meta.json), nunca la fecha de hoy.
  const range = meta.date_range;
  document.getElementById('dataPeriod').textContent =
    `Periodo de datos simulados: ${fmtDate(range.start)} – ${fmtDate(range.end)}`;
}

// format: cómo se muestra cada valor intermedio y el final (formato numérico español).
function animateCount(el, target, format = v => fmtNumber(v, 0)) {
  if (CasaUI.prefersReducedMotion() || isMissing(target)) {  // sin animación si el usuario la reduce
    el.textContent = format(target);
    return;
  }
  const duration = 1200;
  const start    = performance.now();
  function step(now) {
    const progress = Math.min((now - start) / duration, 1);
    const ease     = 1 - Math.pow(1 - progress, 3);
    el.textContent = format(progress < 1 ? target * ease : target);
    if (progress < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

// ── Barras de rentabilidad de todas las empresas (D2) ──

// De mayor a menor; los valores ausentes, al final. Los empates conservan el orden de la lista.
function byReturn(companies) {
  return companies.map((c, i) => ({ c, i })).sort((a, b) => {
    const va = a.c.price_return_pct, vb = b.c.price_return_pct;
    if (isMissing(va) !== isMissing(vb)) return isMissing(va) ? 1 : -1;
    if (!isMissing(va) && va !== vb) return va > vb ? -1 : 1;
    return a.i - b.i;
  }).map(x => x.c);
}

function renderReturnBars(companies) {
  if (barsInstance) barsInstance.destroy();
  const sorted = byReturn(companies);
  const values = sorted.map(c => (isMissing(c.price_return_pct) ? null : c.price_return_pct));
  const colors = sorted.map(c => CasaUI.colorFor(c.ticker));
  const theme = CasaUI.CHART_THEME;
  const ctx = document.getElementById('returnBars').getContext('2d');
  barsInstance = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: sorted.map(c => c.ticker),
      datasets: [{ label: 'Rentabilidad (precio) 2024', data: values, backgroundColor: colors,
                   borderColor: colors, borderWidth: 0, borderRadius: 3, barThickness: 16 }],
    },
    options: CasaUI.chartOptions({
      indexAxis: 'y',
      interaction: { mode: 'nearest', intersect: true },
      plugins: {
        legend: { display: false },
        tooltip: CasaUI.tooltip(item =>
          `  ${sorted[item.dataIndex].ticker} · ${sorted[item.dataIndex].name}: ${fmtPct(item.parsed.x)}`),
      },
      scales: {
        x: { grid: { color: theme.gridY }, ticks: { color: theme.tick, callback: v => fmtNumber(v, 0) + '%' } },
        y: { grid: { display: false }, ticks: { color: theme.tickStrong } },
      },
    }),
  });
  CasaUI.describeChart('returnBars', 'Rentabilidad de precio 2024, de mayor a menor: ' +
    sorted.map((c, i) => `${c.ticker} ${fmtPct(values[i])}`).join(', '));
}

// ── Gráfico de precio (D4, D5) ──

const shortDate = iso => fmtDate(iso).slice(0, 5);  // DD/MM

function renderMainChart(ticker, rows) {
  const labels = rows.map(r => shortDate(r.date));
  const dates  = rows.map(r => r.date);
  const values = rows.map(r => r.close);
  const color  = CasaUI.colorFor(ticker);

  const ctx = document.getElementById('mainChart').getContext('2d');
  if (mainChartInstance) mainChartInstance.destroy();

  const gradient = ctx.createLinearGradient(0, 0, 0, 350);
  gradient.addColorStop(0, color + '30');
  gradient.addColorStop(1, 'transparent');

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
        // extra va al nivel superior del tooltip: title y label juntos en callbacks.
        tooltip: CasaUI.tooltip(null, {
          callbacks: {
            title: items => (items.length ? fmtDate(dates[items[0].dataIndex]) : ''),
            label: item => `  ${fmtMAD(item.parsed.y)}`,
          },
        }),
      },
      scales: CasaUI.axes(v => fmtNumber(v, 0) + ' MAD'),
    })
  });
  CasaUI.describeChart('mainChart', `Precio de cierre diario de ${ticker} en 2024 (MAD)`);
}

// Gráfico decorativo de la portada: la empresa por defecto, en color neutro (D1 de 6.2: la
// portada no lleva colores de empresa). Un texto indica qué empresa y qué periodo se muestran.
function renderHeroChart(ticker, rows, company, meta) {
  const values = rows.map(r => r.close);
  const color  = CasaUI.CHART_THEME.heroLine;

  const ctx = document.getElementById('heroMiniChart').getContext('2d');
  const gradient = ctx.createLinearGradient(0, 0, 0, 240);
  gradient.addColorStop(0, color + '40');
  gradient.addColorStop(1, 'transparent');

  heroChartInstance = new Chart(ctx, {
    type: 'line',
    data: {
      labels: rows.map(r => shortDate(r.date)),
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
      scales: { x: { display: false }, y: { display: false } }
    }
  });
  CasaUI.describeChart('heroMiniChart', `Evolución del precio de cierre de ${ticker} en 2024`);
  const range = meta.date_range;
  document.getElementById('heroChartCaption').textContent =
    `${ticker} · ${company ? company.name : ticker} · ` +
    `${fmtDate(range.start)} – ${fmtDate(range.end)}`;
}

function setChartStatus(message) {
  const el = document.getElementById('chartStatus');
  el.textContent = message || '';
  el.hidden = !message;
}

// Botones de empresa generados desde la API. Al redibujarlos, el foco vuelve al botón pulsado.
function renderChips(active, focusTicker = null) {
  const box = document.getElementById('chartChips');
  box.innerHTML = CasaUI.chipsHTML(companiesList, active);
  if (focusTicker) {
    const btn = box.querySelector(`[data-ticker="${focusTicker}"]`);
    if (btn) btn.focus();
  }
}

async function selectChip(ticker, focus = false) {
  if (!companiesList.some(c => c.ticker === ticker)) return;
  activeTicker = ticker;
  renderChips(ticker, focus ? ticker : null);
  const request = ++chartRequest;
  try {
    const history = await loadPrices(ticker);
    if (request !== chartRequest) return;  // otra empresa elegida mientras tanto
    setChartStatus('');
    renderMainChart(ticker, history.rows);
  } catch (err) {
    if (request !== chartRequest) return;
    console.error(`Error cargando precios de ${ticker}:`, err);
    if (mainChartInstance) { mainChartInstance.destroy(); mainChartInstance = null; }
    CasaUI.describeChart('mainChart', `Precio de ${ticker} no disponible`);
    setChartStatus(`No se pudo cargar el precio de ${ticker}. El resto de la página sigue disponible.`);
  }
}

async function renderHero(ticker, meta) {
  try {
    const history = await loadPrices(ticker);
    renderHeroChart(ticker, history.rows, companiesList.find(c => c.ticker === ticker), meta);
  } catch (err) {
    document.getElementById('heroChartCaption').textContent = 'Gráfico no disponible';
    CasaUI.describeChart('heroMiniChart', 'Gráfico no disponible');
  }
}

// ── Tabla ordenable (D3) ──

function metricValue(ticker, field) {
  const m = metricsByTicker && metricsByTicker[ticker];
  return m ? m[field] : null;
}

const SORTS = {
  name:       { label: 'Empresa', text: true, value: c => c.name },
  sector:     { label: 'Sector', text: true, value: c => c.sector },
  first:      { label: 'Precio inicial', value: c => c.first_close },
  last:       { label: 'Precio final', value: c => c.last_close },
  return:     { label: 'Rentabilidad (precio) 2024', value: c => c.price_return_pct },
  volatility: { label: 'Volatilidad anualizada', value: c => metricValue(c.ticker, 'volatility_annualized_pct') },
  // Drawdown (Phase 6.3): se ordena por PROFUNDIDAD. Más negativo = más profundo; el orden
  // "descendente" pone primero la caída más profunda (nunca el orden numérico con signo).
  drawdown:   { label: 'Máx. drawdown', depth: true, value: c => metricValue(c.ticker, 'max_drawdown_pct') },
};

const deeper = (a, b) => a < b;

function sortDescription(key, dir) {
  const s = SORTS[key];
  if (s.text) return dir === 'ascending' ? 'de la A a la Z' : 'de la Z a la A';
  if (s.depth) return dir === 'descending' ? 'de la caída más profunda a la menos profunda'
                                           : 'de la caída menos profunda a la más profunda';
  return dir === 'descending' ? 'de mayor a menor' : 'de menor a mayor';
}

// "descending" = de más a menos (texto: Z→A; drawdown: de más a menos profundo).
function compareBy(key, dir) {
  const s = SORTS[key];
  return (a, b) => {
    const va = s.value(a.c), vb = s.value(b.c);
    if (isMissing(va) !== isMissing(vb)) return isMissing(va) ? 1 : -1;  // sin dato: siempre al final
    if (isMissing(va) || va === vb) return a.i - b.i;
    let before;  // ¿va antes que vb en orden descendente?
    if (s.text) before = String(va).localeCompare(String(vb), 'es') > 0;
    else if (s.depth) before = deeper(va, vb);
    else before = va > vb;
    return (dir === 'descending') === before ? -1 : 1;
  };
}

function sortedCompanies() {
  const list = companiesList.map((c, i) => ({ c, i }));
  if (sortState.key) list.sort(compareBy(sortState.key, sortState.dir));
  return list.map(x => x.c);
}

function riskCell(ticker, field, cls) {
  if (!metricsByTicker) return '<td class="num cell-muted" title="Cargando">…</td>';
  const m = metricsByTicker[ticker];
  const v = m ? m[field] : null;
  if (isMissing(v)) {
    const reason = m && m.unavailable && UNAVAILABLE_LABELS[m.unavailable[field]];
    const title = reason || 'Datos no disponibles';
    return `<td class="num cell-muted" title="${escapeHTML(title)}">—</td>`;
  }
  return `<td class="num${cls ? ' ' + cls : ''}">${fmtPct(v, 2, false)}</td>`;
}

function renderTable() {
  const tbody = document.getElementById('stocksTableBody');
  tbody.innerHTML = sortedCompanies().map(c => {
    const roi = c.price_return_pct;  // rentabilidad de precio calculada en el backend
    const dd = metricValue(c.ticker, 'max_drawdown_pct');
    return `
      <tr>
        <th scope="row"><span class="row-name">${escapeHTML(c.name)}</span><span class="ticker-badge">${escapeHTML(c.ticker)}</span></th>
        <td><span class="sector-tag">${escapeHTML(c.sector || '—')}</span></td>
        <td class="num">${fmtMAD(c.first_close)}</td>
        <td class="num">${fmtMAD(c.last_close)}</td>
        <td class="${signClass(roi)}">${fmtPct(roi)}</td>
        ${riskCell(c.ticker, 'volatility_annualized_pct', '')}
        ${riskCell(c.ticker, 'max_drawdown_pct', !isMissing(dd) && dd < 0 ? 'roi-negative' : '')}
        <td><a href="stock.html?ticker=${encodeURIComponent(c.ticker)}" class="btn-detail" aria-label="Ver análisis de ${escapeHTML(c.name)}">Ver →</a></td>
      </tr>`;
  }).join('');
}

function updateSortHeaders() {
  Object.keys(SORTS).forEach(key => {
    const th = document.getElementById(`sort-${key}`);
    th.setAttribute('aria-sort', sortState.key === key ? sortState.dir : 'none');
  });
  document.getElementById('sortStatus').textContent = sortState.key
    ? `Ordenado por ${SORTS[sortState.key].label}: ${sortDescription(sortState.key, sortState.dir)}.`
    : 'Pulsa el título de una columna para ordenar la tabla.';
}

// Primer clic: texto A→Z; cifras de mayor a menor; drawdown de más a menos profundo.
// Clics siguientes en la misma columna: invierten el orden.
function sortBy(key) {
  if (!SORTS[key]) return;
  if (sortState.key === key) {
    sortState.dir = sortState.dir === 'descending' ? 'ascending' : 'descending';
  } else {
    sortState = { key, dir: SORTS[key].text ? 'ascending' : 'descending' };
  }
  updateSortHeaders();
  renderTable();
}

// ── Estados ──

// Estado de error completo (Phase 4): aviso visible, tarjetas y gráficos vacíos, tabla con mensaje.
function renderLoadError() {
  CasaUI.showNotice('pageNotice', CasaUI.MESSAGES.loadError);
  ['companyCount', 'dataPeriod'].forEach(id => { document.getElementById(id).textContent = ''; });
  ['medianReturn', 'medianVolatility', 'medianDrawdown', 'bestStock', 'bestReturn',
   'worstStock', 'worstReturn'].forEach(id => { document.getElementById(id).textContent = '—'; });
  document.getElementById('chartChips').innerHTML = '';
  setChartStatus('');
  [mainChartInstance, heroChartInstance, barsInstance].forEach(c => { if (c) c.destroy(); });
  mainChartInstance = heroChartInstance = barsInstance = null;
  // Texto fijo, sin datos externos: seguro como HTML.
  document.getElementById('stocksTableBody').innerHTML =
    `<tr><td colspan="8" class="error-row">${CasaUI.MESSAGES.loadError}</td></tr>`;
}

function initEvents() {
  document.getElementById('chartChips').addEventListener('click', event => {
    const btn = event.target && event.target.closest ? event.target.closest('.chip') : null;
    if (btn) selectChip(btn.dataset.ticker, true);
  });
  document.getElementById('stocksHead').addEventListener('click', event => {
    const btn = event.target && event.target.closest ? event.target.closest('[data-sort]') : null;
    if (btn) sortBy(btn.dataset.sort);
  });
}

async function init() {
  let core;
  try {
    core = await loadCore();
  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  const { meta, companies, summary } = core;
  companiesList = companies;
  const initial = CasaUI.defaultTicker(companies);  // IAM si existe; si no, la primera empresa

  renderCards(companies, summary, meta);
  renderReturnBars(companies);
  initEvents();
  updateSortHeaders();
  renderTable();  // ya con precios y rentabilidad; el riesgo llega con las métricas

  const pending = [loadMetrics(companies).then(m => { metricsByTicker = m; renderTable(); })];
  if (initial) pending.push(renderHero(initial, meta), selectChip(initial));
  await Promise.all(pending);
}

init();
