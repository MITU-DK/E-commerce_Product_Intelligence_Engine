import { Link } from 'react-router-dom';
import { useUpload } from '../hooks/useUpload';

function Status({ status }) {
  if (!status.message) return null;
  const failed = status.type === 'error';
  return <p role={failed ? 'alert' : 'status'} className={failed ? 'text-red-800' : 'text-[#354fd1]'}>{status.message}</p>;
}

export function UploadPage() {
  const { state, busy, handleFileChange, handleDragOver, handleDrop, handleUpload, handleEmbed } = useUpload();
  const { file, uploadStatus, revision, embedStatus } = state;
  const action = 'px-5 py-3 rounded-lg bg-[#354fd1] text-white cursor-pointer disabled:opacity-60';
  return <div className="w-[91%] max-w-3xl mx-auto my-12 space-y-5 pb-24">
    <h1 className="text-4xl font-serif font-semibold tracking-tight">Upload catalog</h1>
    <p>Check your file before publishing. Searches continue using the current catalog until indexing succeeds.</p>
    <section className="border-y border-black/15 py-6 space-y-4">
      <h2 className="text-2xl font-semibold">1. Check your products</h2>
      <p>Use CSV or JSON up to 50 MB. Each product needs a name and a price in rupees. Include a stable ID for updates.</p>
      <details>
        <summary className="cursor-pointer text-[#354fd1]">Example CSV</summary>
        <pre className="overflow-auto p-4 text-xs bg-white mt-2">{'id,name,brand,category,price,ram,storage\nA1,Dell Studio,Dell,laptop,42999,16GB,512GB'}</pre>
      </details>
      <form onSubmit={handleUpload} className="space-y-4">
        <label onDragOver={handleDragOver} onDrop={handleDrop}
          className="block relative rounded-lg border border-dashed border-black/40 text-center p-8 bg-white focus-within:outline-2">
          <input type="file" accept=".csv,.json" onChange={handleFileChange} disabled={busy}
            aria-label="Catalog file" className="absolute inset-0 w-full h-full opacity-0 cursor-pointer" />
          <span className="break-all">{file ? file.name : 'Drop a file here or choose one from your device'}</span>
        </label>
        <Status status={uploadStatus} />
        {file && <button disabled={busy} className={action} type="submit">Upload &amp; Process Catalog</button>}
      </form>
    </section>
    <section className="space-y-4">
      <h2 className="text-2xl font-semibold">2. Publish to search</h2>
      {!revision ? <p>Upload a valid file to enable indexing.</p> : <>
        <p className="text-sm text-ink-light">Revision <code>{revision.slice(0,12)}</code></p>
        <Status status={embedStatus} />
        {embedStatus.type === 'success'
          ? <Link to="/" className="inline-block underline">Search the updated catalog →</Link>
          : <><p>This replaces the searchable catalog. Products missing from this file will leave search results.</p>
            <button className={action} disabled={busy} onClick={handleEmbed}>
              {embedStatus.type === 'error' ? 'Retry indexing' : 'Index catalog'}
            </button></>}
      </>}
    </section>
  </div>;
}
