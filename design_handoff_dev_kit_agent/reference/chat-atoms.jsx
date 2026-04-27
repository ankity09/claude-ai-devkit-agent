/* global React, renderText */
// Shared UI atoms used across all variations: ToolCard, MessageBubble, Composer

function ToolCard({ part, defaultOpen = false }) {
  const [open, setOpen] = React.useState(defaultOpen);
  const status = part.status || 'ok';
  const tool = part.tool;
  const args = part.args || {};
  const result = part.result;

  const statusLabel =
    status === 'pending' ? React.createElement('span', { className: 'dots' },
      React.createElement('span'), React.createElement('span'), React.createElement('span')) :
    status === 'ok' ? `${part.ms ?? 0}ms` :
    'error';

  return (
    <div className={'tool-card' + (status === 'pending' ? ' is-pending' : '')}>
      <div className={'tool-card-head' + (open ? ' open' : '')} onClick={() => setOpen(o => !o)}>
        <svg className="chev" width="10" height="10" viewBox="0 0 16 16"><path fill="currentColor" fillRule="evenodd" d="M8.917 8 6 5.053 7.042 4 11 8l-3.958 4L6 10.947z"/></svg>
        <div className="tool-icon">⚒</div>
        <span className="tool-name">{tool}</span>
        <span className={'tool-status ' + status}>{statusLabel}</span>
      </div>
      {open && (
        <>
          {Object.keys(args).length > 0 && (
            <div className="tool-card-body">
              {Object.entries(args).map(([k, v]) => (
                <div className="row" key={k}>
                  <span className="k">{k}:</span>
                  <span className="v">{typeof v === 'string' ? (v.length > 80 ? v.slice(0, 80) + '…' : v) : JSON.stringify(v)}</span>
                </div>
              ))}
            </div>
          )}
          {result && status !== 'pending' && <ToolResult result={result} />}
        </>
      )}
    </div>
  );
}

function ToolResult({ result }) {
  // Tabular result?
  if (Array.isArray(result.columns) && Array.isArray(result.rows)) {
    return (
      <table className="tool-result-table">
        <thead><tr>{result.columns.map(c => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {result.rows.map((r, i) => (
            <tr key={i}>{r.map((cell, j) => (
              <td key={j} className={typeof cell === 'number' ? 'num' : ''}>
                {typeof cell === 'number' ? cell.toLocaleString() : cell}
              </td>
            ))}</tr>
          ))}
        </tbody>
      </table>
    );
  }
  return <pre>{JSON.stringify(result, null, 2)}</pre>;
}

function MessagePart({ part, streaming }) {
  if (part.type === 'text') {
    return (
      <div className={'msg-text' + (streaming ? ' streaming-caret' : '')}>
        {renderText(part.text)}
      </div>
    );
  }
  if (part.type === 'tool') {
    return <ToolCard part={part} defaultOpen={part.status === 'pending'} />;
  }
  return null;
}

function Composer({ onSend, disabled, onStop, streaming, placeholder = 'Ask anything about your data, jobs, or workspace...' }) {
  const [val, setVal] = React.useState('');
  const taRef = React.useRef(null);

  React.useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 200) + 'px';
  }, [val]);

  const submit = () => {
    if (!val.trim() || disabled) return;
    onSend(val);
    setVal('');
  };

  return (
    <div className="composer-wrap">
      <textarea
        ref={taRef}
        className="composer-input"
        rows={1}
        placeholder={placeholder}
        value={val}
        onChange={e => setVal(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <div className="composer-row">
        <button className="composer-chip" title="Attach context">
          <svg width="12" height="12" viewBox="0 0 16 16"><path fill="currentColor" d="M7.25 1v6.25H1v1.5h6.25V15h1.5V8.75H15v-1.5H8.75V1z"/></svg>
          Add context
        </button>
        <button className="composer-chip" title="Tool catalog">
          <svg width="12" height="12" viewBox="0 0 16 16"><path fill="currentColor" d="M3.5 1.5h9v1h-9zM2 4h12v1H2zM3.5 7h9v1h-9zM2 10h12v1H2zM3.5 13h9v1h-9z"/></svg>
          Tools
        </button>
        <span className="spacer" />
        <span style={{ fontSize: 11, color: 'var(--muted-foreground)' }}>
          claude-sonnet-4-6
        </span>
        {streaming ? (
          <button className="composer-send" style={{ background: 'var(--neutral-700)' }} onClick={onStop}>
            <svg width="10" height="10" viewBox="0 0 16 16"><rect width="10" height="10" x="3" y="3" fill="currentColor" rx="1"/></svg>
          </button>
        ) : (
          <button className="composer-send" onClick={submit} disabled={!val.trim()}>
            <svg width="14" height="14" viewBox="0 0 16 16"><path fill="currentColor" d="M8 1.5 13.5 7l-1.06 1.06L8.75 4.37V14.5h-1.5V4.37L3.56 8.06 2.5 7z"/></svg>
          </button>
        )}
      </div>
    </div>
  );
}

function AvatarUser({ initials = 'AY' }) {
  return <div className="avatar avatar-user">{initials}</div>;
}
function AvatarAI() {
  return (
    <div className="avatar avatar-ai">
      <svg width="14" height="14" viewBox="0 0 16 16"><path fill="currentColor" d="M8 1l1.5 4.5L14 7l-4.5 1.5L8 13l-1.5-4.5L2 7l4.5-1.5z"/></svg>
    </div>
  );
}

Object.assign(window, { ToolCard, MessagePart, Composer, AvatarUser, AvatarAI });
