import { useUpload } from '../hooks/useUpload';

// UploadPage is now a pure UI component.
// It has zero business logic — it just reads state and calls handlers from useUpload().
export default function UploadPage() {
  const {
    state,
    handleFileChange,
    handleDragOver,
    handleDrop,
    handleUpload,
    handleEmbed,
  } = useUpload();

  const { file, uploadStatus, uploadDone, embedStatus } = state;

  return (
    <div className="flex-1 min-h-screen py-12 px-6">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-3xl sm:text-4xl font-serif font-extrabold text-ink mb-2">
          Upload Catalog
        </h1>
        <p className="text-ink-light mb-8">
          Import product catalogs in CSV or JSON format to feed the Intelligence Engine.
        </p>

        {/* ── Step 1: Upload File ── */}
        <form onSubmit={handleUpload} className="space-y-6">
          <div
            onDragOver={handleDragOver}
            onDrop={handleDrop}
            className="border border-dashed border-black/15 hover:border-mint bg-white/50 hover:bg-white rounded-3xl p-12 text-center cursor-pointer transition-all duration-300 relative group shadow-sm"
          >
            <input
              type="file"
              onChange={handleFileChange}
              accept=".csv,.json"
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
            <div className="flex flex-col items-center">
              <div className="w-16 h-16 rounded-2xl bg-paper group-hover:bg-mint/30 text-ink-light group-hover:text-ink flex items-center justify-center shadow-sm transition-all duration-300 mb-4 border border-black/5 group-hover:border-mint/20">
                <svg className="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.5" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"></path>
                </svg>
              </div>
              <p className="text-base text-ink font-medium mb-1">
                {file ? file.name : 'Drag & drop your file here, or click to browse'}
              </p>
              <p className="text-xs text-ink-light">Supports .CSV and .JSON catalogs up to 50MB</p>
            </div>
          </div>

          {uploadStatus.type === 'error' && (
            <div className="bg-red-500/10 border border-red-500/20 text-red-700 text-sm px-4 py-3 rounded-xl">
              {uploadStatus.message}
            </div>
          )}

          {uploadStatus.type === 'success' && (
            <div className="bg-mint/20 border border-mint/40 text-ink text-sm px-4 py-3 rounded-xl flex items-start gap-2">
              <svg className="w-5 h-5 flex-shrink-0 mt-0.5 text-ink-light" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
              </svg>
              <span>{uploadStatus.message}</span>
            </div>
          )}

          {uploadStatus.type === 'loading' && (
            <div className="bg-mint/10 border border-mint/20 text-ink text-sm px-4 py-3 rounded-xl flex items-center gap-3">
              <div className="w-4 h-4 border-2 border-ink border-t-transparent rounded-full animate-spin"></div>
              <span>{uploadStatus.message}</span>
            </div>
          )}

          {file && uploadStatus.type !== 'loading' && (
            <button
              type="submit"
              className="w-full bg-mint hover:bg-mint-hover text-ink font-semibold py-3 px-4 rounded-xl shadow-sm transition-all duration-200"
            >
              Upload &amp; Process Catalog
            </button>
          )}
        </form>

        {/* ── Step 2: Generate Embeddings ── */}
        {uploadDone && (
          <div className="mt-8 border border-black/10 rounded-3xl p-8 bg-white/60 shadow-sm">
            <div className="flex items-center gap-3 mb-3">
              <div className="w-8 h-8 rounded-xl bg-indigo-100 flex items-center justify-center text-indigo-600 font-bold text-sm">2</div>
              <h2 className="text-lg font-semibold text-ink">Generate AI Vector Embeddings</h2>
            </div>
            <p className="text-sm text-ink-light mb-5">
              Convert the uploaded catalog into semantic vectors using{' '}
              <span className="font-medium text-ink">all-MiniLM-L6-v2</span> and index them into{' '}
              <span className="font-medium text-ink">Qdrant</span>. This makes your catalog searchable by natural language.
            </p>

            {embedStatus.type === 'idle' && (
              <button
                onClick={handleEmbed}
                className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-semibold py-3 px-4 rounded-xl shadow-sm transition-all duration-200"
              >
                ✦ Generate Vector Embeddings
              </button>
            )}

            {embedStatus.type === 'loading' && (
              <div className="bg-indigo-50 border border-indigo-200 text-indigo-800 text-sm px-4 py-3 rounded-xl flex items-center gap-3">
                <div className="w-4 h-4 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin"></div>
                <span>{embedStatus.message}</span>
              </div>
            )}

            {embedStatus.type === 'success' && (
              <div className="bg-indigo-50 border border-indigo-300 text-indigo-900 text-sm px-4 py-3 rounded-xl flex items-start gap-2">
                <svg className="w-5 h-5 flex-shrink-0 mt-0.5 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <span>{embedStatus.message}</span>
              </div>
            )}

            {embedStatus.type === 'error' && (
              <div className="bg-red-50 border border-red-200 text-red-700 text-sm px-4 py-3 rounded-xl">
                {embedStatus.message}
              </div>
            )}
          </div>
        )}

      </div>
    </div>
  );
}
