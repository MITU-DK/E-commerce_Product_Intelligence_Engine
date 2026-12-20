import { formatRule as rule } from '../productDisplay';
import { request } from '../api';
import { useState } from 'react';
import './DebuggerPage.css';

const examples = [
  'Laptop under ₹60,000',
  'Laptop excluding HP, preferably Lenovo, under 60k',
  'Laptop under ₹400',
];
const stages = [
  ['keyword', 'Keyword', 'BM25'],
  ['dense', 'Semantic', 'Cosine similarity'],
  ['hybrid', 'Hybrid', 'Reciprocal rank fusion'],
  ['reranked', 'Reranked', 'Cross-encoder logit'],
];

function Inspector({ data, selected }) {
  const item = data.products[selected];
  const positions = stages.slice(0, data.rerank ? 4 : 3).map(([key, label, metric]) => {
    const rank = data.ranks[key].findIndex((row) => row.id === selected) + 1;
    return {
      key,
      label,
      metric: data.lambdamart && key === 'reranked' ? 'LambdaMART score' : metric,
      rank,
      score: data.ranks[key][rank - 1]?.score,
    };
  });
  const terms = positions
    .slice(0, 2)
    .filter((p) => p.rank)
    .map((p) => '1/(60 + ' + p.rank + ')');
  return (
    <section className="inspect" aria-live="polite">
      <h2>{item.name}</h2>
      <p>
        {[
          item.brand,
          item.price != null && '₹' + item.price.toLocaleString('en-IN'),
          item.rating != null && item.rating + ' stars',
        ]
          .filter(Boolean)
          .join(' · ')}
      </p>
      <div className="lanes">
        {positions.map((p) => (
          <div key={p.key}>
            <small>{p.metric}</small>
            <strong>{p.rank ? '#' + p.rank + ' · ' + p.score.toFixed(6) : 'Outside pool'}</strong>
          </div>
        ))}
      </div>
      <p>
        Hybrid score = {terms.join(' + ')} = {positions[2].score.toFixed(6)}
      </p>
      {data.rerank && (
        <p>
          {data.lambdamart ? 'LambdaMART' : 'The cross-encoder'} rescored the first{' '}
          {data.ranks.reranked.length} hybrid candidates.
          {positions[3].rank
            ? ' This product went from #' + positions[2].rank + ' to #' + positions[3].rank + '.'
            : ' This product missed the cutoff.'}
        </p>
      )}
    </section>
  );
}

function Trace({ data }) {
  const [selected, select] = useState((data.ranks.reranked[0] || data.ranks.hybrid[0])?.id);
  const rules = Object.keys(data.filters).filter((k) => !k.endsWith('_exclusive'));
  const excluded = data.size - data.eligible;
  const longest = Math.max(...Object.values(data.timings), 0.001);
  return (
    <>
      <div className="traceSummary">
        <h2>“{data.query}”</h2>
        <span>
          {data.eligible.toLocaleString()} of {data.size.toLocaleString()} eligible · {data.elapsed_ms} ms
        </span>
      </div>
      <p>Retrieval text · {data.retrieval_query}</p>
      {data.preferences?.length > 0 && <p>Preferred · {data.preferences.join(', ')}</p>}
      <div className="rules">
        {rules.length ? rules.map((k) => <code key={k}>{rule(k, data.filters)}</code>) : 'No hard filters'}
      </div>
      {excluded > 0 && (
        <details open={!data.eligible}>
          <summary>{excluded.toLocaleString()} excluded by filters</summary>
          <p>Each product counts once, under its first failed rule. One example per rule is shown.</p>
          {Object.entries(data.rejections).map(([key, r]) => (
            <div className="rejection" key={key}>
              <strong>
                {r.count} failed {rule(key, data.filters)}
              </strong>
              <span>
                {r.name} · {r.actual ?? 'Missing value'}
              </span>
            </div>
          ))}
        </details>
      )}
      {selected ? (
        <>
          <p>
            Choose a product to trace its rank across columns. Each column shows up to {data.top_k} results
            from its candidate pool.
          </p>
          <div className="lanes">
            {stages.slice(0, data.rerank ? 4 : 3).map(([key, label]) => (
              <section className="lane" key={key}>
                <h3>
                  {label}
                  <small>{data.ranks[key].length} in pool</small>
                </h3>
                {!data.ranks[key].length && <p>No candidates</p>}
                {data.ranks[key].slice(0, data.top_k).map(({ id }, i) => (
                  <button type="button" key={id} aria-pressed={id === selected} onClick={() => select(id)}>
                    <b>{i + 1}</b>
                    <span>{data.products[id].name}</span>
                  </button>
                ))}
              </section>
            ))}
          </div>
          <Inspector data={data} selected={selected} />
        </>
      ) : (
        <p>No product passed all filters. Try removing a constraint or increasing the budget.</p>
      )}
      <section className="timings">
        <h2>Stage timings</h2>
        {Object.entries(data.timings).map(([stage, ms]) => (
          <div key={stage}>
            <span>{stage}</span>
            <i style={{ width: (100 * ms) / longest + '%' }} />
            <code>{ms} ms</code>
          </div>
        ))}
        <p>Server time includes model loading on a cold run. Shared stages run once.</p>
        <small>Catalog · {data.version}</small>
      </section>
    </>
  );
}

export function DebuggerPage() {
  const [query, setQuery] = useState(examples[0]);
  const [rerank, setRerank] = useState(false);
  const [lambdamart, setLearned] = useState(false);
  const [limit, setLimit] = useState(5);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function run(event) {
    event.preventDefault();
    setData(null);
    setError('');
    setBusy(true);
    try {
      setData(
        await request('search/debug', { json: { query: query.trim(), rerank, lambdamart, top_k: limit } }),
      );
    } catch (error) {
      setError(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="debugger">
      <h1>Search debugger</h1>
      <p>
        Compare ranking methods on one catalog version. Uses local parsing and skips the result cache and
        customer analytics.
      </p>
      <form onSubmit={run}>
        <fieldset disabled={busy}>
          <div className="queryBar">
            <input
              aria-label="Search query"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              maxLength={512}
              required
            />
            <button disabled={!query.trim()} type="submit">
              {busy ? 'Tracing…' : 'Run trace'}
            </button>
          </div>
          <div className="options">
            <label>
              <input
                type="checkbox"
                checked={rerank}
                onChange={(e) => {
                  setRerank(e.target.checked);
                  setLearned(false);
                }}
              />{' '}
              Cross-encoder reranking
            </label>
            <label>
              <input
                type="checkbox"
                checked={lambdamart}
                onChange={(e) => {
                  setLearned(e.target.checked);
                  setRerank(false);
                }}
              />{' '}
              LambdaMART
            </label>
            <label>
              Results per column{' '}
              <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
                {[3, 5, 10, 20].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="examples">
            Try{' '}
            {examples.map((q) => (
              <button type="button" key={q} onClick={() => setQuery(q)}>
                {q}
              </button>
            ))}
          </div>
        </fieldset>
      </form>
      {error && <p role="alert">{error}</p>}
      {busy && <p role="status">Tracing retrieval. The first run may take longer while models load.</p>}
      {data && <Trace data={data} />}
    </div>
  );
}
