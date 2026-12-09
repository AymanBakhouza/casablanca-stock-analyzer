// Watchlist (Phase 4). Datos: contrato API v1 (js/api.js); presentación: js/common.js.
//
// Las empresas y sus cifras llegan de la API (companies). Las favoritas se guardan en
// localStorage de este navegador. Si localStorage no está disponible o falla (modo
// privado, cuota llena, datos corruptos), la página sigue funcionando: las favoritas se
// mantienen en memoria mientras la página esté abierta y se avisa al usuario.
//
// Modo solo memoria: si leer o escribir falla una vez, la página deja de usar localStorage
// hasta que se recargue. Tras un fallo de LECTURA no se escribe nunca, para no sobrescribir
// favoritas guardadas que no se han podido leer.
const STORAGE_KEY = 'casabourse.watchlist.v1';
const READ_WARNING = 'No se pueden leer las favoritas guardadas en este navegador: ' +
                     'los cambios se mantendrán solo mientras esta página esté abierta.';
const WRITE_WARNING = 'No se pueden guardar las favoritas en este navegador: ' +
                      'se mantendrán solo mientras esta página esté abierta.';

let companiesList = [];
let favourites = [];        // tickers, en el orden de la API
let memoryOnly = false;     // true tras cualquier fallo de localStorage (hasta recargar)

// ── Almacenamiento (nunca lanza excepciones hacia la página) ──
function getStorage() {
  try {
    return window.localStorage || null;
  } catch (_) {
    return null;              // acceso denegado (p. ej. cookies bloqueadas)
  }
}

function readFavourites(validTickers) {
  const storage = getStorage();
  if (!storage) return { list: [], ok: false };
  let raw;
  try {
    raw = storage.getItem(STORAGE_KEY);
  } catch (_) {
    return { list: [], ok: false };
  }
  try {
    const parsed = raw ? JSON.parse(raw) : [];
    const list = Array.isArray(parsed) ? parsed.filter(t => validTickers.includes(t)) : [];
    return { list: [...new Set(list)], ok: true };
  } catch (_) {
    return { list: [], ok: true };  // datos corruptos: se ignoran y se reescriben al guardar
  }
}

function writeFavourites(list) {
  const storage = getStorage();
  if (!storage) return false;
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(list));
    return true;
  } catch (_) {
    return false;
  }
}

function isFavourite(ticker) {
  return favourites.includes(ticker);
}

// sourceGridId: rejilla donde se pulsó la estrella; tras redibujar, el foco vuelve a la
// estrella de la misma empresa (en esa rejilla si sigue existiendo; si no, en la lista completa).
function toggleFavourite(ticker, sourceGridId = 'watchlistGrid') {
  if (!companiesList.some(c => c.ticker === ticker)) return;
  const added = !isFavourite(ticker);
  const next = added ? [...favourites, ticker] : favourites.filter(t => t !== ticker);
  const order = companiesList.map(c => c.ticker);
  favourites = next.sort((a, b) => order.indexOf(a) - order.indexOf(b));
  if (!memoryOnly && !writeFavourites(favourites)) {
    memoryOnly = true;
    CasaUI.showNotice('pageNotice', WRITE_WARNING);
  }
  render();
  restoreFocus(ticker, sourceGridId);
  announce(`${ticker} ${added ? 'añadida a' : 'eliminada de'} favoritas`);
}

function restoreFocus(ticker, sourceGridId) {
  const selector = `.fav-toggle[data-ticker="${ticker}"]`;  // tickers de la API: [A-Z0-9]
  const btn = document.getElementById(sourceGridId).querySelector(selector) ||
              document.getElementById('watchlistGrid').querySelector(selector);
  if (btn) btn.focus();
}

// Mensaje breve para lectores de pantalla (región role="status" oculta visualmente).
function announce(message) {
  document.getElementById('watchlistStatus').textContent = message;
}

// ── Presentación ──
function cardHTML(c) {
  const t = CasaUI.escapeHTML(c.ticker);
  const fav = isFavourite(c.ticker);
  const action = fav ? `Quitar ${t} de favoritas` : `Añadir ${t} a favoritas`;
  return `
    <article class="watchlist-card${fav ? ' is-favourite' : ''}">
      <button type="button" class="fav-toggle" data-ticker="${t}" aria-pressed="${fav}"
              aria-label="${action}" title="${action}">${fav ? '★' : '☆'}</button>
      <h3>${t}</h3>
      <p class="watchlist-name">${CasaUI.escapeHTML(c.name)}</p>
      <p class="watchlist-sector">${CasaUI.escapeHTML(c.sector || '—')}</p>
      <p class="watchlist-price">${CasaUI.fmtMAD(c.last_close)}</p>
      <p class="watchlist-return ${CasaUI.signClass(c.price_return_pct)}">${CasaUI.fmtPct(c.price_return_pct)}
        <span>rentabilidad (precio) 2024</span></p>
      <a href="stock.html?ticker=${encodeURIComponent(c.ticker)}" class="btn-ghost">Ver análisis →</a>
    </article>`;
}

function render() {
  const favs = companiesList.filter(c => isFavourite(c.ticker));
  document.getElementById('favouritesCount').textContent = `(${favs.length})`;
  document.getElementById('favouritesGrid').innerHTML = favs.length
    ? favs.map(cardHTML).join('')
    : '<div class="watchlist-empty"><p>Aún no tienes favoritas. Marca ☆ en cualquier empresa ' +
      'de la lista para seguirla aquí.</p></div>';
  document.getElementById('watchlistGrid').innerHTML = companiesList.map(cardHTML).join('');
}

function renderLoadError() {
  const message = `<div class="watchlist-empty error-row">${CasaUI.MESSAGES.loadError}</div>`;
  document.getElementById('favouritesGrid').innerHTML = message;
  document.getElementById('watchlistGrid').innerHTML = '';
  document.getElementById('favouritesCount').textContent = '';
}

function onGridClick(event, gridId) {
  const btn = event.target && event.target.closest ? event.target.closest('.fav-toggle') : null;
  if (btn) toggleFavourite(btn.dataset.ticker, gridId);
}

async function init() {
  try {
    companiesList = await CasaAPI.getCompanies();
  } catch (err) {
    console.error('Error cargando datos:', err);
    renderLoadError();
    return;
  }
  const stored = readFavourites(companiesList.map(c => c.ticker));
  favourites = stored.list;
  memoryOnly = !stored.ok;
  if (memoryOnly) CasaUI.showNotice('pageNotice', READ_WARNING);
  else CasaUI.hideNotice('pageNotice');
  render();

  for (const id of ['favouritesGrid', 'watchlistGrid']) {
    document.getElementById(id).addEventListener('click', event => onGridClick(event, id));
  }
}

init();
