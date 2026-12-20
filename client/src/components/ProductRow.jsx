import { useRef } from 'react';
import { Star, Plus, Check, X, ArrowUpRight } from 'lucide-react';
import { useCompare } from '../hooks/useCompare';
import { extractMedia, formatVal } from '../productDisplay';
import { Alternatives } from './Alternatives';
import { ProductImage } from './ProductImage';

const hidden = new Set(['image url', 'image_url', 'image', 'product link', 'product_link',
  'product url', 'product_url', 'timestamp']);

export function ProductRow({ product, query, preference }) {
  const detail = useRef(null);
  const { isSelected, addToCompare, removeFromCompare, maxProducts, selectedProducts } = useCompare();
  const selected = isSelected(product.id);
  const full = !selected && selectedProducts.length >= maxProducts;
  const { productUrl } = extractMedia(product.specs);
  const specs = Object.entries(product.specs).filter(([k]) => !hidden.has(k.toLowerCase()));
  const highlights = ['ram', 'storage', 'battery', 'weight'].filter(k => product.specs[k]).slice(0,2);
  const price = '₹' + product.price.toLocaleString('en-IN');
  const toggle = () => selected ? removeFromCompare(product.id) : addToCompare(product);
  const compare = <button type="button" className="pick" disabled={full} aria-pressed={selected} onClick={toggle}>
    {selected ? <Check size={15}/> : <Plus size={15}/>}
    {selected ? 'Added' : full ? 'Full' : 'Compare'}
  </button>;
  return <article className="listing" aria-label={product.name}>
    <button className="inspectProduct" onClick={() => detail.current.showModal()} aria-haspopup="dialog">
      <span className="art"><ProductImage product={product}/></span>
      <span className="cardText">
        <span className="eyebrow">{product.brand}
          {product.rating != null && <span className="stars"><Star size={14} fill="currentColor" aria-hidden/>{product.rating.toFixed(1)}</span>}
        </span>
        <span className="productName">{product.name}</span>
        <span className="highlights">{highlights.length ? highlights.map(k =>
          formatVal(product.specs[k]) + (k === 'ram' ? ' RAM' : k === 'battery' ? ' battery' : '')).join(' · ') : product.category}</span>
      </span>
    </button>
    <div className="priceLine"><strong>{price}</strong>{compare}</div>
    <dialog ref={detail} className="detail" aria-label={product.name} onClick={e => {
      if (e.target === detail.current) detail.current.close();
    }}>
      <div>
        <button type="button" aria-label="Close details" className="close" onClick={() => detail.current.close()}><X size={20}/></button>
        <div className="art"><ProductImage product={product}/></div>
        <div className="detailBody">
          <p className="eyebrow">{product.brand} · {product.category}</p>
          <h2>{product.name}</h2>
          <div className="priceLine"><strong>{price}</strong>{compare}</div>
          {product.description && <p>{product.description}</p>}
          {product.generated && <p>{product.explanation}</p>}
          {productUrl && <a href={productUrl} target="_blank" rel="noopener noreferrer">View store <ArrowUpRight size={15}/></a>}
          {product.offers.length > 1 && <details>
            <summary>{product.offers.length} matching offers</summary>
            <p>{product.offerBasis === 'similar_title_and_model' ? 'Likely match by model, title and specs.' : 'Matched by identifier and variant.'}</p>
            {product.offers.map(o => <p key={o.id}>{o.seller} · ₹{o.price.toLocaleString('en-IN')}</p>)}
          </details>}
          <dl>{specs.map(([k,v]) => <div key={k}><dt>{k}</dt><dd>{formatVal(v)}</dd></div>)}</dl>
          <Alternatives key={preference} preference={preference} product={product} query={query} />
        </div>
      </div>
    </dialog>
  </article>;
}
