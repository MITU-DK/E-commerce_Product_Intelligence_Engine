import { Link, useLocation } from 'react-router-dom';
import { ArrowRight, X } from 'lucide-react';
import { useCompare } from '../hooks/useCompare';

export function CompareFloatingButton() {
  const { selectedProducts, clearCompare } = useCompare();
  const { pathname } = useLocation();
  if (pathname !== '/' || !selectedProducts.length) return null;
  return <aside className="tray" aria-label="Selected products">
    <span role="status">{selectedProducts.length} of 3 selected</span>
    <Link to="/compare">Compare <ArrowRight size={16}/></Link>
    <button type="button" aria-label="Clear comparison" onClick={clearCompare}><X size={18}/></button>
  </aside>;
}
