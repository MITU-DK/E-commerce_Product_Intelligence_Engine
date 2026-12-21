import multer from 'multer';
import { forward } from '../aiClient.js';
import express from 'express';
import {
  searchProducts,
  debugSearch,
  parseQuery,
  searchStats,
  recommendations,
  overview,
} from '../controllers/searchController.js';

const router = express.Router();
router.get('/suggest', (req, res) =>
  forward(res, 'suggest?' + new URLSearchParams({ q: req.query.q ?? '' }), { method: 'GET' }),
);
router.get('/reviews', (req, res) =>
  forward(
    res,
    'reviews?' + new URLSearchParams({ product: req.query.product, version: req.query.version }),
    { method: 'GET' },
  ),
);
router.get('/search/stats', searchStats);
router.get('/catalog/overview', overview);
router.post('/search/debug', debugSearch);
router.post('/recommendations', recommendations);

router.post('/search', searchProducts);
router.post('/decisions', (req, res) => forward(res, 'decisions', { json: req.body ?? {} }));

router.post('/search/parse', parseQuery);

export default router;

router.post(
  '/visual',
  multer({ limits: { fileSize: 5 * 1024 * 1024, files: 1, fields: 0 } }).single('file'),
  (req, res) => {
    if (!req.file) return res.status(400).json({ error: 'Select an image.' });
    const form = new FormData();
    form.append('file', new Blob([req.file.buffer]), 'upload');
    return forward(res, 'visual', { form });
  },
);
