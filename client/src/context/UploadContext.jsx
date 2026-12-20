import { UploadContext } from './contexts';
import { useReducer } from 'react';
import { uploadReducer, initialUploadState } from '../reducers/uploadReducer';

export function UploadProvider({ children }) {
  const [state, dispatch] = useReducer(uploadReducer, initialUploadState);

  return (
    <UploadContext.Provider value={{ state, dispatch }}>
      {children}
    </UploadContext.Provider>
  );
}
