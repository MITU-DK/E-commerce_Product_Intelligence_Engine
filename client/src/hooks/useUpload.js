import { useContext } from 'react';
import { UploadContext } from '../context/UploadContext';

const API_BASE = 'http://localhost:5000/api';

// useUpload — the single hook that UploadPage.jsx imports.
// Returns:  state (current snapshot) + action handlers.
// Pages stay clean — they just call handlers and read state, no business logic inside them.
export function useUpload() {
  const { state, dispatch } = useContext(UploadContext);

  // --- File selection handlers ---

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    if (selectedFile) {
      dispatch({ type: 'SET_FILE', payload: selectedFile });
    }
  };

  const handleDragOver = (e) => {
    e.preventDefault();
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const droppedFile = e.dataTransfer.files[0];
    if (droppedFile && (droppedFile.name.endsWith('.csv') || droppedFile.name.endsWith('.json'))) {
      dispatch({ type: 'SET_FILE', payload: droppedFile });
    } else {
      dispatch({ type: 'INVALID_FILE' });
    }
  };

  // --- API: Upload catalog to Node.js → Python AI Service ---

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!state.file) return;

    dispatch({ type: 'UPLOAD_START' });

    const formData = new FormData();
    formData.append('file', state.file);

    try {
      const response = await fetch(`${API_BASE}/upload-catalog`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || 'Failed to upload catalog');
      }

      const result = await response.json();
      dispatch({ type: 'UPLOAD_SUCCESS', payload: result });
    } catch (error) {
      dispatch({ type: 'UPLOAD_ERROR', payload: error.message || 'Server error occurred during upload.' });
    }
  };

  // --- API: Trigger vector embedding via Node.js → Python AI Service ---

  const handleEmbed = async () => {
    dispatch({ type: 'EMBED_START' });

    try {
      const response = await fetch(`${API_BASE}/embed-catalog`, {
        method: 'POST',
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || 'Failed to generate embeddings');
      }

      const result = await response.json();
      dispatch({ type: 'EMBED_SUCCESS', payload: result });
    } catch (error) {
      dispatch({ type: 'EMBED_ERROR', payload: error.message || 'Embedding failed. Is the AI service running?' });
    }
  };

  return {
    state,
    handleFileChange,
    handleDragOver,
    handleDrop,
    handleUpload,
    handleEmbed,
  };
}
