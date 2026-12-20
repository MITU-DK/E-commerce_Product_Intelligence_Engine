import { useContext } from 'react';
import { UploadContext, SearchContext, CompareContext } from '../context/contexts';
import { request } from '../api';

export function useUpload() {
  const { state, dispatch } = useContext(UploadContext);
  const search = useContext(SearchContext);
  const compare = useContext(CompareContext);
  const busy = state.uploadStatus.type === 'loading' || state.embedStatus.type === 'loading';

  function select(file) {
    if (!file || busy) return;
    if (!/\.(csv|json)$/i.test(file.name) || file.size > 50 * 1024 * 1024) {
      dispatch({ type: 'INVALID_FILE' });
      return;
    }
    dispatch({ type: 'SET_FILE', payload: file });
  }

  async function handleUpload(event) {
    event.preventDefault();
    if (!state.file || busy) return;
    dispatch({ type: 'UPLOAD_START' });
    const form = new FormData();
    form.append('file', state.file);
    try {
      const payload = await request('upload-catalog', { form });
      dispatch({ type: 'UPLOAD_SUCCESS', payload });
    } catch (error) {
      dispatch({ type: 'UPLOAD_ERROR', payload: error.message });
    }
  }

  async function handleEmbed() {
    if (!state.revision || busy) return;
    dispatch({ type: 'EMBED_START' });
    try {
      const payload = await request('embed-catalog', { json: { revision: state.revision } });
      dispatch({ type: 'EMBED_SUCCESS', payload });
      if (payload.mode !== 'unchanged') {
        search.dispatch({ type: 'CLEAR_RESULTS' });
        compare.dispatch({ type: 'CLEAR_COMPARE' });
      }
    } catch (error) {
      dispatch({ type: 'EMBED_ERROR', payload: error.message });
    }
  }

  return {
    state, busy, handleUpload, handleEmbed,
    handleFileChange(event) {
      select(event.target.files[0]);
      event.target.value = '';
    },
    handleDragOver(event) { event.preventDefault(); },
    handleDrop(event) {
      event.preventDefault();
      select(event.dataTransfer.files[0]);
    },
  };
}
