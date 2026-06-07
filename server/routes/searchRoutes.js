import express from 'express';
import { searchProducts, parseQuery } from '../controllers/searchController.js';

const router = express.Router();

// POST /api/search  —natural language semantic product search
router.post('/search', searchProducts);

// POST /api/search/parse  —extract structured filters from raw query via Groq LLM
router.post('/search/parse', parseQuery);

export default router;
