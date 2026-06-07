import { Link, useLocation } from 'react-router-dom';

export const Navbar = () => {
  const location = useLocation(); // used for tracking the current path(route).  

  const navItems = [
    { name: 'Search Engine', path: '/' },
    { name: 'Compare Products', path: '/compare' },
    { name: 'Upload Catalog', path: '/upload' },
  ];

  return (
    <nav className="sticky top-0 z-50 backdrop-blur-md bg-paper/90 border-b border-black/5 px-6 py-4">
      <div className="max-w-7xl mx-auto flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="w-10 h-10 rounded-xl bg-mint flex items-center justify-center shadow-sm">
            <svg className="w-6 h-6 text-ink" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path>
            </svg>
          </div>
          <span className="text-2xl font-serif font-bold text-ink tracking-tight">
            Intelligence Engine
          </span>
        </div>

        <div className="flex space-x-2">
          {navItems.map((item) => {
            const isActive = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`px-4 py-2 rounded-full text-sm font-medium transition-all duration-300 ${isActive
                  ? 'bg-ink text-white shadow-sm'
                  : 'text-ink-light hover:text-ink hover:bg-black/5'
                  }`}
              >
                {item.name}
              </Link>
            );
          })}
        </div>
      </div>
    </nav>
  );
}
