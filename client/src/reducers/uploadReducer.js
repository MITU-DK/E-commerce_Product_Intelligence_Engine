export const initialUploadState = {
  file: null,
  revision: null,
  uploadStatus: { type: 'idle', message: '' },
  embedStatus: { type: 'idle', message: '' },
};

export function uploadReducer(state, { type, payload }) {
  switch (type) {
    case 'SET_FILE':
      return { ...initialUploadState, file: payload };
    case 'INVALID_FILE':
      return { ...initialUploadState, uploadStatus: { type: 'error', message: 'Choose a CSV or JSON file up to 50 MB.' } };
    case 'UPLOAD_START':
      return { ...state, uploadStatus: { type: 'loading', message: 'Checking catalog…' } };
    case 'UPLOAD_SUCCESS':
      return {
        ...initialUploadState,
        revision: payload.revision,
        uploadStatus: {
          type: 'success',
          message: `${payload.count} products staged. Skipped ${payload.invalid_rows} invalid rows and ${payload.duplicates} duplicates.`,
        },
      };
    case 'UPLOAD_ERROR':
      return { ...state, uploadStatus: { type: 'error', message: payload } };
    case 'EMBED_START':
      return { ...state, embedStatus: { type: 'loading', message: 'Indexing products…' } };
    case 'EMBED_SUCCESS':
      return {
        ...state,
        embedStatus: {
          type: 'success',
          message: `${payload.indexed} searchable products. Generated ${payload.embedded} embeddings and reused ${payload.reused}.`,
        },
      };
    case 'EMBED_ERROR':
      return { ...state, embedStatus: { type: 'error', message: payload } };
    default:
      return state;
  }
}
