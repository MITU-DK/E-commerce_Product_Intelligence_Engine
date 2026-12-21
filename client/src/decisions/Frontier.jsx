import { useState } from 'react';
import { fields, fmt, money } from './model.js';

export function Frontier({ points, goals, choose, id }) {
  const [axis, set] = useState('');
  const keys = Object.keys(goals).filter((k) => k !== 'price' && k !== 'display');
  const y = keys.includes(axis) ? axis : keys.includes('weight') ? 'weight' : keys[0];
  if (points.length < 2) return null;
  if (!y)
    return (
      <section>
        <h2>Pareto options</h2>
        <select aria-label="Inspect offer" value={id} onChange={(e) => choose(e.target.value)}>
          {points.map((p) => (
            <option key={p.id} value={p.id}>
              {money(p.values.price)} · {p.name}
            </option>
          ))}
        </select>
      </section>
    );
  function scale(key) {
    const numbers = points.map((p) => p.values[key]),
      min = Math.min(...numbers),
      max = Math.max(...numbers);
    return { min, max, at: (p) => (max === min ? 50 : (100 * (p.values[key] - min)) / (max - min)) };
  }
  const xScale = scale('price'),
    yScale = scale(y);
  return (
    <section className="frontier">
      <div className="line">
        <h2>Price vs.</h2>
        <select aria-label="Vertical axis" value={y} onChange={(e) => set(e.target.value)}>
          {keys.map((k) => (
            <option key={k} value={k}>
              {fields[k][0]}
            </option>
          ))}
        </select>
      </div>
      <div className="plot">
        <span>{fmt(y, yScale.max)}</span>
        <span>{fmt(y, yScale.min)}</span>
        <span>{money(xScale.min)}</span>
        <span>{money(xScale.max)}</span>
        {points.map((p) => {
          const title = [p.name, money(p.values.price), fmt(y, p.values[y])].join(' · ');
          return (
            <button
              key={p.id}
              title={title}
              aria-label={title}
              aria-pressed={id === p.id}
              style={{ left: xScale.at(p) + '%', bottom: yScale.at(p) + '%' }}
              onClick={() => choose(p.id)}
            />
          );
        })}
      </div>
      <select aria-label="Inspect offer" value={id} onChange={(e) => choose(e.target.value)}>
        {points.map((p) => (
          <option key={p.id} value={p.id}>
            {money(p.values.price)} · {p.name}
          </option>
        ))}
      </select>
      <p>
        Each dot is a Pareto option. No other eligible offer improves one objective without worsening
        another. Dots may overlap in this view.
      </p>
    </section>
  );
}
