import { createContext, useReducer } from 'react';
import { compareReducer, initialCompareState } from '../reducers/compareReducer';

export const CompareContext = createContext();

export const CompareProvider = ({ children }) => {
  const [state, dispatch] = useReducer(compareReducer, initialCompareState);

  return (
    <CompareContext.Provider value={{ state, dispatch }}>
      {children}
    </CompareContext.Provider>
  );
};
