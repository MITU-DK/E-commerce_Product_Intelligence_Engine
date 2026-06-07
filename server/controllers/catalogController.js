// Controller: uploadCatalog
// Receives the file from Express (via multer) and forwards it to the Python AI Service.
// Returns the AI Service's parsed ingestion statistics back to the client.
export const uploadCatalog = async (req, res) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: 'No file uploaded' });
    }

    // Build a FormData payload to forward the buffer to the Python AI service
    const formData = new FormData();
    const blob = new Blob([req.file.buffer], { type: req.file.mimetype });
    formData.append('file', blob, req.file.originalname);

    const pythonServiceUrl = process.env.AI_SERVICE_URL || 'http://localhost:8000';

    console.log(`[Gateway] Forwarding file "${req.file.originalname}" to ${pythonServiceUrl}/ingest`);

    const response = await fetch(`${pythonServiceUrl}/ingest`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(`AI Service failed to parse: ${errorText}`);
    }

    const result = await response.json();
    console.log(`[Gateway] AI Service response:`, result);

    res.json({
      message: 'Successfully processed and imported catalog!',
      count: result.count,
      total: result.count,
      invalid_rows: result.invalid_rows,
    });
  } catch (error) {
    console.error('[Upload Forward Error]', error);
    res.status(500).json({ error: error.message || 'Failed to forward catalog to AI service' });
  }
};
