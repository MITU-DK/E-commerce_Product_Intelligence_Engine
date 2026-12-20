import { forward } from '../aiClient.js';

export function embedCatalog(req, res) {
  const revision = req.body?.revision;
  if (typeof revision !== 'string' || !/^[a-f0-9]{64}$/.test(revision)) {
    return res.status(400).json({ error: 'Upload the catalog before indexing.' });
  }
  return forward(res, 'embed', {
    json: { revision }, timeout: 15 * 60 * 1000,
    map: data => ({ ...data, message: 'Catalog indexed.' }),
  });
}
