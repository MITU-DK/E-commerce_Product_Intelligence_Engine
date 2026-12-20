import { ProductImage } from "../components/ProductImage";
import { request } from "../api";
import { formatVal } from '../productDisplay';
import { useState } from 'react';
import { useCompare } from '../hooks/useCompare';
import { Link } from 'react-router-dom';

export const ComparePage = () => {
  const selection = useCompare();
  const key = JSON.stringify(selection.selectedProducts.map(p => [p.version, p.id]));
  return <Comparison key={key} {...selection} />;
};

function Comparison({ selectedProducts, removeFromCompare, clearCompare }) {
  const [differences, setDifferences] = useState(false);
  const [aiSummary, setAiSummary] = useState(null);
  const [isLoadingSummary, setIsLoadingSummary] = useState(false);
  const [summaryError, setSummaryError] = useState('');


  const features = [
    { key: 'price',    label: 'Price' },
    { key: 'rating',   label: 'Rating' },
    { key: 'ram',      label: 'RAM' },
    { key: 'storage',  label: 'Storage' },
    { key: 'battery',  label: 'Battery' },
    { key: 'weight',   label: 'Weight' },
    { key: "finish", label: "Finish" },
    { key: 'category', label: 'Category' },
  ];

  // Look in root product fields first, then inside specs
  const getSpecValue = (product, key) => {
    if (key === 'price') return `₹${Number(product.price).toLocaleString('en-IN')}`;
    if (key === 'rating') return product.rating == null ? 'Unrated' : `${product.rating} stars`;
    const value = product[key] ?? product.specs?.[key];
    return value == null || value === '' ? '—' : formatVal(value);
  };

  const visibleFeatures = features.filter(({ key }) => {
    const values = selectedProducts.map(product => getSpecValue(product, key));
    return values.some(value => value !== '—') && (!differences || new Set(values).size > 1);
  });

  const fetchAiSummary = async () => {
    setIsLoadingSummary(true);
    setSummaryError('');
    setAiSummary(null);
    try {
      const payload = selectedProducts.map((p) => ({
        name: p.name,
        price: p.price,
        rating: p.rating,
        description: p.description || '',
        specs: p.specs || {},
      }));

      const data = await request('compare', { json: { products: payload } });
      setAiSummary(data.summary);
    } catch (err) {
      setSummaryError(err.message);
    } finally {
      setIsLoadingSummary(false);
    }
  };

  const ready = selectedProducts.length >= 2;
  return <div className="comparison">
    <h1>Compare products</h1>
    <div className="flex flex-wrap justify-between gap-4 mt-4 mb-7 text-ink-light">
      <p>{ready ? 'Compare up to three products.' : 'Select at least two products to compare.'} <Link className="underline" to="/">Browse catalog</Link></p>
      {selectedProducts.length > 0 && <button onClick={clearCompare}>Clear all</button>}
    </div>
    {!!selectedProducts.length && <>
      <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
        <label><input type="checkbox" checked={differences} disabled={!ready}
          onChange={e => setDifferences(e.target.checked)} /> Differences only</label>
        <button onClick={fetchAiSummary} disabled={!ready || isLoadingSummary}
          className="bg-[#354fd1] px-4 py-2.5 rounded-lg text-white font-medium disabled:opacity-50">
          {isLoadingSummary ? 'Comparing…' : 'Summarize differences'}
        </button>
      </div>
      {summaryError && <p role="alert">{summaryError}</p>}
      {aiSummary && <section role="status" className="bg-mint p-5 rounded-lg mb-5 space-y-1">
        <h2>{aiSummary.source === 'catalog' ? 'Catalog summary' : 'AI summary'}</h2>
        {aiSummary.best_value && <p>Best value · {aiSummary.best_value}</p>}
        {aiSummary.best_performance && <p>Best performance · {aiSummary.best_performance}</p>}
        <p>{aiSummary.verdict}</p>
      </section>}
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Product specifications">
        <table className="w-full table-fixed text-left" style={{minWidth:100 + selectedProducts.length * 160}}>
          <thead><tr>
            <th scope="col" className="w-[100px] sm:w-[145px]">Product</th>
            {selectedProducts.map(p => <th key={p.id} scope="col">
              <div className="art"><ProductImage product={p}/></div>
              {p.name}
              <button className="block mt-1 text-ink-light font-normal text-sm underline" aria-label={'Remove '+p.name}
                onClick={() => removeFromCompare(p.id)}>Remove</button>
            </th>)}
          </tr></thead>
          <tbody>{visibleFeatures.map(({key,label}) => <tr key={key}>
            <th scope="row">{label}</th>
            {selectedProducts.map(p => <td key={p.id}>{getSpecValue(p,key)}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
      {!visibleFeatures.length && <p role="status">All displayed specifications match.</p>}
    </>}
  </div>;
}
