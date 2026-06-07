import { useState } from 'react';
import { useCompare } from '../hooks/useCompare';

export const SearchPage = () => {

  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const { addToCompare, removeFromCompare, isSelected, maxProducts, selectedProducts } = useCompare();

  const sampleQueries = [
    "Lightweight laptops under ₹50,000",
    "Gaming laptops with 16GB RAM and RTX graphics",
    "Phones with good cameras below ₹30,000",
    "Compare Dell Inspiron and HP Pavilion"
  ];

  const handleSearch = (e) => {
    e.preventDefault();
    if (!query.trim()) return; // if query is empty, return

    // Placeholder for actual query search implementation in later phases
    setResults([
      {
        id: '1',
        name: 'Dell Inspiron 14',
        brand: 'Dell',
        price: 48990,
        category: 'Laptop',
        rating: 4.2,
        specs: { weight: '1.4 kg', battery: '8 hrs', ram: '8GB', storage: '512GB SSD', processor: 'Intel Core i5' },
        explanation: 'Matches your query because it weighs only 1.4 kg (lightweight) and costs ₹48,990, which is below your ₹50,000 budget.',
        score: 0.92
      },
      {
        id: '2',
        name: 'HP Pavilion 15',
        brand: 'HP',
        price: 52990,
        category: 'Laptop',
        rating: 4.4,
        specs: { weight: '1.75 kg', battery: '7 hrs', ram: '16GB', storage: '512GB SSD', processor: 'AMD Ryzen 5' },
        explanation: 'Slightly over budget (₹52,990), but offers double the RAM (16GB) and excellent build quality.',
        score: 0.85
      }
    ]);
  };

  return (
    <div className="flex-1 min-h-screen pb-12">
      {/* Hero Section */}
      <div className="relative overflow-hidden py-16 sm:py-24">
        {/* Subtle background decoration */}
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[800px] h-[300px] bg-mint/20 blur-[100px] pointer-events-none rounded-full" />

        <div className="max-w-4xl mx-auto px-6 text-center relative z-10">
          <h1 className="text-4xl sm:text-6xl font-serif font-extrabold tracking-tight text-ink mb-6">
            <strong>E-commerce Products</strong><br /><em>Intelligence Engine</em>
          </h1>
          <p className="text-lg text-ink-light max-w-2xl mx-auto mb-10 font-sans leading-relaxed">
            Ask natural language questions to search, compare, and get AI-explained recommendations from our product catalog.
          </p>

          <form onSubmit={handleSearch} className="max-w-2xl mx-auto mb-8">
            <div className="relative flex items-center group">

              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="What kind of product are you looking for?"
                className="w-full bg-white border border-black/10 focus:border-mint text-ink rounded-2xl pl-6 pr-32 py-4 text-base md:text-lg focus:outline-none focus:ring-4 focus:ring-mint/20 shadow-sm transition-all duration-300"
              />

              <button
                type="submit"
                className="absolute right-2 bg-mint hover:bg-mint-hover text-ink font-semibold px-6 py-2.5 rounded-xl shadow-sm transition-all duration-200"
              >
                Search
              </button>
            </div>
          </form>

          {/* Sample Queries */}
          <div className="flex flex-wrap gap-3 justify-center max-w-2xl mx-auto">

            {sampleQueries.map((q, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setQuery(q)}
                className="text-sm bg-white/60 hover:bg-white text-ink-light hover:text-ink border border-black/5 hover:border-black/10 rounded-full px-5 py-2 transition-all duration-200 shadow-sm backdrop-blur-sm"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Results Section */}
      <div className="max-w-4xl mx-auto px-6">

        {results.length > 0 ? (
          <div className="animate-in fade-in slide-in-from-bottom-4 duration-500">
            <h2 className="text-2xl font-serif font-bold text-ink mb-6 flex items-center space-x-3">
              <span>Top AI Recommendations</span>
              <span className="text-xs font-sans bg-mint/30 text-ink border border-mint px-2 py-0.5 rounded-md">
                {results.length} found
              </span>
            </h2>

            <div className="grid gap-6">
              {results.map((product) => {
                const selected = isSelected(product.id);
                return (
                  <div
                    key={product.id}
                    className="bg-white border border-black/5 hover:border-mint/50 rounded-2xl p-6 transition-all duration-300 shadow-sm hover:shadow-md"
                  >
                    <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
                      <div>
                        <div className="flex items-center space-x-2 mb-2">
                          <span className="text-xs font-semibold uppercase tracking-wider text-ink-light bg-black/5 px-2.5 py-1 rounded">
                            {product.brand}
                          </span>
                          <span className="text-xs text-black/20">|</span>
                          <span className="text-sm text-ink-light">{product.category}</span>
                        </div>
                        <h3 className="text-2xl font-serif font-bold text-ink hover:text-mint-hover transition-colors duration-200">
                          {product.name}
                        </h3>

                        {/* Specs pills */}
                        <div className="flex flex-wrap gap-2 mt-4">
                          {Object.entries(product.specs).map(([key, val]) => (
                            <span key={key} className="text-xs bg-paper text-ink border border-black/5 px-3 py-1.5 rounded-lg">
                              <span className="text-ink-light capitalize">{key}:</span> {val}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div className="flex flex-row md:flex-col items-center md:items-end justify-between md:justify-start gap-3">
                        <div className="text-left md:text-right">
                          <div className="text-2xl font-sans font-bold text-ink">
                            ₹{product.price.toLocaleString('en-IN')}
                          </div>
                          <div className="text-sm text-ink-light flex items-center md:justify-end gap-1 mt-1">
                            <svg className="w-4 h-4 text-amber-400 fill-amber-400" viewBox="0 0 20 20" fill="currentColor">
                              <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                            </svg>
                            <span>{product.rating}</span>
                          </div>
                        </div>
                        <div className="text-xs font-mono font-medium bg-mint/20 text-ink border border-mint/40 px-2.5 py-1.5 rounded-md mb-2">
                          Match: {Math.round(product.score * 100)}%
                        </div>

                        <button
                          onClick={() => selected ? removeFromCompare(product.id) : addToCompare(product)}
                          className={`text-xs font-bold px-4 py-2 rounded-lg transition-colors border ${selected
                            ? 'bg-ink text-white border-ink hover:bg-ink-light'
                            : 'bg-white text-ink border-black/10 hover:border-mint hover:bg-mint/10'
                            }`}
                        >
                          {selected ? 'Added to Compare' : '+ Compare'}
                        </button>
                      </div>
                    </div>

                    {/* AI Explanation Box */}
                    <div className="mt-6 pt-5 border-t border-black/5">
                      <div className="flex items-start space-x-3">
                        <div className="w-8 h-8 rounded-full bg-mint/30 text-ink flex items-center justify-center flex-shrink-0">
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path>
                          </svg>
                        </div>
                        <div>
                          <div className="text-xs font-bold uppercase tracking-wider text-ink-light mb-1">AI Recommendation Explanation</div>
                          <p className="text-sm text-ink leading-relaxed">{product.explanation}</p>
                        </div>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        ) : (
          <div className="text-center py-16 border border-dashed border-black/10 rounded-3xl bg-white/50 backdrop-blur-sm shadow-sm">
            <svg className="w-12 h-12 text-ink-light/50 mx-auto mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path>
            </svg>
            <p className="text-ink-light font-medium">Enter a query above to start searching products.</p>
          </div>
        )}
      </div>
    </div>
  );
}
