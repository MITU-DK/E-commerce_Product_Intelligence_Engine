import { forward } from '../aiClient.js';

export function compareProducts(req, res) {
  const products = req.body?.products;
  if (!Array.isArray(products) || products.length < 2 || products.length > 3) {
    return res.status(400).json({ error: 'Select two or three products.' });
  }
  return forward(res, 'compare', { json: { products } });
}
