import { useEffect, useState } from 'react';
import { asList, asNumber, asObject, asText } from '../safe.js';
import Notice from './Notice.jsx';
import GateTable from './GateTable.jsx';

export default function PromotionPanel({ api, promptId, versions, aliases, onChanged }) {
  const numbers = asList(versions).map((v) => v?.number).filter((n) => typeof n === 'number');
  const production = asObject(aliases.production);
  const [datasets, setDatasets] = useState([]);
  const [datasetId, setDatasetId] = useState('');
  const [target, setTarget] = useState('');
  const [result, setResult] = useState(null);
  const [message, setMessage] = useState(null);
  const [rollbackTo, setRollbackTo] = useState('');
  const [alias, setAlias] = useState('staging');
  const [aliasVersion, setAliasVersion] = useState('');
  const [timeline, setTimeline] = useState([]);

  useEffect(() => {
    api
      .get('/datasets')
      .then((data) => {
        const list = asList(data);
        setDatasets(list);
        if (list.length > 0) setDatasetId(String(list[0].id));
      })
      .catch((err) => setMessage({ tone: 'bad', text: asText(err.message) }));
  }, [api]);

  useEffect(() => {
    if (numbers.length > 0) {
      setTarget(String(numbers[numbers.length - 1]));
      setRollbackTo(String(numbers[0]));
      setAliasVersion(String(numbers[0]));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [promptId, numbers.length]);

  useEffect(() => {
    api
      .get(`/prompts/${promptId}/audit`)
      .then((data) => setTimeline(asList(data)))
      .catch(() => setTimeline([]));
  }, [api, promptId, versions.length, aliases.production?.version_number]);

  async function promote(event) {
    event.preventDefault();
    setMessage(null);
    setResult(null);
    try {
      const data = await api.post(`/prompts/${promptId}/promotions`, {
        dataset_id: Number(datasetId),
        version_number: Number(target),
        expected_lock_version: asNumber(production.lock_version, 0),
      });
      setResult({ ok: true, data });
      onChanged();
    } catch (err) {
      setResult({ ok: false, error: err });
      if (err.code !== 'gate_failed') setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
      onChanged();
    }
  }

  async function rollback(event) {
    event.preventDefault();
    setMessage(null);
    try {
      await api.post(`/prompts/${promptId}/rollback`, {
        alias: 'production',
        version_number: Number(rollbackTo),
        expected_lock_version: asNumber(production.lock_version, 0),
      });
      setMessage({ tone: 'good', text: `Rollback: production aponta agora para v${rollbackTo} (sem avaliação, auditado).` });
      onChanged();
    } catch (err) {
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  async function moveAlias(event) {
    event.preventDefault();
    setMessage(null);
    const current = asObject(aliases[alias]);
    try {
      await api.put(`/prompts/${promptId}/aliases/${encodeURIComponent(alias)}`, {
        version_number: Number(aliasVersion),
        expected_lock_version: asNumber(current.lock_version, 0),
      });
      setMessage({ tone: 'good', text: `Alias ${alias} aponta agora para v${aliasVersion}.` });
      onChanged();
    } catch (err) {
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  const failed = result && !result.ok ? result.error : null;
  const failedDetails = asObject(failed?.details);
  const regressions = asList(failedDetails.regressions);

  return (
    <section className="panel">
      <h2>Promoção, rollback e auditoria</h2>
      {numbers.length === 0 ? (
        <p className="muted">Crie uma versão antes de promover.</p>
      ) : (
        <>
          <h3>Promover para production (com gates)</h3>
          <form onSubmit={promote} className="row">
            <label>
              Dataset{' '}
              <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)}>
                {datasets.map((item) => (
                  <option key={item.id} value={String(item.id)}>
                    {asText(item.name)}@{asText(item.version)} ({asNumber(item.case_count)} casos)
                  </option>
                ))}
              </select>
            </label>
            <label>
              Versão{' '}
              <select value={target} onChange={(e) => setTarget(e.target.value)}>
                {numbers.map((n) => (
                  <option key={n} value={String(n)}>v{n}</option>
                ))}
              </select>
            </label>
            <button type="submit" className="primary" disabled={!datasetId || !target}>
              Avaliar e promover
            </button>
          </form>
          {result?.ok && (
            <Notice tone="good">
              Promovida: production passou a v{asText(result.data.production_version)} (anterior v
              {asText(result.data.previous_version)}). run_id <code>{asText(result.data.run_id)}</code>.
              {result.data.status === 'unchanged' && ' Sem alteração: já era a versão atual.'}
            </Notice>
          )}
          {failed && (
            <>
              <Notice tone="bad">
                Bloqueada pelo gate:{' '}
                <strong>{asList(failedDetails.failed_gates).map(asText).join(', ')}</strong>.
                Production não foi alterado.
              </Notice>
              {regressions.length > 0 && (
                <table>
                  <thead>
                    <tr>
                      <th>Caso</th>
                      <th>Avaliadores falhados</th>
                      <th>Motivo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regressions.map((item) => (
                      <tr key={asText(item.case_id)}>
                        <td><code>{asText(item.case_id)}</code></td>
                        <td>{asList(item.failed_evaluators).map(asText).join(', ')}</td>
                        <td>{asList(item.reasons).map(asText).join(', ') || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
          {result?.ok && <GateTable gates={asList(result.data.gates)} />}

          <h3>Rollback de production (sem avaliação)</h3>
          <form onSubmit={rollback} className="row">
            <label>
              Repor para v{' '}
              <select value={rollbackTo} onChange={(e) => setRollbackTo(e.target.value)}>
                {numbers.map((n) => (
                  <option key={n} value={String(n)}>v{n}</option>
                ))}
              </select>
            </label>
            <button type="submit">Rollback</button>
          </form>

          <h3>Alias não protegido (ex.: staging)</h3>
          <form onSubmit={moveAlias} className="row">
            <label>
              Alias{' '}
              <input value={alias} onChange={(e) => setAlias(e.target.value)} maxLength={64} />
            </label>
            <label>
              Versão{' '}
              <select value={aliasVersion} onChange={(e) => setAliasVersion(e.target.value)}>
                {numbers.map((n) => (
                  <option key={n} value={String(n)}>v{n}</option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={!alias.trim()}>Mover alias</button>
          </form>
        </>
      )}
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <h3>Timeline de auditoria</h3>
      {timeline.length === 0 ? (
        <p className="muted">Sem eventos.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Quando</th>
              <th>Ação</th>
              <th>Quem</th>
              <th>Detalhe</th>
            </tr>
          </thead>
          <tbody>
            {timeline.map((event) => (
              <tr key={asNumber(event.id)}>
                <td>{asText(event.created_at).replace('T', ' ').slice(0, 19)}</td>
                <td>{asText(event.action)}</td>
                <td>{asText(event.actor)}</td>
                <td><code>{asText(JSON.stringify(event.detail ?? {})).slice(0, 140)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
