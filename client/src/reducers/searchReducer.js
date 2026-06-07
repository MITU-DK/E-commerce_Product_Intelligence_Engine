// searchReducer.js
// A pure function — given the current state and an action, returns the NEW state.
// Mirrors the same pattern as uploadReducer.js and compareReducer.js.

export const initialSearchState = {
  query: '',                              // the current text in the search input
  results: [],                            // array of matched products from Qdrant
  filters: null,                          // the structured filters extracted by Groq LLM (Phase 6)
  isLoading: false,                       // true while the API request is in flight
  error: null,                            // error message string, or null if no error
};

export const searchReducer = (state, action) => {
  switch (action.type) {

    case 'SET_QUERY':
      // Update the controlled input value as the user types
      return { ...state, query: action.payload };

    case 'SEARCH_START':
      // Clear previous results and errors, show spinner
      return { ...state, isLoading: true, error: null, results: [], filters: null };

    case 'SEARCH_SUCCESS':
      // Populate results from the API response
      return { ...state, isLoading: false, results: action.payload.results, filters: action.payload.filters };

    case 'SEARCH_ERROR':
      // Store the error message so the UI can display it
      return { ...state, isLoading: false, error: action.payload };

    case 'CLEAR_RESULTS':
      // Reset everything back to the idle state
      return { ...initialSearchState };

    default:
      return state;
  }
};
