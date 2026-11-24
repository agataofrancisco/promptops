import { useState } from 'react';
import { asText, parseJson } from '../safe.js';
import Notice from './Notice.jsx';

const DEFAULT_VARIABLES = [
  { name: 'intent', type: 'string', required: true },
  { name: 'customer_message', type: 'string', required: true },
  { name: 'order_status', type: 'string', required: false },
];

const DEFAULT_TEMPLATE = [
  'Es o assistente de apoio de uma loja online fictícia.',
  'Responde apenas com JSON {"intent", "order_id", "status"} quando a mensagem pedir o estado de uma encomenda.',
  'Cita sempre a fonte da FAQ com [FAQ:<fonte>] quando respondes a perguntas gerais.',
  'Intencao: {{ intent }}',
  'Mensagem do cliente: {{ customer_message }}',
  '{% if order_status %}Estado no sistema: {{ order_status }}{% endif %}',
].join('\n');

export default function VersionEditor({ api, promptId, onSaved }) {
  const [template, setTemplate] = useState(DEFAULT_TEMPLATE);
  const [variables, setVariables] = useState(JSON.stringify(DEFAULT_VARIABLES, null, 2));
  const [settings, setSettings] = useState('{"temperature": 0, "max_tokens": 300}');
  const [model, setModel] = useState('synthetic-mock-1');
  const [override, setOverride] = useState('');
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  async function save(event) {
    event.preventDefault();
    setMessage(null);
    const parsedVariables = parseJson(variables, null);
    const parsedSettings = parseJson(settings, null);
    const settingsOk = parsedSettings !== null && typeof parsedSettings === 'object' && !Array.isArray(parsedSettings);
    if (!Array.isArray(parsedVariables) || !settingsOk) {
      setMessage({ tone: 'bad', text: 'Variáveis (lista) e settings (objeto) têm de ser JSON válido.' });
      return;
    }
    setBusy(true);
    try {
      const body = { template, variables: parsedVariables, model, settings: parsedSettings };
      if (override.trim()) body.pii_override_reason = override.trim();
      const created = await api.post(`/prompts/${promptId}/versions`, body);
      setMessage({ tone: 'good', text: `Versão v${asText(created.number)} criada (imutável).` });
      onSaved();
    } catch (err) {
      const findings = Array.isArray(err.details?.findings) ? err.details.findings.length : 0;
      const extra = findings ? ` Achados de PII: ${findings} (valores não são mostrados).` : '';
      setMessage({ tone: 'bad', text: `${asText(err.code)}: ${asText(err.message)}.${extra}` });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h2>Nova versão (imutável)</h2>
      <form onSubmit={save}>
        <label className="muted" htmlFor="tpl">Template (Jinja2 em sandbox)</label>
        <textarea id="tpl" value={template} onChange={(event) => setTemplate(event.target.value)} />
        <div className="row">
          <label>
            Modelo{' '}
            <input value={model} onChange={(event) => setModel(event.target.value)} />
          </label>
        </div>
        <label className="muted" htmlFor="vars">Variáveis tipadas (JSON)</label>
        <textarea
          id="vars"
          value={variables}
          onChange={(event) => setVariables(event.target.value)}
          style={{ minHeight: 90 }}
        />
        <label className="muted" htmlFor="sett">Settings (JSON)</label>
        <textarea
          id="sett"
          value={settings}
          onChange={(event) => setSettings(event.target.value)}
          style={{ minHeight: 60 }}
        />
        <div className="row">
          <label>
            Override de PII (opcional, fica auditado){' '}
            <input value={override} onChange={(event) => setOverride(event.target.value)} maxLength={500} />
          </label>
        </div>
        <div className="row">
          <button type="submit" className="primary" disabled={busy}>
            Guardar nova versão
          </button>
        </div>
      </form>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
    </section>
  );
}
