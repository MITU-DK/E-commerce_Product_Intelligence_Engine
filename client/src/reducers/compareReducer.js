export const initialCompareState = {
  selectedProducts: [],
  maxProducts: 3,
};

export function compareReducer(state, action) {
  switch (action.type) {
    case 'ADD_TO_COMPARE':
      // Prevent duplicates
      if (state.selectedProducts.find((p) => p.id === action.payload.id)) {
        return state;
      }
      // Enforce max limit
      if (state.selectedProducts.length >= state.maxProducts) {
        return state;
      }
      return {
        ...state,
        selectedProducts: [...state.selectedProducts, action.payload],
      };
      
    case 'REMOVE_FROM_COMPARE':
      return {
        ...state,
        selectedProducts: state.selectedProducts.filter((p) => p.id !== action.payload),
      };
      
    case 'CLEAR_COMPARE':
      return {
        ...state,
        selectedProducts: [],
      };
      
    default:
      return state;
  }
}
