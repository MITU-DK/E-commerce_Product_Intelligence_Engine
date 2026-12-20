import { Router } from 'express';
import { embedCatalog } from '../controllers/embedController.js';

const router = Router();

// POST /api/embed-catalog
router.post('/embed-catalog', embedCatalog);

export default router;
