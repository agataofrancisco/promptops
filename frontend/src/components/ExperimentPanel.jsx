import { useEffect, useState } from 'react';
import { asList, asNumber, asObject, asText, formatInterval, formatPercent } from '../safe.js';
import Notice from './Notice.jsx';
import GateTable from './GateTable.jsx';

export default function ExperimentPanel({ api, hasToken, promptId }) {
  const [experiments, setExperiments] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [selected, setSelected] = useState(null);
  const [results, setResults] = useState(null);
  const [message, setMessage] = useState(null);
  const [kind, setKind] = useState('offline');
  const [datasetId, setDatasetId] = useState('');
  const [versions, setVersions] = useState('1,2');
  const [allowDiff, setAllowDiff] = useState(false);
  const [control, setControl] = useState('1');
  const [treatment, setTreatment] = useState('2');
  const [percent, setPercent] = useState('10');
  const [baseline, setBaseline] = useState('0.6');
  const [mde, setMde] = useState('0.05');

  const reload = () => {
    if (!hasToken || promptId === null) return;
    api
      .get(`/experiments?prompt_id=${promptId}`)
      .then((data) => setExperiments(asList(data)))
      .catch((err) => setMessage({ tone: 'bad', text: asText(err.message) }));
  };

  useEffect(() => {
    reload();
    setSelected(null);
    setResults(null);
    if (hasToken) {
      api.get('/datasets').then((data) => {
        const list = asList(data);
        setDatasets(list);
        if (list.length > 0) setDatasetId(String(list[0].id));
      }).catch(() => setDatasets([]));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, hasToken, promptId]);

  async function loadResults(experiment) {
    setSelected(experiment);
    setMessage(null);
    try {
      setResults(await api.get(`/experiments/${experiment.id}/results`));
    } catch (err) {
      setResults(null);
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  async function create(event) {
    event.preventDefault();
    setMessage(null);
    try {
      let body;
      if (kind === 'offline') {
        body = {
          kind: 'offline',
          prompt_id: promptId,
          dataset_id: Number(datasetId),
          version_numbers: versions.split(',').map((v) => Number(v.trim())).filter((n) => n > 0),
          allow_settings_diff: allowDiff,
        };
      } else {
        body = {
          kind: 'online',
          prompt_id: promptId,
          version_control: Number(control),
          version_treatment: Number(treatment),
          treatment_percent: Number(percent),
          baseline_rate: Number(baseline),
          mde_abs: Number(mde),
        };
      }
      const created = await api.post('/experiments', body);
      setMessage({ tone: 'good', text: `Experiência ${asText(created.id)} criada (${asText(created.kind)}).` });
      reload();
    } catch (err) {
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  async function runOffline() {
    try {
      setMessage(null);
      await api.post(`/experiments/${selected.id}/run`);
      await loadResults(selected);
      reload();
    } catch (err) {
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  async function stop() {
    try {
      await api.post(`/experiments/${selected.id}/stop`);
      setMessage({ tone: 'warn', text: 'Kill switch ativo: só o controlo é servido.' });
      await loadResults(selected);
      reload();
    } catch (err) {
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}` });
    }
  }

  if (!hasToken) return <Notice tone="warn">Introduza um token demo no topo.</Notice>;
  if (promptId === null) return <Notice tone="warn">Escolha um prompt no separador Prompts.</Notice>;

  return (
    <div className="grid">
      <aside>
        <section className="panel">
          <h2>Experiências</h2>
          <div className="list">
            {experiments.map((item) => (
              <button
                key={item.id}
                type="button"
                className={selected?.id === item.id ? 'active' : ''}
                onClick={() => loadResults(item)}
              >
                #{asText(item.id)} {asText(item.name)} · {asText(item.kind)} · {asText(item.status)}
              </button>
            ))}
            {experiments.length === 0 && <p className="muted">Ainda não há experiências.</p>}
          </div>
        </section>
        <section className="panel">
          <h2>Nova experiência</h2>
          <form onSubmit={create}>
            <div className="row">
              <label>
                Tipo{' '}
                <select value={kind} onChange={(e) => setKind(e.target.value)}>
                  <option value="offline">offline (dataset congelado)</option>
                  <option value="online">online (A/B)</option>
                </select>
              </label>
            </div>
            {kind === 'offline' ? (
              <>
                <div className="row">
                  <label>
                    Dataset{' '}
                    <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)}>
                      {datasets.map((item) => (
                        <option key={item.id} value={String(item.id)}>
                          {asText(item.name)}@{asText(item.version)}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="row">
                  <label>
                    Versões (ex.: 1,2){' '}
                    <input value={versions} onChange={(e) => setVersions(e.target.value)} />
                  </label>
                </div>
                <div className="row">
                  <label>
                    <input type="checkbox" checked={allowDiff} onChange={(e) => setAllowDiff(e.target.checked)} />{' '}
                    Permitir diferença de settings
                  </label>
                </div>
              </>
            ) : (
              <>
                <div className="row">
                  <label>Controlo v{' '}<input size={3} value={control} onChange={(e) => setControl(e.target.value)} /></label>
                  <label>Tratamento v{' '}<input size={3} value={treatment} onChange={(e) => setTreatment(e.target.value)} /></label>
                </div>
                <div className="row">
                  <label>% tratamento <input size={4} value={percent} onChange={(e) => setPercent(e.target.value)} /></label>
                  <label>Taxa base <input size={4} value={baseline} onChange={(e) => setBaseline(e.target.value)} /></label>
                  <label>MDE <input size={4} value={mde} onChange={(e) => setMde(e.target.value)} /></label>
                </div>
              </>
            )}
            <button type="submit" className="primary">Criar</button>
          </form>
        </section>
      </aside>
      <section>
        {message && <Notice tone={message.tone}>{message.text}</Notice>}
        {selected === null && <p className="muted">Escolha uma experiência para ver os resultados.</p>}
        {selected !== null && results !== null && asText(results.kind) === 'offline' && (
          <OfflineResults
            experiment={selected}
            payload={asObject(results.results)}
            onRun={runOffline}
          />
        )}
        {selected !== null && results !== null && asText(results.kind) !== 'offline' && (
          <OnlineResults payload={results} canStop={selected.status === 'running'} onStop={stop} />
        )}
      </section>
    </div>
  );
}

function OfflineResults({ experiment, payload, onRun }) {
  const runs = asList(payload.runs);
  const comparisons = asList(payload.comparisons);
  return (
    <section className="panel">
      <h2>Experiência offline #{asText(experiment.id)}</h2>
      {runs.length === 0 ? (
        <>
          <p className="muted">Ainda não foi executada.</p>
          <button type="button" className="primary" onClick={onRun}>Executar avaliação</button>
        </>
      ) : (
        <>
          <p className="muted">
            Dataset {asText(asObject(payload.dataset).name)}@{asText(asObject(payload.dataset).version)} ·{' '}
            {asNumber(asObject(payload.dataset).cases)} casos · mesmo modelo e settings (ou permissão explícita).
          </p>
          <table>
            <thead>
              <tr>
                <th>Versão</th>
                <th className="num">Taxa de aprovação</th>
                <th className="num">Latência p95 (ms, sintética)</th>
                <th className="num">Custo/caso (USD, sintético)</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => {
                const summary = asObject(run.summary);
                return (
                  <tr key={asText(run.version)}>
                    <td>v{asText(run.version)}</td>
                    <td className="num">{formatPercent(summary.pass_rate)}</td>
                    <td className="num">{asNumber(summary.latency_p95_ms).toFixed(1)}</td>
                    <td className="num">{asNumber(summary.cost_per_case_usd).toFixed(6)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {comparisons.map((item) => {
            const report = asObject(item.report);
            const regressions = asList(report.regressions);
            return (
              <div key={asText(item.candidate_version)}>
                <h3>
                  v{asText(item.baseline_version)} → v{asText(item.candidate_version)}:{' '}
                  {report.critical_failed === true ? (
                    <span className="fail">bloqueado</span>
                  ) : (
                    <span className="ok">aprovado nos gates críticos</span>
                  )}
                </h3>
                <GateTable gates={asList(report.gates)} />
                {regressions.length > 0 && (
                  <p className="muted">
                    Casos regredidos: {asNumber(regressions.length)} · exemplos:{' '}
                    {regressions.slice(0, 5).map((r) => asText(r.case_id)).join(', ')}
                  </p>
                )}
              </div>
            );
          })}
          <p className="muted">Resultados de modo mock (sintético): não medem um LLM real.</p>
        </>
      )}
    </section>
  );
}

function OnlineResults({ payload, canStop, onStop }) {
  const variants = asList(payload.variants);
  const decision = asObject(payload.decision);
  const winner = decision.winner_version;
  const difference = asObject(payload.difference);
  return (
    <section className="panel">
      <h2>A/B online #{asText(payload.experiment_id)} · {asText(payload.status)}</h2>
      <table>
        <thead>
          <tr>
            <th>Braço</th>
            <th className="num">Exposições</th>
            <th className="num">Feedback (consentido)</th>
            <th className="num">Taxa +</th>
            <th>IC 95 %</th>
            <th className="num">Latência média (ms)</th>
            <th className="num">Custo médio (USD)</th>
          </tr>
        </thead>
        <tbody>
          {variants.map((variant) => (
            <tr key={asText(variant.index)}>
              <td>v{asText(variant.version)} ({asText(variant.role)})</td>
              <td className="num">{asNumber(variant.exposures)}</td>
              <td className="num">{asNumber(variant.feedback_n)}</td>
              <td className="num">{formatPercent(variant.rate)}</td>
              <td>{formatInterval(variant.rate_ci)}</td>
              <td className="num">{asNumber(variant.mean_latency_ms).toFixed(1)}</td>
              <td className="num">{asNumber(variant.mean_cost_usd).toFixed(4)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        Diferença (tratamento − controlo): {asNumber(difference.estimate).toFixed(3)} IC {formatInterval(difference.ci)}
      </p>
      {decision.insufficient_sample_size === true && (
        <Notice tone="warn">
          <strong>insufficient_sample_size</strong>: sem vencedor. Mínimo por braço: {asNumber(decision.min_n_per_arm)}.
          {asList(decision.reasons).length > 0 && <> {asList(decision.reasons).map(asText).join('; ')}.</>}
        </Notice>
      )}
      {decision.insufficient_sample_size !== true && winner === null && (
        <Notice tone="warn">Sem vencedor: o intervalo inclui zero.</Notice>
      )}
      {winner !== null && winner !== undefined && (
        <Notice tone="good">Vencedor com amostra suficiente: v{asText(winner)}.</Notice>
      )}
      {canStop && (
        <div className="row">
          <button type="button" className="primary" onClick={onStop}>Parar experiência (kill switch)</button>
        </div>
      )}
      <p className="muted">{asText(payload.warning)}</p>
    </section>
  );
}
