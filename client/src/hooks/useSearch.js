// useSearch.js
// The single hook that SearchPage.jsx imports.
// Returns: state (current snapshot) + action handlers.
// Pages stay clean — they just call handlers and read state, no business logic inside them.

import { useContext } from 'react';
import { SearchContext } from '../context/SearchContext';

export const useSearch = () => {
  const context = useContext(SearchContext);

  if (!context) {
    throw new Error('useSearch must be used within a SearchProvider');
  }

  const { state, dispatch } = context;

  // Updates the query as the user types into the search input
  const handleQueryChange = (e) => {
    dispatch({ type: 'SET_QUERY', payload: e.target.value });
  };

  // Directly set query (used when a sample query pill is clicked)
  const setQuery = (value) => {
    dispatch({ type: 'SET_QUERY', payload: value });
  };

  // Main search function — sends the query to Express → FastAPI → Qdrant
  const handleSearch = async (e) => {
    e.preventDefault();
    if (!state.query.trim()) return; // if query is empty, do nothing

    dispatch({ type: 'SEARCH_START' }); // show loading spinner, clear old results

    try {
      const response = await fetch('http://localhost:5000/api/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: state.query, top_k: 5 }),
      });

      if (!response.ok) {
        const err = await response.json();
        throw new Error(err.error || 'Search failed. Please try again.');
      }

      const data = await response.json();

      // Map API result fields to match what the UI expects
      const mapped = data.results.map((product) => ({
        id: product.product_id,
        name: product.name,
        brand: product.brand,
        price: product.price,
        category: product.category,
        rating: product.rating,
        specs: product.specs || {},
        explanation: product.description || '', // Phase 5 will replace this with AI-generated explanation
        score: product.score,
      }));

      dispatch({ type: 'SEARCH_SUCCESS', payload: { results: mapped, filters: data.filters } });
    } catch (error) {
      dispatch({ type: 'SEARCH_ERROR', payload: error.message });
    }
  };

  // Reset the search state back to initial (clear input + results)
  const clearSearch = () => {
    dispatch({ type: 'CLEAR_RESULTS' });
  };

  return {
    query: state.query,
    results: state.results,
    filters: state.filters,
    isLoading: state.isLoading,
    error: state.error,
    handleQueryChange,
    setQuery,
    handleSearch,
    clearSearch,
  };
};
