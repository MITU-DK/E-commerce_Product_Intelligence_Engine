export const initialSearchState = {
  summary: null,
  query: '',
  results: [],
  filters: null,
  isLoading: false,
  error: null,
};

export function searchReducer(state, action) {
  switch (action.type) {
    case 'SET_QUERY':
      return { ...state, query: action.payload };
    case 'SEARCH_START':
      return { ...state, requestId: action.requestId, isLoading: true, error: null };
    case 'SEARCH_SUCCESS':
      if (state.requestId !== action.requestId) return state;
      return { ...state, ...action.payload, isLoading: false, requestId: null };
    case 'SEARCH_ERROR':
      if (state.requestId !== action.requestId) return state;
      return { ...state, isLoading: false, error: action.payload, requestId: null };
    case 'CLEAR_RESULTS':
      return { ...initialSearchState };
    default:
      return state;
  }
}
