import { useState, useEffect } from 'react';
import { useLocation, Link } from 'react-router-dom';
import { Lock, LockOpen, X } from 'lucide-react';
import { request } from '../api';
import { formatRule } from '../productDisplay';
import { ProductImage } from '../components/ProductImage';
import { useCompare } from '../hooks/useCompare';
import './decisions.css';

const fields = {
  price: ['Price', '₹', 'max', 50000, 7],
  ram: ['RAM', 'GB', 'min', 16, 5],
  weight: ['Weight', 'g', 'max', 1300, 4],
  display: ['Panel', '', 'eq', 'OLED', 3],
  storage: ['Storage', 'GB', 'min', 512, 5],
  rating: ['Rating', '/ 5', 'min', 4, 4],
  runtime: ['Battery life', 'hours', 'min', 10, 5],
  battery: ['Battery', 'mAh', 'min', 5000, 5],
  performance: ['Spec score', '/ 100', 'min', 70, 4],
};
const templates = {
  laptop: ['price', 'ram', 'weight', 'display'],
  phone: ['price', 'ram', 'battery'],
  headphone: ['price', 'rating'],
};
const ops = { min: '≥', max: '≤', gt: '>', lt: '<', eq: '=' };
function initial(k, category) {
  const [, , op, value, priority] = fields[k];
  const target =
    { phone: { price: 18000, ram: 8, storage: 128, weight: 200 }, headphone: { price: 3000, weight: 250 } }[
      category
    ]?.[k] ?? value;
  return { op, target, priority, locked: k === 'ram' };
}
function preset(category) {
  return { category, goals: Object.fromEntries(templates[category].map((k) => [k, initial(k, category)])) };
}
const money = (n) => '₹' + n.toLocaleString('en-IN');
function fmt(k, n) {
  if (n == null) return 'Unverified';
  return k === 'price' ? money(n) : [n, fields[k][1]].join(' ').trim();
}
const rule = (k, g) => fields[k][0] + ' ' + ops[g.op] + ' ' + fmt(k, g.target);
const describe = (edits) =>
  Object.entries(edits)
    .map(([k, g]) => (g ? rule(k, g) : 'Any panel'))
    .join(' · ');
function Requirements({ s, change, data }) {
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
function Frontier({ points, goals, choose, id }) {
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
function Pick({ item, best, s, version, change }) {
  const { isSelected, addToCompare, removeFromCompare, selectedProducts } = useCompare();
  const selected = isSelected(item.id);
  const other = item.id !== best.id;
  const move = item.switch;
  const stale = selectedProducts.some((p) => p.version !== version);
  return (
    <section className="pick">
      <div className="line">
        <strong>
          {other
            ? 'Selected alternative'
            : Object.keys(item.edits).length
              ? 'Closest fit'
              : 'Best exact fit'}
        </strong>
        <span>
          {item.product.specs.source
            ? item.product.specs.source + ' · Historical price'
            : item.product.specs.seller || 'Catalog price'}
        </span>
      </div>
      <div className="item">
        <div>
          <ProductImage key={item.id} product={item.product} />
        </div>
        <div>
          <h2>{item.name}</h2>
          <b>{money(item.values.price)}</b>
          {other && (
            <p>
              {item.priceDelta
                ? money(Math.abs(item.priceDelta)) + (item.priceDelta > 0 ? ' more' : ' less')
                : 'Same price'}{' '}
              vs. {best.name}
            </p>
          )}
        </div>
      </div>
      <dl>
        {Object.entries(s.goals).map(([k, g]) => (
          <div key={k} className={k in item.edits ? 'miss' : ''}>
            <dt>{fields[k][0]}</dt>
            <dd>{fmt(k, item.values[k])}</dd>
            <dd className="target">
              Goal {ops[g.op]} {fmt(k, g.target)}
            </dd>
          </div>
        ))}
      </dl>
      {Object.keys(item.edits).length > 0 && (
        <p className="explain">
          {Object.keys(item.edits)
            .map((k) => {
              const g = s.goals[k];
              if (!g) return null;
              if (k === 'display')
                return item.values[k]
                  ? item.values[k] + ' instead of ' + g.target
                  : g.target + ' unverified';
              const delta = item.values[k] - g.target;
              return delta === 0
                ? fields[k][0] + ' equals the strict limit'
                : fields[k][0] +
                    ' ' +
                    fmt(k, Number(Math.abs(delta).toFixed(4))) +
                    (delta > 0 ? ' above' : ' below') +
                    ' target';
            })
            .filter(Boolean)
            .join(' · ')}
        </p>
      )}
      {other &&
        (move ? (
          <button
            onClick={() =>
              change({
                ...s,
                selected: null,
                goals: { ...s.goals, [move.key]: { ...s.goals[move.key], priority: move.priority } },
              })
            }
          >
            Make this first · Set {fields[move.key][0]} priority to {move.priority}
          </button>
        ) : (
          <p>No single priority change puts this offer first.</p>
        ))}
      <div className="line">
        {other && <button onClick={() => change({ ...s, selected: null })}>Back to top pick</button>}
        {stale ? (
          <Link to="/compare">Clear older comparison</Link>
        ) : (
          <button
            onClick={() =>
              selected
                ? removeFromCompare(item.id)
                : addToCompare({
                    ...item.product,
                    id: item.id,
                    version,
                    offers: item.product.offers,
                    offerBasis: item.product.offer_basis,
                  })
            }
          >
            {selected ? 'Remove from compare' : '+ Compare'}
          </button>
        )}
      </div>
    </section>
  );
}
export function Decisions() {
  const location = useLocation();
  const [s, set] = useState(() => location.state?.scenario || preset('laptop'));
  const [response, receive] = useState(null);
  const [previous, undo] = useState(null);
  const [saved, pin] = useState(null);
  const current = response?.input === s ? response : null;
  const data = current?.error || response?.input.category !== s.category ? null : response?.data;
  const best = data?.options[0];
  const item = data?.options.find((o) => o.id === s.selected) || best;
  function change(next) {
    undo({ ...s, version: s.version || data?.version });
    set({ ...next, version: next.version || s.version || data?.version });
  }
  useEffect(() => {
    const controller = new AbortController();
    const t = setTimeout(async () => {
      try {
        if (Object.values(s.goals).some((g) => g.target === '' || g.target < 0))
          throw new Error('Enter a valid target for each requirement.');
        const value = await request('decisions', { json: s, signal: controller.signal });
        if (!controller.signal.aborted) receive({ input: s, data: value });
      } catch (e) {
        if (!controller.signal.aborted) receive({ input: s, error: e.message });
      }
    }, 180);
    return () => {
      clearTimeout(t);
      controller.abort();
    };
  }, [s]);
  function apply(edits) {
    const goals = { ...s.goals, ...edits };
    for (const k in goals) if (!goals[k]) delete goals[k];
    change({ ...s, selected: null, goals });
  }
  return (
    <div className="decide">
      <div className="line">
        <h1>Decision lab</h1>
        <button
          disabled={!previous}
          onClick={() => {
            set(previous);
            undo(null);
          }}
        >
          Undo
        </button>
        <button
          onClick={() => {
            set(preset(s.category in templates ? s.category : 'laptop'));
            undo(null);
            pin(null);
          }}
        >
          Reset
        </button>
      </div>
      <p>See what fits, which requirements rule offers out, and what a small change buys you.</p>
      <a className="jump" href="#picks">
        Jump to results ↓
      </a>
      <div className="labGrid">
        <Requirements s={s} change={change} data={current?.data} />
        <div id="picks" className="decisionResults" aria-busy={!current} inert={!current}>
          {current?.error && (
            <p role="alert">{current.error} Check the limits or reset to load the current catalog.</p>
          )}
          <div role="status">
            {data ? (
              <div className="counts">
                {[
                  [data.scoped, 'Offers'],
                  [data.exact, 'Exact fits'],
                  [data.feasible, 'Eligible'],
                  [data.frontierSize, 'Pareto options'],
                ].map(([v, k]) => (
                  <div key={k}>
                    <b>{v.toLocaleString('en-IN')}</b>
                    {k}
                  </div>
                ))}
              </div>
            ) : !current ? (
              'Checking offers…'
            ) : null}
          </div>
          {data && (
            <>
              {item ? (
                <Pick {...{ item, best, s, change }} version={data.version} />
              ) : (
                <section>
                  <h2>No eligible offers</h2>
                  <p>
                    Unlock a requirement to consider alternatives. Remove a numeric field if its values are
                    missing. Fixed search filters stay in place until you reset.
                  </p>
                </section>
              )}
              {data.relaxations.length > 0 && (
                <section className="moves">
                  <h2>{data.exact ? 'Expand your options' : 'Smallest changes'}</h2>
                  <p>
                    Choose a change to see the exact matches it would allow. Locked requirements stay in
                    place.
                  </p>
                  {data.relaxations.map(({ edits, matches, example }) => (
                    <button key={JSON.stringify(edits)} onClick={() => apply(edits)}>
                      <span>
                        {describe(edits)}
                        <small>{example}</small>
                      </span>
                      <b>
                        {matches} {matches === 1 ? 'fit' : 'fits'} →
                      </b>
                    </button>
                  ))}
                </section>
              )}
              <Frontier
                points={data.points}
                goals={response.input.goals}
                choose={(selected) => change({ ...s, selected })}
                id={item?.id}
              />
              <section>
                <div className="line">
                  <h2>Compare scenarios</h2>
                  <button
                    onClick={() => pin({ s: { ...s, version: data.version }, best, count: data.exact })}
                  >
                    {saved ? 'Replace A' : 'Save as A'}
                  </button>
                </div>
                {saved && saved.s.version === data.version ? (
                  <>
                    <div className="scenarios">
                      {[saved, { s, best, count: data.exact }].map((a, i) => (
                        <div key={i}>
                          <strong>
                            {i ? 'B · Current' : 'A · Saved'} · {a.count} exact
                          </strong>
                          <p>
                            {a.s.category} · {describe(a.s.goals)}
                          </p>
                          <p>
                            {Object.entries(a.s.goals)
                              .map(([k, g]) => fields[k][0] + ' ' + (g.locked ? 'locked' : g.priority))
                              .join(' · ')}
                          </p>
                          {a.best ? money(a.best.values.price) + ' · ' + a.best.name : 'No pick'}
                        </div>
                      ))}
                    </div>
                    <button onClick={() => change(saved.s)}>Restore A</button>
                  </>
                ) : (
                  <p>Save this setup, then edit a goal to compare both picks here.</p>
                )}
              </section>
              <details>
                <summary>How are offers ranked?</summary>
                <p>
                  Counts refer to offers, including multiple sellers. Exclusions overlap. Missing numeric
                  values and failed locks disqualify offers. A missing or different panel costs its full
                  priority if flexible. Other misses cost their relative distance from the target times
                  priority. Lower totals win, then fewer misses, lower price and objective order. Spec score
                  is a source rating, not a speed test. Battery life uses listed hours. Battery capacity is
                  measured in mAh.
                </p>
              </details>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
