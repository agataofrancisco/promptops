import { asList, asNumber, asText } from '../safe.js';

// Tabela de gates da biblioteca RegressionGuard (ok / FALHOU / n/a).
export default function GateTable({ gates }) {
  const rows = asList(gates);
  if (rows.length === 0) return null;
  return (
    <table>
      <thead>
        <tr>
          <th>Gate</th>
          <th>Severidade</th>
          <th className="num">Valor</th>
          <th className="num">Limite</th>
          <th>Estado</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((gate) => {
          const state = gate.passed === true ? 'ok' : gate.passed === false ? 'FALHOU' : 'n/a';
          const cls = gate.passed === true ? 'ok' : gate.passed === false ? 'fail' : 'muted';
          return (
            <tr key={asText(gate.name)}>
              <td>{asText(gate.name)}</td>
              <td>{asText(gate.severity)}</td>
              <td className="num">{gate.value === null || gate.value === undefined ? '—' : asNumber(gate.value).toFixed(3)}</td>
              <td className="num">{asNumber(gate.threshold).toFixed(3)}</td>
              <td className={cls}>{state}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
