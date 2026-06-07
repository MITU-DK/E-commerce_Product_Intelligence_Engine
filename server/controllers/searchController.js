const AI_SERVICE_URL = process.env.AI_SERVICE_URL || 'http://localhost:8000';

// POST /api/search
// Proxies the user's natural language query to the FastAPI search endpoint
// and returns the ranked product results back to the frontend.
export const searchProducts = async (req, res) => {
  const { query, top_k } = req.body;

  if (!query || !query.trim()) {
    return res.status(400).json({ error: 'Query is required.' });
  }

  try {
    const response = await fetch(`${AI_SERVICE_URL}/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, top_k: top_k || 5 }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      return res.status(response.status).json({ error: errorData.detail || 'AI Service error.' });
    }

    const data = await response.json();
    return res.status(200).json(data);

  } catch (error) {
    console.error('[searchController] Error contacting AI service:', error.message);
    return res.status(503).json({ error: 'AI Service is unavailable. Is it running on port 8000?' });
  }
};

// POST /api/search/parse
// Proxies the user's raw query to the Python AI service's /query/parse endpoint.
// The AI service uses Groq LLM to extract structured filters (category, price, brand, etc.)
// and returns them as a JSON object to the frontend (or other controllers).
export const parseQuery = async (req, res) => {
  const { query } = req.body;

  if (!query || !query.trim()) {
    return res.status(400).json({ error: 'Query is required.' });
  }

  try {
    const response = await fetch(`${AI_SERVICE_URL}/query/parse`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query }),
    });

    if (!response.ok) {
      const errorData = await response.json();
      return res.status(response.status).json({ error: errorData.detail || 'AI Service error.' });
    }

    const data = await response.json();
    return res.status(200).json(data);

  } catch (error) {
    console.error('[parseQuery] Error contacting AI service:', error.message);
    return res.status(503).json({ error: 'AI Service is unavailable. Is it running on port 8000?' });
  }
};

