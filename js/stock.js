// Phase 3: esta página solo MUESTRA resultados. Todas las cifras financieras
// (rentabilidad, volatilidad, medias móviles, drawdown, tendencia, variación diaria,
// mejor y peor día, sesiones al alza, medianas entre empresas) llegan calculadas desde
// el backend (contrato API v1: prices + metrics + summary). La página solo formatea,
// compara dos valores servidos (por encima / por debajo) y busca fechas en las series.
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

const { fmtPct, fmtMAD, fmtNumber, fmtInt, fmtDate, signClass, escapeHTML } = CasaUI;
const THEME = CasaUI.CHART_THEME;

// Medias móviles (Phase 6.3, D3): colores neutros del tema, distintos por tono y por trazo;
// nunca un color de empresa. SMA 20 visible por defecto; SMA 50 y 200 a elección.
const SMA_WINDOWS = [20, 50, 200];
const SMA_STYLE = {
  20:  { color: THEME.sma,    dash: [4, 4],  legend: 'legendSma' },
  50:  { color: THEME.sma50,  dash: [10, 5], legend: 'legendSma50' },
  200: { color: THEME.sma200, dash: [2, 3],  legend: 'legendSma200' },
};

const VIEWS = {
  price: {
    describe: (ticker, smas) => `Precio de cierre diario de ${ticker} en 2024` +
      (smas.length ? ` y sus medias móviles de ${smas.join(', ')} días` : '') + ' (MAD)',
    tick: v => fmtNumber(v, 0) + ' MAD',
    value: v => fmtMAD(v),
    legend: 'Precio cierre',
  },
  return: {
    describe: ticker => `Rentabilidad acumulada de precio de ${ticker} en 2024, desde el primer cierre (%)`,
    tick: v => fmtNumber(v, 0) + '%',
    value: v => fmtPct(v),
    legend: 'Rentabilidad acumulada',
  },
};

const chartState = { view: 'price', sma: { 20: true, 50: false, 200: false } };
let current = null;      // { rows, metrics, ticker } de la empresa mostrada
let summary = null;      // medianas entre empresas (null si no se pudo cargar)

async function loadStock(ticker) {
  const [prices, metrics] = await Promise.all([CasaAPI.getPrices(ticker), CasaAPI.getMetrics(ticker)]);
  return { rows: prices.rows, metrics };
}

let chartInstance = null;

// Primera fecha con valor en una serie de la API (búsqueda, no cálculo).
function firstDateWithValue(m, key) {
  const values = m.series[key] || [];
  const i = values.findIndex(v => v !== null && v !== undefined);
  return i < 0 ? null : m.series.dates[i];
}

function markerData(rows, values, date) {
  const i = rows.findIndex(r => r.date === date);
  return values.map((v, j) => (j === i ? v : null));
}

function renderChart(rows, metrics, ticker, animate = true) {
  const color   = CasaUI.colorFor(ticker);
  const view    = VIEWS[chartState.view];
  const isPrice = chartState.view === 'price';
  // Phase 6.6: fechas en español; eje DD/MM y título del tooltip DD/MM/AAAA (ambas vistas).
  const labels  = rows.map(r => fmtDate(r.date).slice(0, 5));
  const values  = isPrice ? rows.map(r => r.close) : metrics.series.cumulative_price_return_pct;
  const shownSmas = isPrice ? SMA_WINDOWS.filter(k => chartState.sma[k]) : [];

  const ctx = document.getElementById('stockChart').getContext('2d');
  if (chartInstance) chartInstance.destroy();

  const gradient = ctx.createLinearGradient(0, 0, 0, 380);
  gradient.addColorStop(0, color + '28');
  gradient.addColorStop(1, 'transparent');

  const datasets = [{
    label: view.legend,
    data: values,
    borderColor: color,
    borderWidth: 2,
    backgroundColor: gradient,
    fill: true,
    tension: 0,
    pointRadius: 0,
    pointHoverRadius: 5,
    pointHoverBackgroundColor: color,
    order: 5,
  }];
  if (isPrice) {
    // Siempre las tres series (SMA 20 en la posición 1); las no elegidas, ocultas.
    SMA_WINDOWS.forEach(k => datasets.push({
      label: `Media móvil ${k}d`,
      data: metrics.series[`sma_${k}`],  // calculada en el backend
      borderColor: SMA_STYLE[k].color,
      borderWidth: k === 200 ? 2 : 1.5,
      borderDash: SMA_STYLE[k].dash,
      fill: false,
      tension: 0,
      pointRadius: 0,
      spanGaps: false,
      hidden: !chartState.sma[k],
      order: 2,
    }));
  }
  // Mejor y peor día (D4): dos puntos con el significado de ganancia y pérdida.
  [['Mejor día', metrics.best_day_date, metrics.best_day_return_pct, THEME.gain],
   ['Peor día', metrics.worst_day_date, metrics.worst_day_return_pct, THEME.loss]]
    .forEach(([label, date, dailyPct, markerColor]) => datasets.push({
      label,
      data: markerData(rows, values, date),
      dailyPct,
      borderColor: markerColor,
      backgroundColor: markerColor,
      showLine: false,
      tension: 0,
      pointRadius: 5,
      pointHoverRadius: 7,
      order: 0,
    }));

  chartInstance = new Chart(ctx, {
    type: 'line',
    data: { labels, datasets },
    options: CasaUI.chartOptions({
      ...(animate ? {} : { animation: false }),
      plugins: {
        legend: { display: false },
        // extra va al nivel superior del tooltip: title y label juntos en callbacks.
        tooltip: CasaUI.tooltip(null, {
          filter: item => item.parsed.y !== null && item.parsed.y !== undefined,
          callbacks: {
            title: items => (items.length ? fmtDate(rows[items[0].dataIndex].date) : ''),
            label: item => (item.dataset.dailyPct !== undefined
              ? `  ${item.dataset.label}: ${fmtPct(item.dataset.dailyPct)} en la sesión`
              : `  ${item.dataset.label}: ${view.value(item.parsed.y)}`),
          },
        }),
      },
      scales: CasaUI.axes(view.tick),
    })
  });
  // La leyenda (HTML) usa los mismos colores que las líneas y los puntos del gráfico.
  document.getElementById('legendPrice').style.background = color;
  SMA_WINDOWS.forEach(k => {
    document.getElementById(SMA_STYLE[k].legend).style.background = SMA_STYLE[k].color;
    document.getElementById(`legendItemSma${k}`).hidden = !shownSmas.includes(k);
  });
  document.getElementById('legendBest').style.background = THEME.gain;
  document.getElementById('legendWorst').style.background = THEME.loss;
  document.getElementById('legendPriceLabel').textContent = view.legend;
  CasaUI.describeChart('stockChart', view.describe(ticker, shownSmas));
  renderChartControls(metrics);
}

// Botones de vista y de medias móviles: estado accesible (aria-pressed) y SMA solo en precio.
function renderChartControls(metrics) {
  const isPrice = chartState.view === 'price';
  ['price', 'return'].forEach(name => {
    const btn = document.getElementById(name === 'price' ? 'viewPrice' : 'viewReturn');
    btn.classList.toggle('active', chartState.view === name);
    btn.setAttribute('aria-pressed', String(chartState.view === name));
  });
  const sma200From = metrics ? firstDateWithValue(metrics, 'sma_200') : null;
  SMA_WINDOWS.forEach(k => {
    const btn = document.getElementById(`toggleSma${k}`);
    const available = !!metrics && firstDateWithValue(metrics, `sma_${k}`) !== null;
    btn.disabled = !isPrice || !available;
    btn.classList.toggle('active', chartState.sma[k]);
    btn.setAttribute('aria-pressed', String(chartState.sma[k]));
  });
  let hint = isPrice
    ? 'Precio de cierre en MAD. Puntos: mejor y peor día del periodo.'
    : 'Rentabilidad acumulada de precio desde el primer cierre de 2024 (0 %). ' +
      'Las medias móviles solo se muestran en la vista de precio.';
  if (isPrice && metrics) {
    hint += sma200From
      ? ` La SMA 200 existe desde el ${fmtDate(sma200From)}: necesita 200 cierres.`
      : ' La SMA 200 no está disponible: hay menos de 200 cierres.';
  }
  document.getElementById('chartHint').textContent = metrics ? hint : '';
}

function redrawChart() {
  if (current) renderChart(current.rows, current.metrics, current.ticker, false);
}

function setView(next) {
  if (!VIEWS[next] || next === chartState.view) return;
  chartState.view = next;
  redrawChart();
}

function toggleSma(k) {
  if (chartState.view !== 'price') return;
  chartState.sma[k] = !chartState.sma[k];
  redrawChart();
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

const isMissing = v => v === null || v === undefined;

// Posición respecto a la mediana de las empresas (summary, backend). Solo compara dos valores.
function compareVolatility(m, s) {
  if (!s || isMissing(m.volatility_annualized_pct) || isMissing(s.median_volatility_annualized_pct)) return null;
  const v = m.volatility_annualized_pct, med = s.median_volatility_annualized_pct;
  const [where, label] = v > med ? ['está por encima de', 'Por encima de']
                       : v < med ? ['está por debajo de', 'Por debajo de']
                       : ['coincide con', 'Igual a'];
  return { where, label, median: fmtPct(med, 2, false), count: s.company_count };
}

// D1: el drawdown es negativo; se compara su PROFUNDIDAD, no el número con signo.
// Más negativo = caída más profunda (|D| mayor que |mediana| ⇔ D < mediana).
function compareDrawdown(m, s) {
  if (!s || isMissing(m.max_drawdown_pct) || isMissing(s.median_max_drawdown_pct)) return null;
  const d = m.max_drawdown_pct, med = s.median_max_drawdown_pct;
  const where = d < med ? 'más profunda que' : d > med ? 'menos profunda que' : 'tan profunda como';
  return { where, label: 'Caída ' + where, median: fmtPct(med, 2, false), count: s.company_count };
}

function renderKPIs(m) {
  // ── Rentabilidad ──
  setText('kpiOpen',  fmtMAD(m.first_close));
  setText('kpiClose', fmtMAD(m.last_close));
  setText('kpiHigh',  fmtMAD(m.period_high));
  setText('kpiHighDate', m.period_high_date ? 'Intradía, ' + fmtDate(m.period_high_date) : '');
  setText('kpiHighestClose', isMissing(m.highest_close) ? '' : 'Cierre más alto: ' + fmtMAD(m.highest_close));
  setText('kpiLow',   fmtMAD(m.period_low));
  setText('kpiLowDate', m.period_low_date ? 'Intradía, ' + fmtDate(m.period_low_date) : '');
  setText('kpiLowestClose', isMissing(m.lowest_close) ? '' : 'Cierre más bajo: ' + fmtMAD(m.lowest_close));

  const roiEl = setText('kpiROI', fmtPct(m.price_return_pct),
                        'Rentabilidad acumulada de precio (sin dividendos)');
  roiEl.className = 'kpi-value ' + signClass(m.price_return_pct);  // 0 y ausencia: neutro

  // Rentabilidad anualizada: la cifra si existe (periodo >= 252 rentabilidades); si no, el motivo.
  const annReason = unavailableTitle(m, 'annualized_return_pct');
  setText('kpiAnnualized', !isMissing(m.annualized_return_pct)
    ? 'Anualizada: ' + fmtPct(m.annualized_return_pct)
    : (annReason || 'Anualizada: —'));

  // ── Riesgo ──
  setText('kpiVol',   fmtPct(m.volatility_annualized_pct, 2, false),
          unavailableTitle(m, 'volatility_annualized_pct'));
  const vc = compareVolatility(m, summary);
  setText('kpiVolCompare', vc ? `${vc.label} la mediana (${vc.median})` : '',
          vc ? `Mediana de las ${vc.count} empresas (datos simulados)` : '');

  const ddEl = setText('kpiDrawdown', fmtPct(m.max_drawdown_pct, 2, false),
                       unavailableTitle(m, 'max_drawdown_pct'));
  ddEl.className = 'kpi-value' + (m.max_drawdown_pct !== null && m.max_drawdown_pct < 0 ? ' roi-negative' : '');
  setText('kpiDrawdownDates', m.max_drawdown_peak_date
    ? `${fmtDate(m.max_drawdown_peak_date)} → ${fmtDate(m.max_drawdown_trough_date)}` : '');
  const dc = compareDrawdown(m, summary);
  setText('kpiDrawdownCompare', dc ? `${dc.label} la mediana (${dc.median})` : '',
          dc ? `Mediana de las ${dc.count} empresas (datos simulados)` : '');

  const cdEl = setText('kpiCurrentDrawdown', fmtPct(m.current_drawdown_pct, 2, false));
  cdEl.className = 'kpi-value' + (!isMissing(m.current_drawdown_pct) && m.current_drawdown_pct < 0 ? ' roi-negative' : '');
  setText('kpiCurrentDrawdownNote', isMissing(m.current_drawdown_pct) ? ''
    : m.current_drawdown_pct === 0 ? 'El periodo terminó en su cierre más alto'
    : `Respecto al cierre más alto, al ${fmtDate(m.end_date)}`);

  // ── Sesiones ──
  const bestEl = setText('kpiBestDay', fmtPct(m.best_day_return_pct), unavailableTitle(m, 'best_day_return_pct'));
  bestEl.className = 'kpi-value ' + signClass(m.best_day_return_pct);
  setText('kpiBestDayDate', m.best_day_date ? fmtDate(m.best_day_date) : '');
  const worstEl = setText('kpiWorstDay', fmtPct(m.worst_day_return_pct));
  worstEl.className = 'kpi-value ' + signClass(m.worst_day_return_pct);
  setText('kpiWorstDayDate', m.worst_day_date ? fmtDate(m.worst_day_date) : '');
  setText('kpiPositiveDays', fmtPct(m.positive_days_pct, 2, false));
  setText('kpiPositiveDaysCount', isMissing(m.daily_returns) ? ''
    : `de ${fmtInt(m.daily_returns)} sesiones con variación diaria`);

  // ── Tendencia y medias ──
  const trendEl = setText('kpiTrend', TREND_LABELS[m.trend_state.state] || m.trend_state.state, m.trend_state.rule);
  trendEl.className = 'kpi-value trend-' + m.trend_state.state;
  SMA_WINDOWS.forEach(k => setText(`kpiSma${k}`, fmtMAD(m[`sma_${k}`]),
                                   unavailableTitle(m, `sma_${k}`)));
}

// Observaciones (Phase 6.3): frases fijas rellenadas SOLO con valores de la API.
// Una frase cuyos datos faltan no se muestra. Describen el periodo; nunca prevén ni recomiendan.
function buildObservations(m, s) {
  const out = [];
  const has = (...values) => values.every(v => !isMissing(v));

  if (has(m.first_close, m.last_close, m.price_return_pct)) {
    out.push(`Entre el ${fmtDate(m.start_date)} y el ${fmtDate(m.end_date)}, el cierre pasó de ` +
             `${fmtMAD(m.first_close)} a ${fmtMAD(m.last_close)}: una rentabilidad de precio de ` +
             `${fmtPct(m.price_return_pct)} (sin dividendos).`);
  }
  if (has(m.highest_close, m.lowest_close)) {
    out.push(`El cierre más alto del periodo fue ${fmtMAD(m.highest_close)} y el más bajo, ` +
             `${fmtMAD(m.lowest_close)}.`);
  }
  if (has(m.last_close)) {
    const parts = SMA_WINDOWS.filter(k => has(m[`sma_${k}`])).map(k => {
      const sma = m[`sma_${k}`];
      const where = m.last_close > sma ? 'por encima de' : m.last_close < sma ? 'por debajo de' : 'igual a';
      return `${where} la SMA ${k} (${fmtMAD(sma)})`;
    });
    if (parts.length) {
      const list = parts.length > 1 ? parts.slice(0, -1).join(', ') + ' y ' + parts[parts.length - 1] : parts[0];
      out.push(`El último cierre (${fmtMAD(m.last_close)}) está ${list}.`);
    }
  }
  const trend = m.trend_state && m.trend_state.state;
  if (trend && trend !== 'insufficient_data') {
    out.push(`Estado actual de la tendencia según las medias de 50 y 200 sesiones: ` +
             `${(TREND_LABELS[trend] || trend).toLowerCase()}.`);
  }
  if (has(m.current_drawdown_pct)) {
    out.push(m.current_drawdown_pct === 0
      ? 'El periodo terminó en su cierre más alto: sin drawdown al final.'
      : `Al final del periodo, el drawdown era de ${fmtPct(m.current_drawdown_pct, 2, false)} ` +
        'respecto al cierre más alto alcanzado hasta entonces.');
  }
  if (has(m.max_drawdown_pct)) {
    if (m.max_drawdown_pct === 0) {
      out.push('El cierre no bajó en ningún momento de un máximo anterior.');
    } else if (m.max_drawdown_peak_date && m.max_drawdown_trough_date) {
      const endsAtTrough = m.max_drawdown_trough_date === m.end_date;
      out.push(`El drawdown máximo fue de ${fmtPct(m.max_drawdown_pct, 2, false)}, del ` +
               `${fmtDate(m.max_drawdown_peak_date)} al ${fmtDate(m.max_drawdown_trough_date)}` +
               (endsAtTrough ? ', y el periodo terminó en ese mínimo.' : '.'));
    }
  }
  if (has(m.positive_days_pct, m.daily_returns)) {
    out.push(`El ${fmtPct(m.positive_days_pct, 2, false)} de las ${fmtInt(m.daily_returns)} sesiones ` +
             'con variación diaria cerraron al alza.');
  }
  if (has(m.best_day_return_pct, m.worst_day_return_pct) && m.best_day_date && m.worst_day_date) {
    out.push(`Mejor día: ${fmtPct(m.best_day_return_pct)} (${fmtDate(m.best_day_date)}); ` +
             `peor día: ${fmtPct(m.worst_day_return_pct)} (${fmtDate(m.worst_day_date)}).`);
  }
  const vc = compareVolatility(m, s);
  if (vc) {
    out.push(`La volatilidad anualizada (${fmtPct(m.volatility_annualized_pct, 2, false)}) ` +
             `${vc.where} la mediana de las ${vc.count} empresas simuladas (${vc.median}).`);
  }
  const dc = compareDrawdown(m, s);
  if (dc) {
    out.push(`Su drawdown máximo (${fmtPct(m.max_drawdown_pct, 2, false)}) es una caída ` +
             `${dc.where} la mediana de las ${dc.count} empresas simuladas (${dc.median}).`);
  }
  return out;
}

function renderObservations(m) {
  const items = buildObservations(m, summary);
  document.getElementById('observationList').innerHTML = items.length
    ? items.map(text => `<li>${escapeHTML(text)}</li>`).join('')
    : `<li>${escapeHTML(CasaUI.MESSAGES.unavailable)}</li>`;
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
        <td class="num cell-muted">${fmtDate(row.date)}</td>
        <td class="num">${fmtNumber(row.open)}</td>
        <td class="num">${fmtNumber(row.high)}</td>
        <td class="num">${fmtNumber(row.low)}</td>
        <td class="num cell-strong">${fmtNumber(row.close)}</td>
        <td class="num cell-muted">${fmtInt(row.volume)}</td>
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
  const currentRequest = ++requestId;
  let stock;
  try {
    stock = await loadStock(ticker);
  } catch (err) {
    console.error('Error cargando datos:', err);
    showNotice(CasaUI.MESSAGES.loadError);
    renderEmptyState(CasaUI.MESSAGES.unavailable);
    return;
  }
  if (currentRequest !== requestId) return;  // el usuario ya eligió otra empresa
  current = { rows: stock.rows, metrics: stock.metrics, ticker };
  renderHero(stock.metrics, ticker, company);
  renderKPIs(stock.metrics);
  renderChart(stock.rows, stock.metrics, ticker);
  renderObservations(stock.metrics);
  renderTable(stock.rows, stock.metrics);
}

// ── Avisos y estados de error ──
// textContent (CasaUI.showNotice): el valor de la URL nunca se interpreta como HTML.
const showNotice = message => CasaUI.showNotice('pageNotice', message);
const hideNotice = () => CasaUI.hideNotice('pageNotice');

const KPI_IDS = ['kpiOpen', 'kpiClose', 'kpiROI', 'kpiHigh', 'kpiLow', 'kpiVol', 'kpiDrawdown',
                 'kpiCurrentDrawdown', 'kpiBestDay', 'kpiWorstDay', 'kpiPositiveDays', 'kpiTrend',
                 'kpiSma20', 'kpiSma50', 'kpiSma200'];
const KPI_SUB_IDS = ['kpiAnnualized', 'kpiHighDate', 'kpiHighestClose', 'kpiLowDate', 'kpiLowestClose',
                     'kpiVolCompare', 'kpiDrawdownDates', 'kpiDrawdownCompare', 'kpiCurrentDrawdownNote',
                     'kpiBestDayDate', 'kpiWorstDayDate', 'kpiPositiveDaysCount'];

function renderEmptyState(tableMessage) {
  current = null;
  ['companyBadge', 'companyName', 'companySector', 'currentPrice', 'priceChange']
    .concat(KPI_IDS)
    .forEach(id => { document.getElementById(id).textContent = '—'; });
  KPI_IDS.forEach(id => { document.getElementById(id).className = 'kpi-value'; });  // sin color de signo
  KPI_SUB_IDS.concat(['priceCaption']).forEach(id => { setText(id, ''); });
  if (chartInstance) { chartInstance.destroy(); chartInstance = null; }
  renderChartControls(null);
  document.getElementById('observationList').innerHTML = `<li>${escapeHTML(tableMessage)}</li>`;
  document.getElementById('dailyTableBody').innerHTML =
    `<tr><td colspan="7" class="loading-row">${tableMessage}</td></tr>`;
}

// ── INIT ──
async function init() {
  const select = document.getElementById('tickerSelect');

  let companies;
  let list;
  try {
    // El resumen solo aporta las medianas de comparación: si falla, la página sigue sin ellas.
    [list, summary] = await Promise.all([CasaAPI.getCompanies(),
                                         CasaAPI.getSummary().catch(() => null)]);
    companies = Object.fromEntries(list.map(c => [c.ticker, c]));
    CasaUI.fillTickerSelect(select, list);  // opciones desde la API, no fijas en el HTML
  } catch (err) {
    console.error('Error cargando datos:', err);
    showNotice(CasaUI.MESSAGES.loadError);
    renderEmptyState(CasaUI.MESSAGES.unavailable);
    return;
  }

  document.getElementById('viewPrice').addEventListener('click', () => setView('price'));
  document.getElementById('viewReturn').addEventListener('click', () => setView('return'));
  SMA_WINDOWS.forEach(k => document.getElementById(`toggleSma${k}`)
    .addEventListener('click', () => toggleSma(k)));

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
