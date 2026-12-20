import { useState, useEffect } from 'react';
import { AccountContext } from './contexts';
import { request } from '../api';

export function Account({ children }) {
  const [account, set] = useState({ user: null, saved: [] });
  useEffect(() => {
    const controller = new AbortController();
    request('account', { signal: controller.signal })
      .then(set)
      .catch(() => {});
    return () => controller.abort();
  }, []);
  async function change(path, json) {
    await request('account/' + path, { json });
    set(await request('account'));
  }
  return <AccountContext.Provider value={{ ...account, change }}>{children}</AccountContext.Provider>;
}
