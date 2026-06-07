const AI_SERVICE_URL = process.env.AI_SERVICE_URL || 'http://localhost:8000';

// POST /api/compare
// Proxies the selected products from the compare tray to FastAPI's /compare endpoint.
// The AI service returns a structured verdict (best_value, best_performance, verdict).
export const compareProducts = async (req, res) => {
  const { products } = req.body;

  if (!products || !Array.isArray(products) || products.length < 2) {
    return res.status(400).json({ error: 'Please provide at least 2 products to compare.' });
  }

  try {
    const response = await fetch(`${AI_SERVICE_URL}/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ products }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      return res.status(response.status).json({ error: errorData.detail || 'AI Service error.' });
    }

    const data = await response.json();
    return res.status(200).json(data);

  } catch (error) {
    console.error('[compareController] Error contacting AI service:', error.message);
    return res.status(503).json({ error: 'AI Service is unavailable. Is it running on port 8000?' });
  }
};
