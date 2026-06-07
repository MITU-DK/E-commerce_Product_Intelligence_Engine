import express from 'express';
import { compareProducts } from '../controllers/compareController.js';

const router = express.Router();

// POST /api/compare — send selected products, get AI comparison verdict
router.post('/compare', compareProducts);

export default router;
