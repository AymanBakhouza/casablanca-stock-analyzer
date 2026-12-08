// Acceso a datos del frontend — contrato API v1 (docs/API_CONTRACT.md).
//
// Por defecto lee las instantáneas estáticas de data/api/v1/*.json, que funcionan
// en GitHub Pages sin servidor. Para usar la API Flask local con el mismo contrato,
// define window.CASABOURSE_API = '<origen de Flask>/api/v1' antes de cargar este script.

const CasaAPI = (() => {
  class ApiError extends Error {
    constructor(code, message, status = null) {
      super(message);
      this.name = 'ApiError';
      this.code = code;
      this.status = status;
    }
  }

  function urlFor(path) {
    const base = (typeof window !== 'undefined' && window.CASABOURSE_API) || null;
    return base ? `${base.replace(/\/$/, '')}/${path}` : `data/api/v1/${path}.json`;
  }

  async function getJSON(path) {
    let res;
    try {
      res = await fetch(urlFor(path));
    } catch (err) {
      throw new ApiError('NETWORK_ERROR', 'No se pudo conectar con la fuente de datos.');
    }
    if (!res.ok) {
      let code = `HTTP_${res.status}`;
      try {
        const body = await res.json();
        if (body && body.error && body.error.code) code = body.error.code;
      } catch (_) { /* cuerpo no JSON (p. ej. 404 HTML de GitHub Pages) */ }
      const message = res.status === 404 ? 'Datos no encontrados.' : 'Error al cargar los datos.';
      throw new ApiError(code, message, res.status);
    }
    try {
      return await res.json();
    } catch (err) {
      throw new ApiError('INVALID_JSON', 'La respuesta de datos no es válida.', res.status);
    }
  }

  return {
    ApiError,
    getMeta:      () => getJSON('meta'),
    getCompanies: () => getJSON('companies'),
    getPrices:    ticker => getJSON(`prices/${encodeURIComponent(ticker)}`),
    getMetrics:   ticker => getJSON(`metrics/${encodeURIComponent(ticker)}`),
    getSummary:   () => getJSON('summary'),
  };
})();
