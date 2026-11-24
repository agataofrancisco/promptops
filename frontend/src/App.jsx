import { useMemo, useState } from 'react';
import { createApi } from './api.js';
import PromptPanel from './components/PromptPanel.jsx';
import ExperimentPanel from './components/ExperimentPanel.jsx';

const TABS = [
  { id: 'prompts', label: 'Prompts' },
  { id: 'experiments', label: 'Experiências' },
];

export default function App() {
  const [token, setToken] = useState('');
  const [tab, setTab] = useState('prompts');
  const [promptId, setPromptId] = useState(null);
  const api = useMemo(() => createApi(token.trim()), [token]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">PromptOps <span className="badge">demo sintética</span></div>
        <label className="token">
          Token demo
          <input
            type="password"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            placeholder="Bearer (só em memória)"
            autoComplete="off"
          />
        </label>
      </header>
      <nav className="tabs" aria-label="Secções">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={tab === item.id ? 'tab active' : 'tab'}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      <main>
        {tab === 'prompts' ? (
          <PromptPanel api={api} hasToken={Boolean(token.trim())} promptId={promptId} onSelect={setPromptId} />
        ) : (
          <ExperimentPanel api={api} hasToken={Boolean(token.trim())} promptId={promptId} />
        )}
      </main>
      <footer className="footer">
        Dados e modelo sintéticos. Os números não medem um LLM real.
      </footer>
    </div>
  );
}
