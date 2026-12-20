import { SearchContext } from './contexts';
import { useReducer } from 'react';
import { searchReducer, initialSearchState } from '../reducers/searchReducer';

export const SearchProvider = ({ children }) => {
  const [state, dispatch] = useReducer(searchReducer, initialSearchState);

  return (
    <SearchContext.Provider value={{ state, dispatch }}>
      {children}
    </SearchContext.Provider>
  );
};
