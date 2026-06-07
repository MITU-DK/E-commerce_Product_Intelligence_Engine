// SearchContext.jsx
// Provides the search state globally so any component in the tree
// can access results, loading state, and the query string.
// Mirrors the same pattern as UploadContext.jsx and CompareContext.jsx.

import { createContext, useReducer } from 'react';
import { searchReducer, initialSearchState } from '../reducers/searchReducer';

export const SearchContext = createContext();

export const SearchProvider = ({ children }) => {
  const [state, dispatch] = useReducer(searchReducer, initialSearchState);

  return (
    <SearchContext.Provider value={{ state, dispatch }}>
      {children}
    </SearchContext.Provider>
  );
};
