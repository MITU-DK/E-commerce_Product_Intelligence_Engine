import { useState, useEffect } from 'react';
import { LayoutGrid, Headphones, Smartphone, Laptop, ChevronRight, ChevronLeft } from 'lucide-react';
import { Link } from 'react-router-dom';
import { request } from '../api';
import { ProductRow } from './ProductRow';

const categories = {
  laptop: ['Laptops', Laptop],
  phone: ['Phones', Smartphone],
  headphone: ['Headphones', Headphones],
};

export function CatalogOverview({ preference }) {
  const [category, filter] = useState('');
  const [offset, page] = useState(0);
  const [data, setData] = useState(null);
  const [retry, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ category, offset });
    request('catalog/overview?' + params, { signal: controller.signal })
      .then((value) => {
        if (!controller.signal.aborted) setData(value);
      })
      .catch(() => {
        if (!controller.signal.aborted) setData({ error: true });
      });
    return () => controller.abort();
  }, [category, offset, retry]);
  if (!data) return <p role="status">Loading catalog…</p>;
  if (data.error)
    return (
      <p role="alert">
        Catalog unavailable.{' '}
        <button className="underline" onClick={() => refresh(retry + 1)}>
          Retry
        </button>
      </p>
    );
  if (!data.count)
    return (
      <p>
        No catalog is indexed yet.{' '}
        <Link className="underline" to="/upload">
          Upload products
        </Link>
      </p>
    );
  return (
    <>
      <div className="categoryBar" role="group" aria-label="Categories">
        {[{ name: '' }, ...data.categories].map(({ name }) => {
          const [label, Icon] = name
            ? categories[name.toLowerCase()] || [name, LayoutGrid]
            : ['All products', LayoutGrid];
          return (
            <button
              type="button"
              key={name}
              aria-pressed={name === category}
              onClick={() => {
                filter(name);
                page(0);
              }}
            >
              <Icon size={16} aria-hidden />
              {label}
            </button>
          );
        })}
      </div>
      <div className="sectionHead">
        <h2>
          {category ? categories[category.toLowerCase()]?.[0] || category : 'All products'}{' '}
          <small>{data.total.toLocaleString('en-IN')}</small>
        </h2>
        {data.archive && <span>Historical listings · Prices may have changed</span>}
        {data.demo && <span>Demo catalog · Illustrative prices</span>}
      </div>
      <div className="cards">
        {data.preview.map((p) => (
          <ProductRow
            key={p.product_id}
            product={{
              ...p,
              version: data.version,
              id: p.product_id,
              offerBasis: p.offer_basis,
              offers: p.offers || [],
            }}
            query={p.category || 'products'}
            preference={preference}
          />
        ))}
      </div>
      {data.total > 12 && (
        <div className="pagination">
          <button
            disabled={!offset}
            onClick={() => {
              page(offset - 12);
              window.scrollTo(0, 0);
            }}
          >
            <ChevronLeft size={16} />
            Previous
          </button>
          <span>
            {offset + 1}–{Math.min(offset + 12, data.total)} of {data.total}
          </span>
          <button
            disabled={offset + 12 >= data.total}
            onClick={() => {
              page(offset + 12);
              window.scrollTo(0, 0);
            }}
          >
            Next
            <ChevronRight size={16} />
          </button>
        </div>
      )}
    </>
  );
}
