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
      const { id } = await request('jobs', { json: { revision: state.revision } });
      const end = Date.now() + 900000;
      let payload;
      while (Date.now() < end) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        const {
          jobs: [job],
        } = await request('jobs?job_id=' + id);
        if (!job || job.state === 'superseded') throw new Error('A newer upload replaced this job.');
        if (job.state === 'failed') throw new Error('Indexing failed after retries. Check job history.');
        if (job.state === 'done') {
          payload = job.report;
          break;
        }
      }
      if (!payload) throw new Error('Job still pending. Check publication history for progress.');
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
    state,
    busy,
    handleUpload,
    handleEmbed,
    handleFileChange(event) {
      select(event.target.files[0]);
      event.target.value = '';
    },
    handleDragOver(event) {
      event.preventDefault();
    },
    handleDrop(event) {
      event.preventDefault();
      select(event.dataTransfer.files[0]);
    },
  };
}
