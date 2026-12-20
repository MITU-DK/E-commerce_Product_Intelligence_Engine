import { refineSearch } from '../refine';
import { useState, useEffect } from 'react';
import { request } from '../api';

export function Completions({ query, onPick, field }) {
  const [items, setItems] = useState([]);
  const [active, setActive] = useState(-1);
  useEffect(() => {
    const input = field.current;
    const controller = new AbortController();
    if (query.trim().length < 2 || query.length > 100 || document.activeElement !== input) return;
    const timer = setTimeout(async () => {
      try {
        const data = await request('suggest?q=' + encodeURIComponent(query), { signal: controller.signal });
        if (document.activeElement === input && !controller.signal.aborted) setItems(data.items);
      } catch {
        /* Suggestions are optional. */
      }
    }, 180);
    function close() {
      clearTimeout(timer);
      controller.abort();
      setItems([]);
    }
    input.addEventListener('blur', close);
    return () => {
      clearTimeout(timer);
      controller.abort();
      input.removeEventListener('blur', close);
    };
  }, [field, query]);
  useEffect(() => {
    const input = field.current;
    input.setAttribute('aria-expanded', String(Boolean(items.length)));
    if (items[active]) input.setAttribute('aria-activedescendant', 'suggestion-' + active);
    function key(e) {
      if (!items.length) return;
      if (e.key === 'Escape') setItems([]);
      if (e.key === 'Enter') {
        if (items[active]) {
          e.preventDefault();
          onPick(items[active]);
        }
        setItems([]);
      }
      if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
        e.preventDefault();
        setActive(
          active === -1 && e.key === 'ArrowUp'
            ? items.length - 1
            : (active + (e.key === 'ArrowUp' ? -1 : 1) + items.length) % items.length,
        );
      }
    }
    input.addEventListener('keydown', key);
    return () => {
      input.removeEventListener('keydown', key);
      input.removeAttribute('aria-activedescendant');
    };
  }, [items, active, onPick, field]);
  return (
    <ul id="suggestions" role="listbox" aria-label="Suggestions" hidden={!items.length}>
      {items.map((item, i) => (
        <li
          key={item}
          role="option"
          id={'suggestion-' + i}
          aria-selected={i === active}
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            setItems([]);
            onPick(item);
          }}
        >
          {item}
        </li>
      ))}
    </ul>
  );
}

export function Refinements({ summary, results, run }) {
  const { query, selection, facets, history } = summary;
  const [follow, setFollow] = useState('');
  const [limit, setLimit] = useState(selection.max_price ?? '');
  function apply(key, value) {
    const next = { ...selection };
    if (value) next[key] = value;
    else delete next[key];
    run(query, next, history);
  }
  const [problem, setProblem] = useState('');
  function refine(e) {
    e.preventDefault();
    if (!follow.trim()) return;
    try {
      const next = refineSearch(query, selection, follow, results);
      run(next.query, next.selection, [...history, { query, selection }]);
    } catch (error) {
      setProblem(error.message);
    }
  }
  return (
    <div className="refine">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          apply('max_price', limit);
        }}
      >
        {Object.entries(facets)
          .filter(([k, v]) => selection[k] || Object.keys(v).length > 1)
          .map(([key, options]) => (
            <select
              key={key}
              aria-label={key}
              value={selection[key] || ''}
              onChange={(e) => apply(key, e.target.value)}
            >
              <option value="">
                {
                  { brand: 'All brands', category: 'All categories', ram: 'Any RAM', storage: 'Storage' }[
                    key
                  ]
                }
              </option>
              {Object.keys({ ...options, ...(selection[key] ? { [selection[key]]: 0 } : {}) }).map((k) => (
                <option key={k} value={k}>
                  {k} ({options[k] || 0})
                </option>
              ))}
            </select>
          ))}
        <select
          aria-label="Minimum rating"
          value={selection.min_rating || ''}
          onChange={(e) => apply('min_rating', e.target.value)}
        >
          <option value="">Any rating</option>
          {[3, 4, 4.5].map((n) => (
            <option key={n} value={n}>
              {n} stars & up
            </option>
          ))}
        </select>
        <input
          aria-label="Maximum price"
          type="number"
          min="0"
          step="any"
          value={limit}
          onChange={(e) => setLimit(e.target.value)}
          placeholder="Max ₹"
        />
        <button>Apply</button>
        {Object.keys(selection).length > 0 && (
          <button type="button" onClick={() => run(query, {}, history)}>
            Reset filters
          </button>
        )}
      </form>
      {problem && <p role="alert">{problem}</p>}
      <form onSubmit={refine}>
        <input
          aria-label="Refine this search"
          className="grow"
          value={follow}
          onChange={(e) => setFollow(e.target.value)}
          placeholder="Refine this search, e.g. cheaper ones"
          maxLength={512}
        />
        <button disabled={!follow.trim()}>Refine</button>
        {!!history.length && (
          <button
            type="button"
            onClick={() => run(history.at(-1).query, history.at(-1).selection, history.slice(0, -1))}
          >
            Undo
          </button>
        )}
      </form>
    </div>
  );
}
