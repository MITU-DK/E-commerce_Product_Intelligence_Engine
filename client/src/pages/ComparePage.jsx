import { useState } from 'react';
import { useCompare } from '../hooks/useCompare';
import { Link } from 'react-router-dom';

export const ComparePage = () => {
  const { selectedProducts, removeFromCompare, clearCompare } = useCompare();
  const [aiSummary, setAiSummary] = useState(null);
  const [isLoadingSummary, setIsLoadingSummary] = useState(false);
  const [summaryError, setSummaryError] = useState('');

  // All spec rows to display in the comparison table
  const features = [
    { key: 'price',    label: 'Price' },
    { key: 'rating',   label: 'Rating' },
    { key: 'ram',      label: 'RAM' },
    { key: 'storage',  label: 'Storage' },
    { key: 'battery',  label: 'Battery' },
    { key: 'weight',   label: 'Weight' },
    { key: 'category', label: 'Category' },
  ];

  // Look in root product fields first, then inside specs
  const getSpecValue = (product, key) => {
    if (key === 'price') return `₹${Number(product.price).toLocaleString('en-IN')}`;
    if (key === 'rating') return `${product.rating} ⭐`;
    if (product[key] !== undefined && product[key] !== '') return product[key];
    if (product.specs && product.specs[key] !== undefined) return product.specs[key];
    return '—';
  };

  const fetchAiSummary = async () => {
    setIsLoadingSummary(true);
    setSummaryError('');
    setAiSummary(null);
    try {
      const payload = selectedProducts.map((p) => ({
        name: p.name,
        price: p.price,
        rating: p.rating,
        description: p.explanation || '',
        specs: p.specs || {},
      }));

      const response = await fetch('http://localhost:5000/api/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ products: payload }),
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || 'AI comparison failed.');
      }
      const data = await response.json();
      setAiSummary(data.summary);
    } catch (err) {
      setSummaryError(err.message);
    } finally {
      setIsLoadingSummary(false);
    }
  };

  return (
    <div className="flex-1 min-h-screen py-16 px-6">
      <div className="max-w-5xl mx-auto">

        {/* Header */}
        <div className="flex items-start justify-between mb-10 flex-wrap gap-4">
          <div>
            <h1 className="text-4xl font-serif font-extrabold text-ink tracking-tight mb-2">
              Product Comparison
            </h1>
            <p className="text-lg text-ink-light font-sans">
              Compare key features and technical specifications side-by-side.
            </p>
          </div>
          {selectedProducts.length > 0 && (
            <div className="flex gap-3">
              <button
                onClick={fetchAiSummary}
                disabled={isLoadingSummary || selectedProducts.length < 2}
                className="flex items-center gap-2 bg-mint hover:bg-mint-hover disabled:opacity-50 disabled:cursor-not-allowed text-ink font-semibold px-5 py-2.5 rounded-xl shadow-sm transition-all duration-200"
              >
                {isLoadingSummary ? (
                  <><div className="w-4 h-4 border-2 border-ink/30 border-t-ink rounded-full animate-spin" /> Analyzing…</>
                ) : (
                  <>⚡ AI Compare</>
                )}
              </button>
              <button
                onClick={clearCompare}
                className="text-sm text-ink-light hover:text-red-500 border border-black/10 hover:border-red-200 px-5 py-2.5 rounded-xl transition-all duration-200"
              >
                Clear All
              </button>
            </div>
          )}
        </div>

        {selectedProducts.length > 0 ? (
          <div className="space-y-6">

            {/* AI Summary Card */}
            {(aiSummary || isLoadingSummary || summaryError) && (
              <div className="bg-gradient-to-br from-mint/10 to-transparent border border-mint/30 rounded-2xl p-6">
                {isLoadingSummary && (
                  <p className="text-ink-light text-sm font-medium">Generating AI verdict…</p>
                )}
                {summaryError && (
                  <p className="text-red-500 text-sm font-medium">⚠️ {summaryError}</p>
                )}
                {aiSummary && !isLoadingSummary && (
                  <div>
                    <div className="text-xs font-bold uppercase tracking-wider text-ink-light mb-4">
                      ⚡ AI Verdict
                    </div>
                    <div className="flex flex-wrap gap-4 mb-4">
                      {aiSummary.best_value && (
                        <div className="bg-white border border-mint/40 rounded-xl px-4 py-2 text-sm">
                          <span className="text-ink-light font-semibold">Best Value: </span>
                          <span className="font-bold text-ink">{aiSummary.best_value}</span>
                        </div>
                      )}
                      {aiSummary.best_performance && (
                        <div className="bg-white border border-mint/40 rounded-xl px-4 py-2 text-sm">
                          <span className="text-ink-light font-semibold">Best Performance: </span>
                          <span className="font-bold text-ink">{aiSummary.best_performance}</span>
                        </div>
                      )}
                    </div>
                    <p className="text-sm text-ink leading-relaxed">{aiSummary.verdict}</p>
                  </div>
                )}
              </div>
            )}

            {/* Comparison Table */}
            <div className="bg-white/80 border border-black/5 rounded-3xl overflow-hidden shadow-sm backdrop-blur-md">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-black/5 bg-black/[0.02]">
                      <th className="p-6 text-xs font-bold uppercase tracking-wider text-ink-light w-1/4">
                        Specification
                      </th>
                      {selectedProducts.map((product) => (
                        <th key={product.id} className="p-6 w-1/3 min-w-[200px] align-top relative group">
                          <button
                            onClick={() => removeFromCompare(product.id)}
                            className="absolute top-4 right-4 p-2 rounded-full bg-black/5 hover:bg-red-100 hover:text-red-600 text-ink-light opacity-0 group-hover:opacity-100 transition-all duration-200"
                            title="Remove from comparison"
                          >
                            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12" />
                            </svg>
                          </button>
                          <div className="text-xs font-semibold uppercase tracking-wider text-ink-light bg-black/5 px-2.5 py-1 rounded inline-block mb-3">
                            {product.brand}
                          </div>
                          <div className="text-xl font-serif font-bold text-ink mb-2 leading-snug pr-8">
                            {product.name}
                          </div>
                          <div className="text-2xl font-sans font-bold text-ink">
                            ₹{Number(product.price).toLocaleString('en-IN')}
                          </div>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-black/5">
                    {features.map(({ key, label }) => (
                      <tr key={key} className="hover:bg-black/[0.02] transition-colors duration-150">
                        <td className="p-6 text-sm font-semibold capitalize text-ink-light border-r border-black/5 bg-black/[0.01]">
                          {label}
                        </td>
                        {selectedProducts.map((product) => (
                          <td key={product.id} className="p-6 text-sm font-medium text-ink">
                            {getSpecValue(product, key)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        ) : (
          /* Empty State */
          <div className="text-center py-24 border border-dashed border-black/10 rounded-3xl bg-white/50 backdrop-blur-sm shadow-sm">
            <div className="w-16 h-16 bg-mint/20 rounded-full flex items-center justify-center mx-auto mb-5">
              <svg className="w-8 h-8 text-mint-hover" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
              </svg>
            </div>
            <h2 className="text-xl font-serif font-bold text-ink mb-2">No products selected</h2>
            <p className="text-ink-light font-medium mb-6">
              Go to the search page and click <strong>"+ Compare"</strong> on up to 3 products.
            </p>
            <Link
              to="/"
              className="inline-block bg-mint hover:bg-mint-hover text-ink font-semibold px-6 py-3 rounded-xl shadow-sm transition-all duration-200"
            >
              ← Back to Search
            </Link>
          </div>
        )}
      </div>
    </div>
  );
};
