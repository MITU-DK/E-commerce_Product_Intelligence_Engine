import { useState, useEffect, useContext } from 'react';
import { AccountContext } from '../context/contexts';
import { request } from '../api';
import { ProductRow } from '../components/ProductRow';

export function Saved() {
  const { user, saved, change, experiment } = useContext(AccountContext);
  const [signup, create] = useState(false);
  const [list, setList] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    request('account/list', { signal: controller.signal })
      .then(setList)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [user, saved]);
  async function submit(e) {
    e.preventDefault();
    setError('');
    try {
      await change(
        user ? 'logout' : signup ? 'register' : 'login',
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      setList(null);
    } catch (err) {
      setError(err.message);
    }
  }
  return (
    <div className="shop">
      <h1>Saved products</h1>
      {(user?.experiment || experiment) && (
        <p className="mt-3">
          Ranking experiment active. Signed-in searches record product IDs shown and the first result
          opened. Browse as a guest to opt out.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <form className="tools mt-6" onSubmit={submit}>
        {user ? (
          <>
            <p>
              {user.username}
              {user.admin ? ' · Administrator' : ''}
            </p>
            <button>Sign out</button>
          </>
        ) : (
          <>
            <input
              name="username"
              aria-label="Username"
              placeholder="Username"
              autoComplete="username"
              required
              pattern="[a-zA-Z0-9_\-]{3,32}"
            />
            <input
              name="password"
              aria-label="Password"
              placeholder="Password · 12+ characters"
              type="password"
              minLength={12}
              maxLength={128}
              required
              autoComplete={signup ? 'new-password' : 'current-password'}
            />
            <button>{signup ? 'Create account' : 'Sign in'}</button>
            <button type="button" onClick={() => create(!signup)}>
              {signup ? 'Already registered?' : 'New account'}
            </button>
          </>
        )}
      </form>
      {!user && (
        <p>Sign in to keep a wishlist across devices. Use a unique password for this local demo.</p>
      )}
      {user && !saved.length && <p>Use the heart on a product to save it here.</p>}
      {user && list && (
        <>
          {list.results.length < saved.length && (
            <p>Showing the latest 100 saved items available in this catalog.</p>
          )}
          <div className="cards">
            {list.results.map((p) => (
              <ProductRow
                key={p.product_id}
                product={{
                  ...p,
                  id: p.product_id,
                  version: list.version,
                  offerBasis: p.offer_basis,
                  offers: p.offers || [],
                }}
                preference="similarity"
                query={p.category}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
