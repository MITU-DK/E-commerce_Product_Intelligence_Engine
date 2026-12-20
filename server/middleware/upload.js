import multer from 'multer';

// Multer configured with memory storage.
// Keeps file buffer in RAM - avoids disk clutter and allows instant forwarding to AI service.
const upload = multer({
  storage: multer.memoryStorage(),
  limits: { files: 1, fields: 0, fileSize: 50 * 1024 * 1024 }, // 50MB limit
});

export default upload;
