import { Assistant } from './pages/Assistant';
import { Decisions } from './pages/Decisions';
import { Account } from './context/Account';
import { Saved } from './pages/Saved';
import { useEffect, useRef } from 'react';
import { DebuggerPage } from './pages/DebuggerPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { BrowserRouter as Router, Routes, Route, useLocation } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { SearchPage } from './pages/SearchPage';
import { ComparePage } from './pages/ComparePage';
import { UploadPage } from './pages/UploadPage';
import { UploadProvider } from './context/UploadContext';
import { CompareProvider } from './context/CompareContext';
import { SearchProvider } from './context/SearchContext';
import { CompareFloatingButton } from './components/CompareFloatingButton';

function NavigationFocus() {
  const { pathname } = useLocation();
  const previous = useRef(pathname);
  useEffect(() => {
    const heading = document.querySelector('main h1');
    document.title = (heading?.textContent || 'Catalog') + ' · Facet';
    if (previous.current !== pathname && heading) {
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
    previous.current = pathname;
  }, [pathname]);
  return null;
}

function App() {
  return (
    <Account>
      <UploadProvider>
        <CompareProvider>
          <SearchProvider>
            <Router>
              <div className="frame">
                <a className="skipNav" href="#content">
                  Skip to content
                </a>
                <NavigationFocus />
                <Navbar />
                <main id="content" tabIndex={-1} className="page">
                  <Routes>
                    <Route path="/decide" element={<Decisions />} />
                    <Route path="/saved" element={<Saved />} />
                    <Route path="/" element={<SearchPage />} />
                    <Route path="/assistant" element={<Assistant />} />
                    <Route path="/compare" element={<ComparePage />} />
                    <Route path="/upload" element={<UploadPage />} />
                    <Route path="/analytics" element={<AnalyticsPage />} />
                    <Route path="/debug" element={<DebuggerPage />} />
                  </Routes>
                </main>
                <CompareFloatingButton />
              </div>
            </Router>
          </SearchProvider>
        </CompareProvider>
      </UploadProvider>
    </Account>
  );
}

export default App;
