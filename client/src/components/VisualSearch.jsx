import { Camera } from 'lucide-react';
import { useRef, useState } from 'react';
import { request } from '../api';

export function VisualSearch({ run }) {
  const picker = useRef(null);
  const [busy, start] = useState(false);
  const [error, fail] = useState('');
  async function search(e) {
    const photo = e.target.files[0];
    if (!photo) return;
    e.target.value = '';
    if (photo.size > 5242880) return fail('Use an image up to 5 MB.');
    const form = new FormData();
    form.append('file', photo);
    start(true);
    fail('');
    try {
      const started = performance.now();
      const data = await request('visual', { form });
      data.elapsed = performance.now() - started;
      if (data.fallback) run(data.category, { category: data.category });
      else run(data.category, {}, [], data);
    } catch (err) {
      fail(err.message);
    } finally {
      start(false);
    }
  }
  return (
    <>
      <input ref={picker} hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={search} />
      <button
        type="button"
        disabled={busy}
        onClick={() => picker.current.click()}
        className="tool flex items-center gap-2"
      >
        <Camera size={17} />
        {busy ? 'Matching…' : 'Photo search'}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
