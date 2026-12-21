import { useLocation } from 'react-router-dom';
import { Frontier } from '../decisions/Frontier';
import { Pick } from '../decisions/Pick';
import { Requirements } from '../decisions/Requirements';
import { describe, fields, money } from '../decisions/model.js';
import { useDecision } from '../decisions/useDecision.js';
import './decisions.css';

export function Decisions() {
  const location = useLocation();
  const { s, response, current, data, best, item, previous, saved, pin, change, apply, undo, reset } =
    useDecision(location.state?.scenario);
  return (
    <div className="decide">
      <div className="line">
        <h1>Decision lab</h1>
        <button
          disabled={!previous}
          onClick={undo}
        >
          Undo
        </button>
        <button onClick={reset}>Reset</button>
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
