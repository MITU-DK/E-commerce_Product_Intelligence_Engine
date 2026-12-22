import { useEffect, useRef, useState } from 'react';
import { Send } from 'lucide-react';
import { request } from '../api';
import { loosen, toCard } from '../assistant';
import { ProductRow } from '../components/ProductRow';
import { formatRule } from '../productDisplay';
import './search.css';
import './assistant.css';

const examples = [
  'I need a laptop for college under 60k, not HP',
  'Phone with a good camera under ₹55,000',
  'OLED laptop under 50000 with 16GB RAM',
];
const empty = { messages: [], answer: null };
const KEY = 'assistant';

function restore() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY)) ?? empty;
  } catch {
    return empty;
  }
}

export function Assistant() {
  const [chat, setChat] = useState(restore);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const end = useRef(null);
  const { messages, answer } = chat;

  useEffect(() => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(chat));
    } catch {
      /* The conversation still works when browser storage is unavailable. */
    }
    end.current?.scrollIntoView({ block: 'nearest' });
  }, [chat]);

  async function send(content) {
    const said = content.trim();
    if (!said || busy) return;
    // The server keeps no session: it reads the recent turns and the products on screen.
    const history = [...messages, { role: 'user', content: said }].slice(-19);
    setChat({ messages: history, answer });
    setText('');
    setError('');
    setBusy(true);
    try {
      const data = await request('agent', {
        json: {
          messages: history.map(({ role, content }) => ({ role, content: content.slice(0, 1000) })),
          shown: answer?.products.map((product) => product.product_id) ?? [],
        },
      });
      setChat({ messages: [...history, { role: 'assistant', content: data.reply }], answer: data });
    } catch (e) {
      setChat({ messages, answer });
      setText(said);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    send(text);
  }

  const limits = answer?.limits ?? {};
  return (
    <div className="shop">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1>Shopping assistant</h1>
        {messages.length > 0 && (
          <button type="button" className="labLink" onClick={() => setChat(empty)} disabled={busy}>
            New conversation
          </button>
        )}
      </div>
      <p className="subtle">
        Limits you state are enforced on every search, and prices and specs come from the catalog.
      </p>
      {!messages.length && (
        <div className="examples">
          <span>Try</span>
          {examples.map((example) => (
            <button key={example} onClick={() => send(example)}>
              {example}
            </button>
          ))}
        </div>
      )}
      <div className="chat" aria-live="polite">
        {messages.map((message, i) => (
          <p key={i} className={message.role}>
            <span className="sr-only">{message.role === 'user' ? 'You: ' : 'Assistant: '}</span>
            {message.content}
          </p>
        ))}
        {busy && <p role="status">Looking through the catalog…</p>}
      </div>
      {error && <p role="alert">{error}</p>}
      {answer?.source === 'search' && answer.reason !== 'unsupported_figures' && (
        <p className="subtle">The language model is unavailable, so this is a plain catalog search.</p>
      )}
      {loosen(answer?.tradeoffs?.single_changes).length > 0 && (
        <div className="examples">
          <span>Loosen one limit</span>
          {loosen(answer.tradeoffs.single_changes)
            .slice(0, 3)
            .map((change) => (
              <button key={change.text} disabled={busy} onClick={() => send(change.text)}>
                {change.text} · {change.matches} {change.matches === 1 ? 'match' : 'matches'}
              </button>
            ))}
        </div>
      )}
      <form onSubmit={submit} className="searchBox">
        <input
          aria-label="Message the assistant"
          value={text}
          maxLength={1000}
          placeholder={messages.length ? 'Ask a follow-up' : 'What are you shopping for?'}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" disabled={busy || !text.trim()}>
          <Send aria-hidden size={16} /> Send
        </button>
      </form>
      <div ref={end} />
      {answer && (
        <section aria-label="What the assistant used">
          <div className="shopRules">
            {Object.keys(limits)
              .filter((key) => !key.endsWith('_exclusive'))
              .map((key) => (
                <span key={key}>{formatRule(key, limits)}</span>
              ))}
          </div>
          {answer.steps.length > 0 && (
            <details className="steps">
              <summary>
                How this answer was built · {answer.steps.length} steps · {Math.round(answer.elapsed_ms)} ms
              </summary>
              <ol>
                {answer.steps.map((step, i) => (
                  <li key={i}>
                    <code>{step.tool}</code> {JSON.stringify(step.arguments)}
                    {!step.ok && ' (rejected)'}
                  </li>
                ))}
              </ol>
            </details>
          )}
          {answer.closest && <p>Closest options. Each one misses at least one of your limits.</p>}
          <div className="cards">
            {answer.products.map((product) => (
              <ProductRow
                key={product.product_id}
                preference="similarity"
                product={toCard(product, answer.version)}
                query={messages.findLast((m) => m.role === 'user')?.content ?? ''}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
