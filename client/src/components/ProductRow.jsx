import { AccountContext } from '../context/contexts';
import { request } from '../api';
import { useNavigate } from 'react-router-dom';
import { Heart } from 'lucide-react';
import { useRef, useContext, useState } from 'react';
import { Star, Plus, Check, X, ArrowUpRight } from 'lucide-react';
import { useCompare } from '../hooks/useCompare';
import { extractMedia, formatVal } from '../productDisplay';
import { Alternatives } from './Alternatives';
import { ProductImage } from './ProductImage';

const hidden = new Set([
  'reviews',
  'image url',
  'image_url',
  'image',
  'product link',
  'product_link',
  'product url',
  'product_url',
  'timestamp',
]);

export function ProductRow({ product, query, preference }) {
  const { user, saved, change } = useContext(AccountContext);
  const navigate = useNavigate();
  const [error, setError] = useState('');
  const liked = saved.includes(product.id);
  async function save() {
    if (!user) return navigate('/saved');
    setError('');
    try {
      await change('save', { product: product.id, save: !liked });
    } catch (e) {
      setError(e.message);
    }
  }
  const detail = useRef(null);
  const { isSelected, addToCompare, removeFromCompare, maxProducts, selectedProducts } = useCompare();
  const selected = isSelected(product.id);
  const full = !selected && selectedProducts.length >= maxProducts;
  const { productUrl } = extractMedia(product.specs);
  const specs = Object.entries(product.specs).filter(([k]) => !hidden.has(k.toLowerCase()));
  const highlights = ['ram', 'storage', 'battery', 'weight'].filter((k) => product.specs[k]).slice(0, 2);
  const price = '₹' + product.price.toLocaleString('en-IN');
  const toggle = () => (selected ? removeFromCompare(product.id) : addToCompare(product));
  const compare = (
    <button type="button" className="pick" disabled={full} aria-pressed={selected} onClick={toggle}>
      {selected ? <Check size={15} /> : <Plus size={15} />}
      {selected ? 'Added' : full ? 'Full' : 'Compare'}
    </button>
  );
  return (
    <article className="listing" aria-label={product.name}>
      <button
        className="saveProduct"
        onClick={save}
        aria-label={'Save ' + product.name}
        aria-pressed={liked}
      >
        <Heart size={17} fill={liked ? 'currentColor' : 'none'} />
      </button>
      {error && <p role="alert">{error}</p>}
      <button
        className="inspectProduct"
        onClick={() => {
          detail.current.showModal();
          if (product.impression)
            request('account/open', {
              json: { product: product.id, impression: product.impression },
            }).catch(() => {});
        }}
        aria-haspopup="dialog"
      >
        <span className="art">
          <ProductImage product={product} />
        </span>
        <span className="cardText">
          <span className="eyebrow">
            {product.brand}
            {product.rating != null && (
              <span className="stars">
                <Star size={14} fill="currentColor" aria-hidden />
                {product.rating.toFixed(1)}
              </span>
            )}
          </span>
          <span className="productName">{product.name}</span>
          <span className="highlights">
            {highlights.length
              ? highlights
                  .map(
                    (k) =>
                      formatVal(product.specs[k]) +
                      (k === 'ram' ? ' RAM' : k === 'battery' ? ' battery' : ''),
                  )
                  .join(' · ')
              : product.category}
          </span>
        </span>
      </button>
      <div className="priceLine">
        <strong>{price}</strong>
        {compare}
      </div>
      <dialog
        ref={detail}
        className="detail"
        aria-label={product.name}
        onClick={(e) => {
          if (e.target === detail.current) detail.current.close();
        }}
      >
        <div>
          <button
            type="button"
            aria-label="Close details"
            className="close"
            onClick={() => detail.current.close()}
          >
            <X size={20} />
          </button>
          <div className="art">
            <ProductImage product={product} />
          </div>
          <div className="detailBody">
            <p className="eyebrow">
              {product.brand} · {product.category}
            </p>
            <h2>{product.name}</h2>
            <div className="priceLine">
              <strong>{price}</strong>
              {compare}
            </div>
            {product.specs.reviews && <Reviews product={product} />}
            {product.description && <p>{product.description}</p>}
            {product.generated && <p>{product.explanation}</p>}
            {productUrl && (
              <a href={productUrl} target="_blank" rel="noopener noreferrer">
                View store <ArrowUpRight size={15} />
              </a>
            )}
            {product.offers.length > 1 && (
              <details>
                <summary>
                  Compare {product.offers.length} sellers · From ₹
                  {product.offers[0].price.toLocaleString('en-IN')}
                </summary>
                <p>
                  {product.offerBasis === 'similar_title_and_model'
                    ? 'Likely match by model, title and specs.'
                    : 'Matched by identifier and variant.'}
                </p>
                {product.offers.map((o) => (
                  <p key={o.id}>
                    {o.seller} · ₹{o.price.toLocaleString('en-IN')}
                  </p>
                ))}
              </details>
            )}
            <dl>
              {specs.map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{formatVal(v)}</dd>
                </div>
              ))}
            </dl>
            <Alternatives key={preference} preference={preference} product={product} query={query} />
          </div>
        </div>
      </dialog>
    </article>
  );
}

function Reviews({ product }) {
  const [aspects, set] = useState(null);
  const [error, fail] = useState('');
  async function read(e) {
    if (!e.currentTarget.open || aspects) return;
    fail('');
    try {
      const params = new URLSearchParams({ product: product.id, version: product.version });
      set((await request('reviews?' + params)).aspects);
    } catch (err) {
      fail(err.message);
    }
  }
  return (
    <details onToggle={read}>
      <summary>Review insights</summary>
      <p>Rule-based counts of positive and negative mentions. Demo reviews are illustrative.</p>
      {error && <p role="alert">{error}</p>}
      {aspects && !Object.keys(aspects).length && <p>No clear mentions found.</p>}
      {Object.entries(aspects || {}).map(([topic, value]) => (
        <div key={topic} className="border-t border-black/10 py-2">
          <strong>{topic}</strong> · {value.positive} positive · {value.negative} negative
          {Object.entries(value.examples).map(([kind, line]) => (
            <p key={kind}>“{line}”</p>
          ))}
        </div>
      ))}
    </details>
  );
}
