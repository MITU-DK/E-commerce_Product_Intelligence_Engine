import { forward } from '../aiClient.js';

export function uploadCatalog(req, res) {
  if (!req.file) return res.status(400).json({ error: 'Select a catalog file.' });
  const form = new FormData();
  form.append('file', new Blob([req.file.buffer], { type: req.file.mimetype }), req.file.originalname);
  return forward(res, 'ingest', {
    form,
    map: data => ({ ...data, total: data.count, message: 'Catalog staged.' }),
  });
}
