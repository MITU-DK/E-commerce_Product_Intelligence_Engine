// Controller: embedCatalog
// Calls the Python AI Service's /embed endpoint to trigger vector embedding generation.
// Returns the number of products successfully indexed into Qdrant.
export const embedCatalog = async (req, res) => {
  try {
    const pythonServiceUrl = process.env.AI_SERVICE_URL || 'http://localhost:8000';

    console.log(`[Gateway] Triggering embedding generation at ${pythonServiceUrl}/embed`);

    const response = await fetch(`${pythonServiceUrl}/embed`, {
      method: 'POST',
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(`AI Service embedding failed: ${errorText}`);
    }

    const result = await response.json();
    console.log(`[Gateway] Embedding complete:`, result);

    res.json({
      message: `Catalog successfully vectorized and indexed into Qdrant!`,
      indexed: result.indexed,
      collection: result.collection,
    });
  } catch (error) {
    console.error('[Embed Forward Error]', error);
    res.status(500).json({ error: error.message || 'Failed to generate embeddings' });
  }
};
