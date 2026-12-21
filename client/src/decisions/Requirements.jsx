import { Lock, LockOpen, X } from 'lucide-react';
import { formatRule } from '../productDisplay';
import { fields, initial, ops, preset, templates } from './model.js';

export function Requirements({ s, change, data }) {
  const keys = Object.keys(s.goals);
  const available = Object.keys(fields).filter((k) => !keys.includes(k));
  function update(k, patch) {
    const goals = { ...s.goals };
    if (patch) goals[k] = { ...goals[k], ...patch };
    else delete goals[k];
    change({ ...s, goals, selected: null });
  }
  return (
    <section className="requirements">
      <div className="line">
        <h2>Requirements</h2>
        <select aria-label="Category" value={s.category} onChange={(e) => change(preset(e.target.value))}>
          {[...new Set([...Object.keys(templates), s.category])].map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>
      <p>Lock must-haves. Set the importance of everything else from 1 to 10.</p>
      {Object.keys(s.fixed || {})
        .filter((k) => !k.endsWith('_exclusive'))
        .map((k) => (
          <strong key={k}>Fixed · {formatRule(k, s.fixed)} </strong>
        ))}
      {keys.map((k) => {
        const g = s.goals[k],
          [label, unit] = fields[k];
        return (
          <div key={k} className="constraint">
            <div className="line">
              <label htmlFor={k}>
                {label} {unit}
              </label>
              <button
                aria-label={(g.locked ? 'Locked' : 'Flexible') + ' · Lock ' + label}
                aria-pressed={g.locked}
                onClick={() => update(k, { locked: !g.locked })}
              >
                {g.locked ? <Lock size={14} /> : <LockOpen size={14} />}
                {g.locked ? 'Locked' : 'Flexible'}
              </button>
              {!g.locked && keys.length > 1 && (
                <button aria-label={'Remove ' + label} onClick={() => update(k, null)}>
                  <X size={15} />
                </button>
              )}
            </div>
            {k === 'display' ? (
              <select id={k} value={g.target} onChange={(e) => update(k, { target: e.target.value })}>
                {['OLED', 'IPS', 'AMOLED', 'LCD', 'VA', 'TN'].map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
            ) : (
              <div className="line">
                <select
                  aria-label={label + ' operator'}
                  value={g.op}
                  onChange={(e) => update(k, { op: e.target.value })}
                >
                  {Object.entries(ops).map(([v, symbol]) => (
                    <option key={v} value={v}>
                      {symbol}
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  min="0"
                  step="any"
                  max={{ rating: 5, performance: 100 }[k] ?? 1e9}
                  id={k}
                  value={g.target}
                  onChange={(e) =>
                    update(k, { target: e.target.value === '' ? '' : Number(e.target.value) })
                  }
                />
              </div>
            )}
            {!g.locked && (
              <div className="line">
                <span>Priority</span>
                <input
                  type="range"
                  aria-label={label + ' priority'}
                  min="1"
                  max="10"
                  value={g.priority}
                  onChange={(e) => update(k, { priority: Number(e.target.value) })}
                />
                <b>{g.priority}</b>
              </div>
            )}
            {data && (
              <small>
                {data.blocked[k] || 0} excluded · {data.unknown[k] || 0} missing {label.toLowerCase()}
              </small>
            )}
          </div>
        );
      })}
      {available.length > 0 && (
        <select
          aria-label="Add requirement"
          value=""
          onChange={(e) => update(e.target.value, initial(e.target.value, s.category))}
        >
          <option disabled value="">
            + Add requirement
          </option>
          {available.map((k) => (
            <option key={k} value={k}>
              {fields[k][0]}
            </option>
          ))}
        </select>
      )}
    </section>
  );
}
