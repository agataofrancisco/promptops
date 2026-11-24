import { useCallback, useEffect, useState } from 'react';
import { asList, asObject, asText } from '../safe.js';
import VersionEditor from './VersionEditor.jsx';
import DiffView from './DiffView.jsx';
import PromotionPanel from './PromotionPanel.jsx';
import Notice from './Notice.jsx';

export default function PromptPanel({ api, hasToken, promptId, onSelect }) {
  const [prompts, setPrompts] = useState([]);
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState(null);
  const [newName, setNewName] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const refresh = useCallback(() => setReloadKey((value) => value + 1), []);

  useEffect(() => {
    if (!hasToken) {
      setPrompts([]);
      return;
    }
    api
      .get('/prompts')
      .then((data) => setPrompts(asList(data)))
      .catch((err) => setError(err));
  }, [api, hasToken, reloadKey]);

  useEffect(() => {
    if (!hasToken || promptId === null) {
      setDetail(null);
      return;
    }
    api
      .get(`/prompts/${promptId}`)
      .then((data) => setDetail(asObject(data)))
      .catch((err) => setError(err));
  }, [api, hasToken, promptId, reloadKey]);

  async function createPrompt(event) {
    event.preventDefault();
    setError(null);
    try {
      const created = await api.post('/prompts', { name: newName.trim(), task: 'support_app' });
      setNewName('');
      onSelect(created.id);
      refresh();
    } catch (err) {
      setError(err);
    }
  }

  if (!hasToken) {
    return <Notice tone="warn">Introduza um token demo no topo para ver os prompts.</Notice>;
  }

  const versions = asList(detail?.versions);
  const aliases = asObject(detail?.aliases);

  return (
    <div className="grid">
      <aside>
        <section className="panel">
          <h2>Prompts</h2>
          <div className="list">
            {prompts.map((item) => (
              <button
                key={item.id}
                type="button"
                className={item.id === promptId ? 'active' : ''}
                onClick={() => onSelect(item.id)}
              >
                {asText(item.name)}
              </button>
            ))}
            {prompts.length === 0 && <p className="muted">Ainda não há prompts.</p>}
          </div>
          <form onSubmit={createPrompt}>
            <h3>Novo prompt</h3>
            <input
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
              placeholder="nome"
              required
              maxLength={120}
            />{' '}
            <button type="submit" className="primary" disabled={!newName.trim()}>
              Criar
            </button>
          </form>
        </section>
      </aside>
      <section>
        {error && (
          <Notice tone="bad">
            <strong>{asText(error.code || 'erro')}</strong>: {asText(error.message)}
          </Notice>
        )}
        {detail === null ? (
          <p className="muted">Escolha um prompt.</p>
        ) : (
          <>
            <section className="panel">
              <h2>
                {asText(detail.name)} <span className="muted">({asText(detail.task)})</span>
              </h2>
              <h3>Aliases</h3>
              <table>
                <thead>
                  <tr>
                    <th>Alias</th>
                    <th className="num">Versão</th>
                    <th className="num">Lock</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.keys(aliases).length === 0 && (
                    <tr>
                      <td colSpan={3} className="muted">Sem aliases.</td>
                    </tr>
                  )}
                  {Object.entries(aliases).map(([name, value]) => (
                    <tr key={name}>
                      <td>{asText(name)}</td>
                      <td className="num">v{asText(asObject(value).version_number)}</td>
                      <td className="num">{asText(asObject(value).lock_version)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <h3>Versões</h3>
              <table>
                <thead>
                  <tr>
                    <th>v</th>
                    <th>Modelo</th>
                    <th>Hash</th>
                    <th>Criada por</th>
                  </tr>
                </thead>
                <tbody>
                  {versions.map((version) => (
                    <tr key={asText(version.number)}>
                      <td>v{asText(version.number)}</td>
                      <td>{asText(version.model)}</td>
                      <td>
                        <code>{asText(version.content_hash).slice(0, 12)}</code>
                      </td>
                      <td>{asText(version.created_by)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
            <VersionEditor api={api} promptId={promptId} onSaved={refresh} />
            <DiffView api={api} promptId={promptId} versions={versions} />
            <PromotionPanel
              api={api}
              promptId={promptId}
              versions={versions}
              aliases={aliases}
              onChanged={refresh}
            />
          </>
        )}
      </section>
    </div>
  );
}
