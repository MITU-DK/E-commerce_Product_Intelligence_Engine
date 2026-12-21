import { request } from '../api';
import { useContext } from 'react';
import { SearchContext, CompareContext } from '../context/contexts';

export const useSearch = () => {
  const context = useContext(SearchContext);
  const compare = useContext(CompareContext);

  if (!context) {
    throw new Error('useSearch must be used within a SearchProvider');
  }

  const { state, dispatch } = context;

  const handleQueryChange = (e) => {
    dispatch({ type: 'SET_QUERY', payload: e.target.value });
  };

  const setQuery = (value) => {
    dispatch({ type: 'SET_QUERY', payload: value });
  };

  const handleSearch = (e) => {
    e.preventDefault();
    run(state.query);
  };

  const run = async (query, selection = {}, history = [], photo = null) => {
    if (state.isLoading || !query.trim()) return;
    setQuery(query);

    const requestId = Symbol();
    dispatch({ type: 'SEARCH_START', requestId });
    try {
      const data = photo
        ? {
            ...photo,
            query,
            ranking: 'visual',
            eligible: photo.results.length,
            filters: { category: query },
            elapsed: photo.elapsed,
          }
        : await request('search', { json: { query, selection, top_k: 12 } });
      // A different tab may have published a new catalog between queries.
      if (compare.state.selectedProducts.some((product) => product.version !== data.version)) {
        compare.dispatch({ type: 'CLEAR_COMPARE' });
      }
      const mapped = data.results.map((product) => ({
        id: product.product_id,
        impression: data.impression,
        hints: Object.fromEntries(
          Object.entries(data.filters).filter(([field]) =>
            ['brand', 'category', 'battery', 'weight'].includes(field),
          ),
        ),
        name: product.name,
        description: product.description,
        version: data.version,
        brand: product.brand,
        price: product.price,
        category: product.category,
        rating: product.rating,
        specs: product.specs || {},
        explanation: product.ai_explanation || product.description || '',
        offerBasis: product.offer_basis,
        offers: product.offers || [],
        sources: product.sources || [],
        generated: Boolean(product.ai_explanation),
      }));

      dispatch({
        type: 'SEARCH_SUCCESS',
        requestId,
        payload: {
          results: mapped,
          filters: data.filters,
          summary: {
            scenario: data.scenario ? {...data.scenario, version:data.version} : null,
            selection,
            history,
            facets: data.facets,
            eligible: data.eligible,
            query: data.query,
            corrections: data.corrections,
            preferences: data.preferences,
            ranking: data.ranking,
            reason: data.ranking_reason,
            elapsed: data.elapsed_ms,
          },
        },
      });
    } catch (error) {
      dispatch({ type: 'SEARCH_ERROR', requestId, payload: error.message });
    }
  };

  const clearSearch = () => {
    dispatch({ type: 'CLEAR_RESULTS' });
  };

  return {
    query: state.query,
    results: state.results,
    filters: state.filters,
    summary: state.summary,
    isLoading: state.isLoading,
    error: state.error,
    handleQueryChange,
    setQuery,
    run,
    handleSearch,
    clearSearch,
  };
};
