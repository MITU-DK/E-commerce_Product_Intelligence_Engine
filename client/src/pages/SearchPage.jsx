import { Link } from 'react-router-dom';
import { VisualSearch } from '../components/VisualSearch';
import { Completions, Refinements } from '../components/Discovery';
import { Search, X } from 'lucide-react';
import { useRef, useState } from 'react';
import { CatalogOverview } from '../components/CatalogOverview';
import { ProductRow } from '../components/ProductRow';
import { formatRule } from '../productDisplay';
import { useSearch } from '../hooks/useSearch';
import './search.css';

const examples = ['Laptops under ₹50,000', 'Phones with 8GB RAM', 'Noise cancelling headphones'];

export function SearchPage() {
  const {
    query,
    results,
    filters,
    summary,
    isLoading,
    error,
    run,
    handleSearch,
    handleQueryChange,
    setQuery,
    clearSearch,
  } = useSearch();
  const field = useRef(null);
  const [preference, setPreference] = useState(() => {
    try {
      return sessionStorage.getItem('alternatives') || 'similarity';
    } catch {
      return 'similarity';
    }
  });
  function changePreference(event) {
    const value = event.target.value;
    setPreference(value);
    try {
      if (value === 'similarity') sessionStorage.removeItem('alternatives');
      else sessionStorage.setItem('alternatives', value);
    } catch {
      /* In-memory choice still applies when browser storage is unavailable. */
    }
  }
  function choose(text) {
    setQuery(text);
    field.current.focus();
  }

  return (
    <div className="shop">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1>Product search</h1>
        <Link className="labLink" to="/decide">
          Explore trade-offs →
        </Link>
        <VisualSearch run={run} />
      </div>
      <form onSubmit={handleSearch} role="search" className="searchBox">
        <Search aria-hidden size={21} />
        <input
          ref={field}
          role="combobox"
          aria-expanded="false"
          aria-autocomplete="list"
          aria-controls="suggestions"
          aria-label="Search products"
          value={query}
          maxLength={512}
          placeholder="Product or budget"
          onChange={handleQueryChange}
        />
        <Completions
          key={query}
          query={isLoading || summary?.query === query ? '' : query}
          field={field}
          onPick={(text) => run(text)}
        />
        {query && (
          <button
            type="button"
            aria-label="Clear query"
            onClick={() => {
              clearSearch();
              field.current.focus();
            }}
          >
            <X size={18} />
          </button>
        )}
        <button type="submit" disabled={isLoading || !query.trim()}>
          Search
        </button>
      </form>
      {!summary && (
        <div className="examples">
          <span>Try</span>
          {examples.map((text) => (
            <button key={text} onClick={() => choose(text)}>
              {text}
            </button>
          ))}
        </div>
      )}
      {isLoading && <p role="status">Searching the catalog…</p>}
      {error && <p role="alert">{error}</p>}
      {!summary && !isLoading && <CatalogOverview preference={preference} />}
      {summary && !isLoading && (
        <section aria-label="Search details">
          {summary.scenario && (
            <Link className="labLink" to="/decide" state={{ scenario: summary.scenario }}>
              {results.length ? 'Compare trade-offs' : 'Find a compromise'} with these filters →
            </Link>
          )}
          <div className="summaryLine">
            <h2 aria-live="polite">
              {results.length ? 'Top matches' : 'No matches'} for “{summary.query}”
            </h2>
            <button
              onClick={() => {
                clearSearch();
                field.current.focus();
              }}
            >
              Clear search
            </button>
          </div>
          <p className="subtle">
            {summary.eligible} eligible · <span className="capitalize">{summary.ranking}</span> ·{' '}
            {Math.round(summary.elapsed)} ms
          </p>
          {summary.reason === 'vectors_unavailable' && (
            <p>Semantic search is unavailable. Showing keyword matches.</p>
          )}
          {summary.reason === 'rank_model_unavailable' && (
            <p>The ranking model is unavailable. Showing hybrid matches.</p>
          )}
          {summary.reason === 'reranker_unavailable' && (
            <p>Reranking is unavailable. Showing the first-stage order.</p>
          )}
          {Object.entries(summary.corrections || {}).map(([from, to]) => (
            <p key={from} className="text-sm">
              Interpreted “{from}” as “{to}”
            </p>
          ))}
          <div className="shopRules">
            {Object.keys(filters)
              .filter((k) => !k.endsWith('_exclusive'))
              .map((k) => (
                <span key={k}>{formatRule(k, filters)}</span>
              ))}
            {summary.preferences?.map((term, i) => (
              <span key={i}>Preferred · {term}</span>
            ))}
          </div>
          {summary.ranking === 'visual' ? (
            <p className="mb-5">Matched photo to catalog descriptions · Images stay local.</p>
          ) : (
            <Refinements summary={summary} results={results} run={run} />
          )}
          {!results.length && <p>Try a higher budget or remove a requirement.</p>}
          {results.length > 0 && (
            <label className="flex flex-wrap items-center gap-2 pb-4 text-sm">
              Rank alternatives by
              <select
                className="border border-black/30 p-2 rounded-md bg-white"
                value={preference}
                onChange={changePreference}
              >
                <option value="similarity">Closest match</option>
                <option value="price">Prefer lower price</option>
                <option value="rating">Prefer higher rating</option>
                <option value="brand">Prefer the same brand</option>
              </select>
              <span className="text-ink-light">For this tab only</span>
            </label>
          )}
          <div className="cards">
            {results.map((product) => (
              <ProductRow
                preference={preference}
                key={product.id}
                product={product}
                query={summary.query}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
