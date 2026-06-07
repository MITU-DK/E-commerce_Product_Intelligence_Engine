import { useContext } from 'react';
import { CompareContext } from '../context/CompareContext';

export function useCompare() {
  const context = useContext(CompareContext);

  if (!context) {
    throw new Error('useCompare must be used within a CompareProvider');
  }

  const { state, dispatch } = context;

  const addToCompare = (product) => {
    if (state.selectedProducts.length >= state.maxProducts) { // checks if the number of selected products is greater than or equal to the max products
      alert(`You can only compare up to ${state.maxProducts} products at a time.`);
      return;
    }
    dispatch({ type: 'ADD_TO_COMPARE', payload: product }); // adds the product to the compare list
  };

  const removeFromCompare = (productId) => {
    dispatch({ type: 'REMOVE_FROM_COMPARE', payload: productId });
  };

  const clearCompare = () => {
    dispatch({ type: 'CLEAR_COMPARE' });
  };

  const isSelected = (productId) => {
    return state.selectedProducts.some((p) => p.id === productId); // checks if the product is already selected
  };

  return {
    selectedProducts: state.selectedProducts,
    maxProducts: state.maxProducts,
    addToCompare,
    removeFromCompare,
    clearCompare,
    isSelected
  };
}
