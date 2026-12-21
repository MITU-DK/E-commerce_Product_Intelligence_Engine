// Accounts API: sign-in, saved products and the search experiment. Each concern lives in ./accounts/.
import { Router } from 'express';
import { db } from './accounts/db.js';
import { logout, profile, signIn } from './accounts/auth.js';
import { open, report } from './accounts/experiment.js';
import { admin, requireUser } from './accounts/session.js';
import { list, save } from './accounts/wishlist.js';

export { db, initialize } from './accounts/db.js';
export { admin, session } from './accounts/session.js';
export { exposure } from './accounts/experiment.js';

export const accounts = Router();
accounts.use((req, res, next) => {
  res.set('Cache-Control', 'no-store');
  if (!db) return res.status(503).json({ error: 'Accounts are disabled. Start the Compose stack.' });
  next();
});
accounts.post(['/login', '/register'], ...signIn);
accounts.get('/', profile);
accounts.use(requireUser);
accounts.post('/logout', logout);
accounts.post('/save', save);
accounts.get('/list', list);
accounts.post('/open', open);
accounts.get('/experiment', admin, report);
