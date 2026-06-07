import { Router } from 'express';
import { embedCatalog } from '../controllers/embedController.js';

const router = Router();

// POST /api/embed-catalog
// Triggers the Python AI Service to read current_catalog.json,
// generate sentence-transformer vectors, and upsert them into Qdrant.
router.post('/embed-catalog', embedCatalog);

export default router;
