import { AvatarUser, AvatarAI } from './Avatar';
import { ToolCard } from './ToolCard';
import type { Message, MessagePart as MessagePartType } from '../types';
import { ReactNode } from 'react';

/* ─── Inline markdown (bold, code, links) ─── */
function inlineParts(line: string): ReactNode[] {
  const out: ReactNode[] = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let key = 0;

  while ((m = regex.exec(line)) !== null) {
    if (m.index > last) out.push(line.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith('**')) {
      out.push(
        <strong key={'k' + key++} style={{ fontWeight: 600 }}>
          {tok.slice(2, -2)}
        </strong>,
      );
    } else {
      out.push(
        <code
          key={'k' + key++}
          style={{
            fontFamily: 'var(--font-mono)',
            fontSize: 13,
            background: 'var(--code-bg)',
            borderRadius: 4,
            padding: '2px 4px',
          }}
        >
          {tok.slice(1, -1)}
        </code>,
      );
    }
    last = m.index + tok.length;
  }
  if (last < line.length) out.push(line.slice(last));
  return out.length ? out : [line || '\u00a0'];
}

/* ─── Markdown table parser ─── */
function isTableRow(line: string): boolean {
  return line.trim().startsWith('|') && line.trim().endsWith('|');
}

function isSeparator(line: string): boolean {
  return /^\|[\s\-:|]+\|$/.test(line.trim());
}

function parseCells(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => c.trim());
}

function renderTable(lines: string[]): ReactNode {
  const headerLine = lines[0];
  const dataLines = lines.slice(2); // skip separator
  const headers = parseCells(headerLine);

  return (
    <div style={{ overflowX: 'auto', borderRadius: 4, border: '1px solid var(--border)' }}>
      <table className="tool-result-table">
        <thead>
          <tr>
            {headers.map((h, i) => (
              <th key={i}>{...inlineParts(h)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {dataLines.map((row, ri) => {
            const cells = parseCells(row);
            return (
              <tr key={ri}>
                {cells.map((cell, ci) => {
                  const isNum = /^[\d,.$%-]+$/.test(cell.trim()) && cell.trim().length > 0;
                  return (
                    <td key={ci} className={isNum ? 'num' : ''}>
                      {...inlineParts(cell)}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/* ─── Full markdown renderer with headings, tables, HR ─── */
function renderText(text: string): ReactNode[] {
  const lines = text.split('\n');
  const nodes: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Check for table block (3+ consecutive | lines)
    if (isTableRow(line) && i + 2 < lines.length && isSeparator(lines[i + 1])) {
      const tableLines: string[] = [line, lines[i + 1]];
      i += 2;
      while (i < lines.length && isTableRow(lines[i]) && !isSeparator(lines[i])) {
        tableLines.push(lines[i]);
        i++;
      }
      nodes.push(<div key={'t' + i}>{renderTable(tableLines)}</div>);
      continue;
    }

    // Horizontal rule
    if (/^---+$/.test(line.trim())) {
      nodes.push(
        <hr
          key={i}
          style={{
            border: 'none',
            borderTop: '1px solid var(--border)',
            margin: '8px 0',
          }}
        />,
      );
      i++;
      continue;
    }

    // Headings
    const headingMatch = line.match(/^(#{1,4})\s+(.+)/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const sizes: Record<number, { fontSize: number; lineHeight: string }> = {
        1: { fontSize: 22, lineHeight: '28px' },
        2: { fontSize: 18, lineHeight: '24px' },
        3: { fontSize: 15, lineHeight: '20px' },
        4: { fontSize: 13, lineHeight: '20px' },
      };
      const style = sizes[level] || sizes[4];
      nodes.push(
        <div
          key={i}
          style={{
            ...style,
            fontWeight: 600,
            color: 'var(--foreground)',
            marginTop: level <= 2 ? 16 : 8,
            marginBottom: 4,
          }}
        >
          {...inlineParts(headingMatch[2])}
        </div>,
      );
      i++;
      continue;
    }

    // Bullet list
    if (/^\s*[-*]\s/.test(line)) {
      nodes.push(
        <div key={i} className="cm-bullet">
          <span className="cm-dot" />
          <span>{...inlineParts(line.replace(/^\s*[-*]\s/, ''))}</span>
        </div>,
      );
      i++;
      continue;
    }

    // Numbered list
    if (/^\s*\d+[.)]\s/.test(line)) {
      const num = line.match(/^\s*(\d+)/)?.[1] || '1';
      nodes.push(
        <div key={i} style={{ display: 'flex', gap: 8, paddingLeft: 4 }}>
          <span
            style={{
              color: 'var(--muted-foreground)',
              fontWeight: 600,
              fontSize: 12,
              minWidth: 16,
              flexShrink: 0,
            }}
          >
            {num}.
          </span>
          <span>{...inlineParts(line.replace(/^\s*\d+[.)]\s/, ''))}</span>
        </div>,
      );
      i++;
      continue;
    }

    // Regular line
    nodes.push(
      <div key={i} className="cm-line">
        {...inlineParts(line)}
      </div>,
    );
    i++;
  }

  return nodes;
}

/* ─── MessagePart component ─── */
function MessagePartView({ part, streaming }: { part: MessagePartType; streaming: boolean }) {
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

/* ─── MessageRow ─── */
export function MessageRow({ message }: { message: Message }) {
  const { role, parts, _streaming } = message;

  return (
    <div style={{ display: 'flex', gap: 14, marginBottom: 28 }}>
      {role === 'user' ? <AvatarUser /> : <AvatarAI />}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div
          style={{
            fontSize: 12,
            fontWeight: 600,
            color: 'var(--foreground)',
            marginBottom: 6,
            display: 'flex',
            alignItems: 'center',
            gap: 8,
          }}
        >
          {role === 'user' ? 'You' : 'Radius Agent'}
          {role === 'assistant' && (
            <span style={{ fontSize: 11, color: 'var(--muted-foreground)', fontWeight: 400 }}>
              · Claude Sonnet 4.6
            </span>
          )}
        </div>
        <div
          style={{
            fontSize: 14,
            lineHeight: '24px',
            color: 'var(--foreground)',
            display: 'flex',
            flexDirection: 'column',
            gap: 12,
          }}
        >
          {parts.map((p, i) => (
            <MessagePartView
              key={i}
              part={p}
              streaming={!!_streaming && i === parts.length - 1 && p.type === 'text'}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
