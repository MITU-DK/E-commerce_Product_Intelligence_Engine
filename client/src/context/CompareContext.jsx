import { CompareContext } from './contexts';
import { useReducer } from 'react';
import { compareReducer, initialCompareState } from '../reducers/compareReducer';

export const CompareProvider = ({ children }) => {
  const [state, dispatch] = useReducer(compareReducer, initialCompareState);

  return (
    <CompareContext.Provider value={{ state, dispatch }}>
      {children}
    </CompareContext.Provider>
  );
};
