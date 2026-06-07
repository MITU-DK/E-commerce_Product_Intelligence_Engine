import { Router } from 'express';
import upload from '../middleware/upload.js';
import { uploadCatalog } from '../controllers/catalogController.js';

const router = Router();

// POST /api/upload-catalog
// Accepts a multipart file upload, multer processes it, then the controller forwards it to Python AI Service.
router.post('/upload-catalog', upload.single('file'), uploadCatalog);

export default router;
