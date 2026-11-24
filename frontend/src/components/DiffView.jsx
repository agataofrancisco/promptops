import { useEffect, useState } from 'react';
import { asList, asText } from '../safe.js';
import Notice from './Notice.jsx';

const lineClass = (text) => {
  if (text.startsWith('@@')) return 'hunk';
  if (text.startsWith('+') && !text.startsWith('+++')) return 'add';
  if (text.startsWith('-') && !text.startsWith('---')) return 'del';
  return '';
};

export default function DiffView({ api, promptId, versions }) {
  const numbers = asList(versions)
    .map((version) => version?.number)
    .filter((value) => typeof value === 'number');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [diff, setDiff] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (numbers.length >= 2) {
      setFrom(String(numbers[numbers.length - 2]));
      setTo(String(numbers[numbers.length - 1]));
    }
    // Recalcula apenas quando o prompt ou o numero de versoes muda.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [promptId, numbers.length]);

  async function compare() {
    setError(null);
    try {
      setDiff(await api.get(`/prompts/${promptId}/versions/${to}/diff?against=${from}`));
    } catch (err) {
      setError(err);
    }
  }

  if (numbers.length < 2) {
    return (
      <section className="panel">
        <h2>Diff entre versões</h2>
        <p className="muted">São necessárias pelo menos duas versões.</p>
      </section>
    );
  }

  const lines = asList(diff?.template_diff);
  return (
    <section className="panel">
      <h2>Diff entre versões</h2>
      <div className="row">
        <label>
          De{' '}
          <select value={from} onChange={(event) => setFrom(event.target.value)}>
            {numbers.map((n) => (
              <option key={n} value={String(n)}>v{n}</option>
            ))}
          </select>
        </label>
        <label>
          Para{' '}
          <select value={to} onChange={(event) => setTo(event.target.value)}>
            {numbers.map((n) => (
              <option key={n} value={String(n)}>v{n}</option>
            ))}
          </select>
        </label>
        <button type="button" onClick={compare}>Comparar</button>
      </div>
      {error && <Notice tone="bad">{asText(error.message)}</Notice>}
      {diff && (
        <>
          <p className="muted">
            Variáveis: +{asList(diff.variables?.added).length} / −{asList(diff.variables?.removed).length} ·
            modelo {diff.model_changed ? 'alterado' : 'igual'} · settings{' '}
            {diff.settings_changed ? 'alteradas' : 'iguais'}
          </p>
          <pre className="diff">
            {lines.length === 0 && 'Sem alterações no template.'}
            {lines.map((line, index) => {
              const text = asText(line);
              return (
                <span key={index} className={lineClass(text)}>
                  {text}
                  {'\n'}
                </span>
              );
            })}
          </pre>
        </>
      )}
    </section>
  );
}
