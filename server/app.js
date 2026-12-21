import { observe } from './trace.js';
import { accounts, session, admin, db } from './accounts.js';
import express from 'express';
import cors from 'cors';
import multer from 'multer';
import catalogRoutes from './routes/catalogRoutes.js';
import embedRoutes from './routes/embedRoutes.js';
import searchRoutes from './routes/searchRoutes.js';
import compareRoutes from './routes/compareRoutes.js';

export const app = express();
app.disable('x-powered-by');
app.use('/api', observe);

if (!db) app.use(cors());
if (db) app.set('trust proxy', 1);
app.use(express.json({ limit: '1mb' }));

app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok' });
});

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
if (db) app.use(['/api/upload-catalog', '/api/embed-catalog', '/api/jobs'], admin);
app.use('/api', catalogRoutes);
app.use('/api', embedRoutes);
app.use('/api', searchRoutes);
app.use('/api', compareRoutes);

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
