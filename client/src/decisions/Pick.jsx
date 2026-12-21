import { Link } from 'react-router-dom';
import { ProductImage } from '../components/ProductImage';
import { useCompare } from '../hooks/useCompare';
import { fields, fmt, money, ops } from './model.js';

export function Pick({ item, best, s, version, change }) {
  const { isSelected, addToCompare, removeFromCompare, selectedProducts } = useCompare();
  const selected = isSelected(item.id);
  const other = item.id !== best.id;
  const move = item.switch;
  const stale = selectedProducts.some((p) => p.version !== version);
  return (
    <section className="pick">
      <div className="line">
        <strong>
          {other
            ? 'Selected alternative'
            : Object.keys(item.edits).length
              ? 'Closest fit'
              : 'Best exact fit'}
        </strong>
        <span>
          {item.product.specs.source
            ? item.product.specs.source + ' · Historical price'
            : item.product.specs.seller || 'Catalog price'}
        </span>
      </div>
      <div className="item">
        <div>
          <ProductImage key={item.id} product={item.product} />
        </div>
        <div>
          <h2>{item.name}</h2>
          <b>{money(item.values.price)}</b>
          {other && (
            <p>
              {item.priceDelta
                ? money(Math.abs(item.priceDelta)) + (item.priceDelta > 0 ? ' more' : ' less')
                : 'Same price'}{' '}
              vs. {best.name}
            </p>
          )}
        </div>
      </div>
      <dl>
        {Object.entries(s.goals).map(([k, g]) => (
          <div key={k} className={k in item.edits ? 'miss' : ''}>
            <dt>{fields[k][0]}</dt>
            <dd>{fmt(k, item.values[k])}</dd>
            <dd className="target">
              Goal {ops[g.op]} {fmt(k, g.target)}
            </dd>
          </div>
        ))}
      </dl>
      {Object.keys(item.edits).length > 0 && (
        <p className="explain">
          {Object.keys(item.edits)
            .map((k) => {
              const g = s.goals[k];
              if (!g) return null;
              if (k === 'display')
                return item.values[k]
                  ? item.values[k] + ' instead of ' + g.target
                  : g.target + ' unverified';
              const delta = item.values[k] - g.target;
              return delta === 0
                ? fields[k][0] + ' equals the strict limit'
                : fields[k][0] +
                    ' ' +
                    fmt(k, Number(Math.abs(delta).toFixed(4))) +
                    (delta > 0 ? ' above' : ' below') +
                    ' target';
            })
            .filter(Boolean)
            .join(' · ')}
        </p>
      )}
      {other &&
        (move ? (
          <button
            onClick={() =>
              change({
                ...s,
                selected: null,
                goals: { ...s.goals, [move.key]: { ...s.goals[move.key], priority: move.priority } },
              })
            }
          >
            Make this first · Set {fields[move.key][0]} priority to {move.priority}
          </button>
        ) : (
          <p>No single priority change puts this offer first.</p>
        ))}
      <div className="line">
        {other && <button onClick={() => change({ ...s, selected: null })}>Back to top pick</button>}
        {stale ? (
          <Link to="/compare">Clear older comparison</Link>
        ) : (
          <button
            onClick={() =>
              selected
                ? removeFromCompare(item.id)
                : addToCompare({
                    ...item.product,
                    id: item.id,
                    version,
                    offers: item.product.offers,
                    offerBasis: item.product.offer_basis,
                  })
            }
          >
            {selected ? 'Remove from compare' : '+ Compare'}
          </button>
        )}
      </div>
    </section>
  );
}
