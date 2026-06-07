import { createContext, useReducer } from 'react';
import { uploadReducer, initialUploadState } from '../reducers/uploadReducer';

// The Context object. Components consume this via useContext(UploadContext).
export const UploadContext = createContext(null);

// The Provider wraps any component tree that needs access to upload state.
// It holds the single source of truth for all upload + embed state.
export function UploadProvider({ children }) {
  const [state, dispatch] = useReducer(uploadReducer, initialUploadState);

  return (
    <UploadContext.Provider value={{ state, dispatch }}>
      {children}
    </UploadContext.Provider>
  );
}
