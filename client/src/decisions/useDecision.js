import { useEffect, useState } from 'react';
import { request } from '../api';
import { preset, templates } from './model.js';

const DEBOUNCE_MS = 180;

// Owns the scenario being edited, the server's answer for exactly that scenario, and undo and pin history.
export function useDecision(startingScenario) {
  const [s, set] = useState(() => startingScenario || preset('laptop'));
  const [response, receive] = useState(null);
  const [previous, setPrevious] = useState(null);
  const [saved, pin] = useState(null);
  // An answer only counts while it belongs to the scenario on screen.
  const current = response?.input === s ? response : null;
  const data = current?.error || response?.input.category !== s.category ? null : response?.data;
  const best = data?.options[0];
  const item = data?.options.find((o) => o.id === s.selected) || best;

  function change(next) {
    setPrevious({ ...s, version: s.version || data?.version });
    set({ ...next, version: next.version || s.version || data?.version });
  }

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        if (Object.values(s.goals).some((g) => g.target === '' || g.target < 0))
          throw new Error('Enter a valid target for each requirement.');
        const value = await request('decisions', { json: s, signal: controller.signal });
        if (!controller.signal.aborted) receive({ input: s, data: value });
      } catch (e) {
        if (!controller.signal.aborted) receive({ input: s, error: e.message });
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [s]);

  function apply(edits) {
    const goals = { ...s.goals, ...edits };
    for (const k in goals) if (!goals[k]) delete goals[k];
    change({ ...s, selected: null, goals });
  }

  function undo() {
    set(previous);
    setPrevious(null);
  }

  function reset() {
    set(preset(s.category in templates ? s.category : 'laptop'));
    setPrevious(null);
    pin(null);
  }

  return { s, response, current, data, best, item, previous, saved, pin, change, apply, undo, reset };
}
