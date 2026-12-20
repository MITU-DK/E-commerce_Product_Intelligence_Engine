import { forward } from '../aiClient.js';
import { Router } from 'express';
import { embedCatalog } from '../controllers/embedController.js';

const router = Router();

// POST /api/embed-catalog
router.post('/embed-catalog', embedCatalog);

export default router;

router.post('/jobs', (req, res) => forward(res.status(202), 'jobs', { json: req.body }));
router.get('/jobs', (req, res) =>
  forward(res, 'jobs?' + new URLSearchParams(req.query.job_id ? { job_id: req.query.job_id } : {}), {
    method: 'GET',
  }),
);
