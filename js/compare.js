// Comparación de dos empresas. Phase 3: los datos llegan del contrato API v1 (js/api.js);
// la rentabilidad de precio viene calculada del backend: aquí solo se muestra.
let chart = null;

async function loadData(t1, t2) {
  const [companies, p1, p2] = await Promise.all([
    CasaAPI.getCompanies(), CasaAPI.getPrices(t1), CasaAPI.getPrices(t2),
  ]);
  const byTicker = Object.fromEntries(companies.map(c => [c.ticker, c]));
  return { c1: byTicker[t1], c2: byTicker[t2], rows1: p1.rows, rows2: p2.rows };
}

function renderLoadError() {
  if (chart) { chart.destroy(); chart = null; }
  // Texto fijo, sin datos externos: seguro como HTML.
  document.getElementById('compareBody').innerHTML =
    '<tr><td colspan="3" class="error-row">No se pudieron cargar los datos. Inténtalo de nuevo más tarde.</td></tr>';
}

function returnCell(value) {
  const color = value > 0 ? '#00c896' : '#ef4444';
  return `<td style="color: ${color}">${value.toFixed(2)}%</td>`;
}

async function renderComparison() {
  const t1 = document.getElementById('ticker1').value;
  const t2 = document.getElementById('ticker2').value;

  let data;
  try {
    data = await loadData(t1, t2);
    if (!data.c1 || !data.c2) throw new Error('Empresa no disponible');
  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  const { c1, c2, rows1, rows2 } = data;

  document.getElementById('h1').textContent = t1;
  document.getElementById('h2').textContent = t2;

  // Chart
  const ctx = document.getElementById('compareChart').getContext('2d');
  if (chart) chart.destroy();

  chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: rows1.map(r => r.date),
      datasets: [
        {label: t1, data: rows1.map(r => r.close), borderColor: '#00c896', fill: false},
        {label: t2, data: rows2.map(r => r.close), borderColor: '#3b82f6', fill: false}
      ]
    },
    options: {responsive: true, plugins: {legend: {display: true}}}
  });

  // Table
  document.getElementById('compareBody').innerHTML = `
    <tr><td>Rentabilidad (precio) 2024</td>${returnCell(c1.price_return_pct)}${returnCell(c2.price_return_pct)}</tr>
    <tr><td>Precio Inicial</td><td>${c1.first_close.toFixed(2)} MAD</td><td>${c2.first_close.toFixed(2)} MAD</td></tr>
    <tr><td>Precio Final</td><td>${c1.last_close.toFixed(2)} MAD</td><td>${c2.last_close.toFixed(2)} MAD</td></tr>
  `;
}

document.getElementById('ticker1').addEventListener('change', renderComparison);
document.getElementById('ticker2').addEventListener('change', renderComparison);

renderComparison();
