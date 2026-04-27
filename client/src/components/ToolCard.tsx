import { useState } from 'react';
import type { ToolPart, ToolResult } from '../types';

interface ToolCardProps {
  part: ToolPart;
  defaultOpen?: boolean;
}

function ToolResultView({ result }: { result: ToolResult }) {
  if ('columns' in result && Array.isArray(result.columns) && Array.isArray(result.rows)) {
    return (
      <table className="tool-result-table">
        <thead>
          <tr>
            {result.columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell: string | number, j: number) => (
                <td key={j} className={typeof cell === 'number' ? 'num' : ''}>
                  {typeof cell === 'number' ? cell.toLocaleString() : cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  return <pre>{JSON.stringify(result, null, 2)}</pre>;
}

export function ToolCard({ part, defaultOpen = false }: ToolCardProps) {
  const [open, setOpen] = useState(defaultOpen);
  const { status, tool, args, result, ms } = part;

  const statusLabel =
    status === 'pending' ? (
      <span className="dots">
        <span />
        <span />
        <span />
      </span>
    ) : status === 'ok' ? (
      `${ms ?? 0}ms`
    ) : (
      'error'
    );

  return (
    <div className={'tool-card' + (status === 'pending' ? ' is-pending' : '')}>
      <div
        className={'tool-card-head' + (open ? ' open' : '')}
        onClick={() => setOpen((o) => !o)}
      >
        <svg className="chev" width="10" height="10" viewBox="0 0 16 16">
          <path
            fill="currentColor"
            fillRule="evenodd"
            d="M8.917 8 6 5.053 7.042 4 11 8l-3.958 4L6 10.947z"
          />
        </svg>
        <div className="tool-icon">
          <svg width="10" height="10" viewBox="0 0 16 16">
            <path
              fill="currentColor"
              d="M6.122 2.853a.5.5 0 0 1 .025.707L4.56 5.25h5.69a3.75 3.75 0 0 1 0 7.5h-1v-1.5h1a2.25 2.25 0 0 0 0-4.5H4.56l1.587 1.69a.5.5 0 1 1-.732.682l-2.5-2.665a.5.5 0 0 1 0-.682l2.5-2.665a.5.5 0 0 1 .707-.025z"
            />
          </svg>
        </div>
        <span className="tool-name">{tool}</span>
        <span className={'tool-status ' + status}>{statusLabel}</span>
      </div>
      {open && (
        <>
          {Object.keys(args).length > 0 && (
            <div className="tool-card-body">
              {Object.entries(args).map(([k, v]) => (
                <div className="arg-row" key={k}>
                  <span className="arg-key">{k}:</span>
                  <span className="arg-val">
                    {typeof v === 'string'
                      ? v.length > 80
                        ? v.slice(0, 80) + '\u2026'
                        : v
                      : JSON.stringify(v)}
                  </span>
                </div>
              ))}
            </div>
          )}
          {result && status !== 'pending' && <ToolResultView result={result} />}
        </>
      )}
    </div>
  );
}
