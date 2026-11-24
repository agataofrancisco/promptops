// Cliente HTTP minimo. O token vive so em memoria (nao vai para localStorage).
import { asText, asList } from './safe.js';

export class ApiError extends Error {
  constructor(status, code, message, details, raw) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.raw = raw;
  }
}

const BASE = '/api';

export function createApi(token) {
  async function request(method, path, body) {
    const headers = { Accept: 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    const init = { method, headers };
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(BASE + path, init);
    } catch {
      throw new ApiError(0, 'network', 'Sem ligacao a API (a API esta a correr?)', null, null);
    }
    const text = await response.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = text;
    }
    if (!response.ok) {
      const object = data !== null && typeof data === 'object' ? data : {};
      const code = asText(object.code ?? (typeof object.detail === 'string' ? object.detail : 'http_error'));
      const detail = Array.isArray(object.detail) ? 'Pedido invalido (verifique os campos)' : object.detail;
      const message = asText(object.message ?? detail ?? response.statusText);
      throw new ApiError(response.status, code, message, object.details ?? null, data);
    }
    return data;
  }
  return {
    get: (path) => request('GET', path),
    post: (path, body) => request('POST', path, body ?? {}),
    put: (path, body) => request('PUT', path, body ?? {}),
    list: (value) => asList(value),
  };
}
