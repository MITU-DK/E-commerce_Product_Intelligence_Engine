export const initialUploadState = {
  file: null,                              // the selected File object
  uploadStatus: { type: 'idle', message: '' },   // idle | loading | success | error
  uploadDone: false,                       // true after a successful ingest
  embedStatus: { type: 'idle', message: '' },    // idle | loading | success | error
};

export function uploadReducer(state, action) {
  switch (action.type) {

    // User selected or dropped a valid file
    case 'SET_FILE':
      return {
        ...state,
        file: action.payload,
        uploadStatus: { type: 'idle', message: '' },
      };

    // User tried to drop an unsupported file type
    case 'INVALID_FILE':
      return {
        ...state,
        uploadStatus: { type: 'error', message: 'Only CSV or JSON files are supported.' },
      };

    // Upload request has been sent — show spinner
    case 'UPLOAD_START':
      return {
        ...state,
        uploadStatus: { type: 'loading', message: 'Parsing and ingesting product catalog...' },
        uploadDone: false,
        embedStatus: { type: 'idle', message: '' },
      };

    // Upload succeeded — show success message with stats
    case 'UPLOAD_SUCCESS':
      return {
        ...state,
        file: null,
        uploadDone: true,
        uploadStatus: {
          type: 'success',
          message: `${action.payload.message} Ingested ${action.payload.count} products. Invalid rows dropped: ${action.payload.invalid_rows}.`,
        },
      };

    // Upload failed — show error
    case 'UPLOAD_ERROR':
      return {
        ...state,
        uploadStatus: { type: 'error', message: action.payload },
      };

    // Embedding request sent — show spinner
    case 'EMBED_START':
      return {
        ...state,
        embedStatus: { type: 'loading', message: 'Generating AI embeddings and indexing into Qdrant...' },
      };

    // Embedding succeeded — show count of indexed products
    case 'EMBED_SUCCESS':
      return {
        ...state,
        embedStatus: {
          type: 'success',
          message: `${action.payload.message} ${action.payload.indexed} products are now searchable by AI.`,
        },
      };

    // Embedding failed
    case 'EMBED_ERROR':
      return {
        ...state,
        embedStatus: { type: 'error', message: action.payload },
      };

    default:
      return state;
  }
}
