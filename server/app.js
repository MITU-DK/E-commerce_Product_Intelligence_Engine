import { randomUUID } from 'node:crypto';
import { observe } from './trace.js';
import { accounts, session, admin, db } from './accounts.js';
import express from 'express';
import cors from 'cors';
import multer from 'multer';
import { forward } from './aiClient.js';
import { routes } from './routes.js';

export const app = express();
app.disable('x-powered-by');
// One ID follows a request through the gateway and the search service logs.
app.use((req, res, next) => {
  const sent = req.get('X-Request-Id');
  res.locals.requestId = /^[\w-]{8,64}$/.test(sent ?? '') ? sent : randomUUID();
  res.set('X-Request-Id', res.locals.requestId);
  next();
});
app.use('/api', observe);

if (!db) app.use(cors());
if (db) app.set('trust proxy', 1);
app.use(express.json({ limit: '1mb' }));

app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok' });
});
// Ready means a catalog is published and searchable, not only that the process is up.
app.get('/ready', (req, res) => forward(res, 'ready', { method: 'GET', timeout: 3000 }));

app.use(
  '/api',
  (req, res, next) => {
    if (db && req.method !== 'GET' && req.get('X-Facet') !== '1')
      return res.status(403).json({ error: 'Missing application header.' });
    next();
  },
  session,
);
app.use('/api/account', accounts);
if (db) app.use(['/api/upload-catalog', '/api/jobs'], admin);
app.use('/api', routes);

app.use((error, req, res, next) => {
  if (res.headersSent) return next(error);
  if (error.code === 'LIMIT_FILE_SIZE')
    return res
      .status(413)
      .json({
        error: req.path.endsWith('visual')
          ? 'Use an image up to 5 MB.'
          : 'Catalog exceeds the 50 MB limit.',
      });
  if (error instanceof multer.MulterError)
    return res.status(400).json({ error: 'Upload one catalog file.' });
  if (error.status === 413) return res.status(413).json({ error: 'Request is too large.' });
  if (error.status === 400) return res.status(400).json({ error: 'Malformed request.' });
  return res.status(500).json({ error: 'Unexpected gateway error.' });
});
