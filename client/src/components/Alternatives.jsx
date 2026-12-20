import { useState } from 'react';
import { request } from '../api';
import { useCompare } from '../hooks/useCompare';

export function Alternatives({ product, query, preference }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const { isSelected, addToCompare, removeFromCompare, selectedProducts, maxProducts } = useCompare();

  async function load(cheaper) {
    if (result?.cheaper === cheaper && !result.error) {
      setResult(null);
      return;
    }
    setBusy(true);
    setResult(null);
    try {
      const data = await request('recommendations', {
        json: { product_id: product.id, version: product.version, query, preference, hints: product.hints, cheaper },
      });
      setResult({ cheaper, rows: data.results });
    } catch (error) {
      setResult({ error: error.message });
    } finally {
      setBusy(false);
    }
  }

  return <section className="mt-4 text-sm" aria-label={'Alternatives to ' + product.name}>
    <div className="flex flex-wrap gap-4">
      {[false, true].map(cheaper => <button key={String(cheaper)} disabled={busy}
        className="underline underline-offset-4 cursor-pointer aria-pressed:font-bold"
        aria-pressed={result?.cheaper === cheaper} onClick={() => load(cheaper)}>
        {cheaper ? 'Cheaper alternatives' : 'Similar products'}
      </button>)}
    </div>
    <div role="status">
      {busy && 'Finding alternatives…'}
      {result?.error}
      {result?.rows?.length === 0 && 'No other products match these constraints.'}
    </div>
    {result?.rows?.map(row => {
      const selected = isSelected(row.product_id);
      const full = selectedProducts.length >= maxProducts;
      return <div key={row.product_id} className="mt-3 border-t border-black/10 pt-3 flex flex-wrap gap-3 items-center">
        <span className="flex-1 min-w-40 break-words">{row.name}</span>
        <strong>₹{row.price.toLocaleString('en-IN')}</strong>
        {row.saving > 0 && <span>Save ₹{row.saving.toLocaleString('en-IN')}</span>}
        <button className="underline cursor-pointer disabled:opacity-60" disabled={!selected && full}
          onClick={() => selected ? removeFromCompare(row.product_id) :
            addToCompare({ ...row, id: row.product_id, version: product.version })}>
          {selected ? 'Remove from comparison' : full ? 'Comparison full' : 'Compare'}
        </button>
      </div>;
    })}
  </section>;
}
