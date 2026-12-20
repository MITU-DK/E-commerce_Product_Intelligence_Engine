import express from 'express';
import { searchProducts, debugSearch, parseQuery, searchStats, recommendations, overview } from '../controllers/searchController.js';

const router = express.Router();
router.get("/search/stats", searchStats);
router.get('/catalog/overview', overview);
router.post('/search/debug', debugSearch);
router.post('/recommendations', recommendations);

router.post('/search', searchProducts);

router.post('/search/parse', parseQuery);

export default router;
