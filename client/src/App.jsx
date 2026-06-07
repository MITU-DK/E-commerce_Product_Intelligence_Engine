import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { SearchPage } from './pages/SearchPage';
import { ComparePage } from './pages/ComparePage';
import { UploadPage } from './pages/UploadPage';
import { UploadProvider } from './context/UploadContext';
import { CompareProvider } from './context/CompareContext';
import { SearchProvider } from './context/SearchContext';
import { CompareFloatingButton } from './components/CompareFloatingButton';

function App() {
  return (
    <UploadProvider>
      <CompareProvider>
        <SearchProvider>
          <Router>
            <div className="flex flex-col min-h-screen">
              <Navbar />
              <main className="flex-1 flex flex-col">
                <Routes>
                  <Route path="/" element={<SearchPage />} />
                  <Route path="/compare" element={<ComparePage />} />
                  <Route path="/upload" element={<UploadPage />} />
                </Routes>
              </main>
              <CompareFloatingButton />
            </div>
          </Router>
        </SearchProvider>
      </CompareProvider>
    </UploadProvider>
  );
}

export default App;


