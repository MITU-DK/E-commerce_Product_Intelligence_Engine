import { NavLink } from 'react-router-dom';
import {
  SlidersHorizontal,
  Heart,
  ChartNoAxesColumn,
  Columns2,
  Layers3,
  ScanSearch,
  Search,
  Sparkles,
  Upload,
} from 'lucide-react';
import { useCompare } from '../hooks/useCompare';

const links = [
  ['Search', '/', Search],
  ['Assistant', '/assistant', Sparkles],
  ['Compare', '/compare', Columns2],
  ['Decide', '/decide', SlidersHorizontal],
  ['Saved', '/saved', Heart],
  ['Upload', '/upload', Upload],
  ['Analytics', '/analytics', ChartNoAxesColumn],
  ['Debugger', '/debug', ScanSearch],
];

export function Navbar() {
  const { selectedProducts } = useCompare();
  return (
    <nav aria-label="Main" className="side">
      <div className="brand">
        <Layers3 size={29} strokeWidth={2.4} aria-hidden />
        Facet
      </div>
      {links.map(([label, path, Icon], i) => (
        <div key={path}>
          {(i === 0 || i === 5) && <p>{i ? 'Workspace' : 'Catalog'}</p>}
          <NavLink to={path} end>
            <Icon aria-hidden size={18} />
            {label}
            {path === '/compare' && selectedProducts.length > 0 && <b>{selectedProducts.length}</b>}
          </NavLink>
        </div>
      ))}
    </nav>
  );
}
