// Funcoes puras e defensivas: dados vindos da API nunca chegam a metodos de string diretamente.

export const asText = (value) => {
  if (typeof value === 'string') return value;
  if (value === null || value === undefined) return '';
  return String(value);
};

export const asNumber = (value, fallback = 0) =>
  typeof value === 'number' && Number.isFinite(value) ? value : fallback;

export const asList = (value) => (Array.isArray(value) ? value : []);

export const asObject = (value) =>
  value !== null && typeof value === 'object' && !Array.isArray(value) ? value : {};

export const formatPercent = (value) => `${(asNumber(value) * 100).toFixed(1)} %`;

export const formatInterval = (pair) => {
  const list = asList(pair);
  if (list.length !== 2) return '—';
  return `[${asNumber(list[0]).toFixed(3)}; ${asNumber(list[1]).toFixed(3)}]`;
};

export const parseJson = (text, fallback) => {
  try {
    return JSON.parse(asText(text));
  } catch {
    return fallback;
  }
};

export const shortHash = (value) => asText(value).slice(0, 12);
