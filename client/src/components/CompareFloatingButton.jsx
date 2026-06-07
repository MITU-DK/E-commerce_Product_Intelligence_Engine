import { Link, useLocation } from 'react-router-dom';
import { useCompare } from '../hooks/useCompare';

export const CompareFloatingButton = () => {
  const { selectedProducts, maxProducts } = useCompare();
  const location = useLocation();

  if (selectedProducts.length === 0 || location.pathname === '/compare') {
    return null;
  }

  return (
    <Link
      to="/compare"
      className="fixed bottom-8 right-8 bg-mint hover:bg-mint-hover text-ink shadow-lg rounded-full px-6 py-4 flex items-center space-x-3 transition-all duration-300 animate-in slide-in-from-bottom-8 z-50 group"
    >
      <div className="relative">
        <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path>
        </svg>
        <span className="absolute -top-2 -right-2 bg-ink text-white text-xs font-bold w-5 h-5 flex items-center justify-center rounded-full shadow-sm">
          {selectedProducts.length}
        </span>
      </div>
      <span className="font-semibold group-hover:scale-105 transition-transform">
        Compare ({selectedProducts.length}/{maxProducts})
      </span>
    </Link>
  );
};
