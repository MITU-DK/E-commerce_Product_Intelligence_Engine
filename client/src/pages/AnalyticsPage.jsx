import { request } from '../api';
import { useEffect, useState } from 'react';
import './analytics.css';

const percent = (n, total) => total ? (100 * n / total).toFixed(1) + '%' : '—';
const time = seconds => new Date(seconds * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
const ms = value => value == null ? '—' : value.toLocaleString() + ' ms';

function Volume({ hours }) {
  const [selection, select] = useState(null);
  const peak = Math.max(1, ...hours.map(h => h.searches + h.failures));
  const active = hours[selection ?? hours.length - 1];
  const label = h => `${time(h.start)} – ${time(h.start + 3600)} · ${h.searches} completed, ${h.empty} empty, ${h.failures} failed`;
  return <section className="trend" aria-labelledby="volume-heading">
    <h2 id="volume-heading">Search volume</h2>
    <p className="readout" aria-live="polite">{label(active)}</p>
    <div className="bars">
      {hours.map((hour, i) => <button key={hour.start} type="button" aria-label={label(hour)}
        aria-pressed={active === hour} onFocus={() => select(i)} onMouseEnter={() => select(i)}
        onClick={() => select(i)}>
        <span className="failed" style={{ height: 100 * hour.failures / peak + '%' }} />
        <span className="empty" style={{ height: 100 * hour.empty / peak + '%' }} />
        <span className="found" style={{ height: 100 * (hour.searches - hour.empty) / peak + '%' }} />
      </button>)}
    </div>
    <div className="axis"><span>24h ago</span><span>12h ago</span><span>Now</span></div>
    <div className="legend"><span>Results</span><span>Empty</span><span>Failed</span></div>
  </section>;
}

export const AnalyticsPage = () => {
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState(false);
  const [reload, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const data = await request('search/stats', { signal: controller.signal });
        if (data.hourly?.length !== 24) throw new Error();
        setSnapshot(data);
        setError(false);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    load();
    const timer = setInterval(load, 30000);
    return () => { clearInterval(timer); controller.abort(); };
  }, [reload]);

  const s = snapshot;
  return <div className="analytics">
    <div className="stats-heading">
      <div><h1>Search analytics</h1>
        <p>Last 24 hours{s && ' · Updated ' + time(s.as_of)}</p></div>
      <button type="button" onClick={() => refresh(n => n + 1)}>Refresh</button>
    </div>
    {error && <p role="alert">Couldn’t refresh the report. Check the API connection and retry.</p>}
    {!s && !error && <p role="status">Loading search activity…</p>}
    {s && <>
      <dl>
        <div><dt>Completed</dt><dd>{s.searches.toLocaleString()}</dd></div>
        <div><dt>Empty results</dt><dd>{percent(s.empty_results, s.searches)}</dd></div>
        <div><dt>Cache hits</dt><dd>{percent(s.cache_hits, s.searches)}</dd></div>
        <div><dt>Failed</dt><dd>{s.failures}</dd></div>
      </dl>
      {!s.searches && !s.failures ? <p>No searches recorded yet. <a href="/">Search the catalog</a> to get started.</p> :
        <Volume hours={s.hourly} />}
      <section>
        <h2>Response time</h2>
        <p>Median <b>{ms(s.p50_ms)}</b> · 95th percentile <b>{ms(s.p95_ms)}</b></p>
        <p>Includes query parsing and explanations for up to 1,000 recent completed searches. Sample size {s.latency_samples}.</p>
        {s.methods.length > 0 && <table>
          <thead><tr><th>Ranking</th><th>Searches</th><th>Cache hits</th><th>Mean</th></tr></thead>
          <tbody>{s.methods.map(row => <tr key={row.name}>
            <th scope="row">{row.name}</th><td>{row.searches}</td><td>{row.hits}</td><td>{ms(row.mean_ms)}</td>
          </tr>)}</tbody>
        </table>}
      </section>
      <p>Aggregate counts only. The report stores no query text or user identifiers.</p>
    </>}
  </div>;
};
