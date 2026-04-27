import { useState } from 'react';
import type { Thread } from '../types';
import { AvatarUser } from './Avatar';
import { CatalogExplorer } from './CatalogExplorer';
import { DocumentsPanel } from './DocumentsPanel';

interface SidebarProps {
  threads: Thread[];
  activeThreadId: string | null;
  onSelectThread: (id: string) => void;
  onNewChat: () => void;
  darkMode: boolean;
  onToggleDark: () => void;
  username: string;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

type SidebarMode = 'chats' | 'catalog' | 'docs';

/* Group threads by time bucket */
function groupThreads(threads: Thread[]) {
  const now = Date.now();
  const day = 86400000;
  const groups: { label: string; items: Thread[] }[] = [];
  const pinned: Thread[] = [];
  const today: Thread[] = [];
  const yesterday: Thread[] = [];
  const earlier: Thread[] = [];

  for (const t of threads) {
    if (t.pinned) {
      pinned.push(t);
      continue;
    }
    const age = now - new Date(t.lastActivityAt || t.when || now).getTime();
    if (age < day) today.push(t);
    else if (age < 2 * day) yesterday.push(t);
    else earlier.push(t);
  }

  if (pinned.length) groups.push({ label: 'Pinned', items: pinned });
  if (today.length) groups.push({ label: 'Today', items: today });
  if (yesterday.length) groups.push({ label: 'Yesterday', items: yesterday });
  if (earlier.length) groups.push({ label: 'Earlier', items: earlier });
  return groups;
}

function timeAgo(dateStr?: string | Date): string {
  if (!dateStr) return '';
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return `${Math.floor(days / 7)}w ago`;
}

function ThreadItem({
  thread,
  active,
  onClick,
}: {
  thread: Thread;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <div
      onClick={onClick}
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
        padding: '8px 10px',
        borderRadius: 4,
        cursor: 'pointer',
        background: active ? 'rgba(34,114,180,0.10)' : 'transparent',
        color: active ? 'var(--primary)' : 'var(--foreground)',
      }}
    >
      <div
        style={{
          fontSize: 13,
          fontWeight: 500,
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}
      >
        {thread.pinned ? '📌 ' : ''}
        {thread.title}
      </div>
      <div
        style={{
          fontSize: 11,
          color: 'var(--muted-foreground)',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          fontFamily: 'var(--font-mono)',
        }}
      >
        {thread.preview || timeAgo(thread.lastActivityAt || thread.when)}
      </div>
    </div>
  );
}

/* ─── Collapse toggle chevron ─── */
function CollapseChevron({ collapsed }: { collapsed: boolean }) {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 16 16"
      style={{
        transition: 'transform 200ms',
        transform: collapsed ? 'rotate(180deg)' : 'rotate(0deg)',
        color: 'var(--muted-foreground)',
      }}
    >
      <path fill="currentColor" d="M10 3L5 8l5 5z" />
    </svg>
  );
}

/* ─── Tab icons ─── */
function ChatTabIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16">
      <path
        fill="currentColor"
        d="M2.5 2A1.5 1.5 0 0 0 1 3.5v7A1.5 1.5 0 0 0 2.5 12H4v2.5l4-2.5h5.5A1.5 1.5 0 0 0 15 10.5v-7A1.5 1.5 0 0 0 13.5 2h-11z"
      />
    </svg>
  );
}

function CatalogTabIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16">
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M8 1c-3.5 0-6 1.12-6 2.5V12.5C2 13.88 4.5 15 8 15s6-1.12 6-2.5V3.5C14 2.12 11.5 1 8 1z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function DocsTabIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16">
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M3.75 1.5A.25.25 0 0 0 3.5 1.75v12.5c0 .138.112.25.25.25h8.5a.25.25 0 0 0 .25-.25V5.5H9.25A1.75 1.75 0 0 1 7.5 3.75V1.5H3.75zM9 1.793V3.75c0 .138.112.25.25.25H11.207L9 1.793zM2 1.75C2 .784 2.784 0 3.75 0h4.586a1.5 1.5 0 0 1 1.06.44l3.164 3.163A1.5 1.5 0 0 1 13 4.664V14.25c0 .966-.784 1.75-1.75 1.75h-8.5A1.75 1.75 0 0 1 1 14.25V1.75z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export function Sidebar({
  threads,
  activeThreadId,
  onSelectThread,
  onNewChat,
  darkMode,
  onToggleDark,
  username,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  const groups = groupThreads(threads);
  const [mode, setMode] = useState<SidebarMode>('chats');

  /* ─── Collapsed sidebar ─── */
  if (collapsed) {
    return (
      <aside
        style={{
          width: 48,
          flexShrink: 0,
          borderRight: '1px solid var(--border)',
          background: 'var(--secondary)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          transition: 'width 200ms ease',
          overflow: 'hidden',
        }}
      >
        {/* Brand logo */}
        <div style={{ padding: '14px 0', borderBottom: '1px solid var(--border)', width: '100%', display: 'flex', justifyContent: 'center' }}>
          <div
            style={{
              width: 22,
              height: 22,
              borderRadius: 5,
              display: 'grid',
              placeItems: 'center',
              background: '#FF3621',
            }}
          >
            <svg width="14" height="14" viewBox="0 0 16 16">
              <path fill="white" d="M3 2h4v4H3zM9 2h4v4H9zM3 8h4v4H3zM9 8h4v4H9z" />
            </svg>
          </div>
        </div>

        {/* New chat */}
        <button
          onClick={onNewChat}
          type="button"
          title="New chat"
          style={{
            margin: '12px 0 4px',
            width: 32,
            height: 32,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'var(--background)',
            border: '1px solid var(--border)',
            borderRadius: 6,
            cursor: 'pointer',
            color: 'var(--foreground)',
          }}
        >
          <svg width="12" height="12" viewBox="0 0 16 16">
            <path fill="currentColor" d="M7.25 1v6.25H1v1.5h6.25V15h1.5V8.75H15v-1.5H8.75V1z" />
          </svg>
        </button>

        {/* Search icon */}
        <button
          type="button"
          title="Search chats"
          style={{
            margin: '4px 0',
            width: 32,
            height: 32,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'none',
            border: 'none',
            borderRadius: 6,
            cursor: 'pointer',
            color: 'var(--muted-foreground)',
          }}
        >
          <svg width="12" height="12" viewBox="0 0 16 16">
            <path
              fill="currentColor"
              fillRule="evenodd"
              d="M8 1a7 7 0 1 0 4.39 12.453l2.55 2.55 1.06-1.06-2.55-2.55A7 7 0 0 0 8 1M2.5 8a5.5 5.5 0 1 1 11 0 5.5 5.5 0 0 1-11 0"
              clipRule="evenodd"
            />
          </svg>
        </button>

        <div style={{ flex: 1 }} />

        {/* Expand toggle */}
        <button
          onClick={onToggleCollapse}
          type="button"
          title="Expand sidebar"
          style={{
            margin: '0 0 12px',
            width: 32,
            height: 32,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'none',
            border: 'none',
            borderRadius: 6,
            cursor: 'pointer',
            color: 'var(--muted-foreground)',
          }}
        >
          <CollapseChevron collapsed={collapsed} />
        </button>
      </aside>
    );
  }

  /* ─── Expanded sidebar ─── */
  return (
    <aside
      style={{
        width: 248,
        flexShrink: 0,
        borderRight: '1px solid var(--border)',
        background: 'var(--secondary)',
        display: 'flex',
        flexDirection: 'column',
        transition: 'width 200ms ease',
      }}
    >
      {/* Brand header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          padding: '14px 16px',
          borderBottom: '1px solid var(--border)',
        }}
      >
        <div
          style={{
            width: 22,
            height: 22,
            borderRadius: 5,
            display: 'grid',
            placeItems: 'center',
            background: '#FF3621',
          }}
        >
          <svg width="14" height="14" viewBox="0 0 16 16">
            <path fill="white" d="M3 2h4v4H3zM9 2h4v4H9zM3 8h4v4H3zM9 8h4v4H9z" />
          </svg>
        </div>
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: 13, fontWeight: 600, letterSpacing: '-0.01em' }}>
            Radius Agent
          </div>
          <div style={{ fontSize: 11, color: 'var(--muted-foreground)' }}>
            Claude · Sonnet 4.6
          </div>
        </div>
        {/* Collapse toggle */}
        <button
          onClick={onToggleCollapse}
          type="button"
          title="Collapse sidebar"
          style={{
            background: 'none',
            border: 'none',
            cursor: 'pointer',
            color: 'var(--muted-foreground)',
            padding: 2,
            display: 'flex',
            alignItems: 'center',
            borderRadius: 4,
          }}
        >
          <CollapseChevron collapsed={collapsed} />
        </button>
      </div>

      {/* New chat button */}
      <button
        onClick={onNewChat}
        type="button"
        style={{
          margin: '12px 12px 8px',
          padding: '8px 12px',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          fontSize: 13,
          fontWeight: 600,
          color: 'var(--foreground)',
          background: 'var(--background)',
          border: '1px solid var(--border)',
          borderRadius: 6,
          cursor: 'pointer',
          boxShadow: 'var(--shadow-db-xs)',
        }}
      >
        <svg width="12" height="12" viewBox="0 0 16 16">
          <path fill="currentColor" d="M7.25 1v6.25H1v1.5h6.25V15h1.5V8.75H15v-1.5H8.75V1z" />
        </svg>
        New chat
        <span
          style={{
            marginLeft: 'auto',
            fontSize: 11,
            color: 'var(--muted-foreground)',
            fontWeight: 400,
            fontFamily: 'var(--font-mono)',
          }}
        >
          ⌘K
        </span>
      </button>

      {/* Search box */}
      <div
        style={{
          margin: '0 12px 8px',
          padding: '6px 10px',
          display: 'flex',
          alignItems: 'center',
          gap: 8,
          fontSize: 12,
          color: 'var(--muted-foreground)',
          background: 'var(--background)',
          border: '1px solid var(--border)',
          borderRadius: 4,
          boxShadow: 'var(--shadow-db-xs)',
        }}
      >
        <svg width="12" height="12" viewBox="0 0 16 16">
          <path
            fill="currentColor"
            fillRule="evenodd"
            d="M8 1a7 7 0 1 0 4.39 12.453l2.55 2.55 1.06-1.06-2.55-2.55A7 7 0 0 0 8 1M2.5 8a5.5 5.5 0 1 1 11 0 5.5 5.5 0 0 1-11 0"
            clipRule="evenodd"
          />
        </svg>
        Search chats
      </div>

      {/* Tab toggle: Chats | Catalog */}
      <div
        style={{
          display: 'flex',
          margin: '0 12px',
          borderBottom: '1px solid var(--border)',
        }}
      >
        <button
          type="button"
          onClick={() => setMode('chats')}
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            padding: '6px 0',
            fontSize: 12,
            fontWeight: 600,
            color: mode === 'chats' ? 'var(--primary)' : 'var(--muted-foreground)',
            background: 'none',
            border: 'none',
            borderBottom: mode === 'chats' ? '2px solid var(--primary)' : '2px solid transparent',
            cursor: 'pointer',
            marginBottom: -1,
          }}
        >
          <ChatTabIcon />
          Chats
        </button>
        <button
          type="button"
          onClick={() => setMode('catalog')}
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            padding: '6px 0',
            fontSize: 12,
            fontWeight: 600,
            color: mode === 'catalog' ? 'var(--primary)' : 'var(--muted-foreground)',
            background: 'none',
            border: 'none',
            borderBottom: mode === 'catalog' ? '2px solid var(--primary)' : '2px solid transparent',
            cursor: 'pointer',
            marginBottom: -1,
          }}
        >
          <CatalogTabIcon />
          Catalog
        </button>
        <button
          type="button"
          onClick={() => setMode('docs')}
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            padding: '6px 0',
            fontSize: 12,
            fontWeight: 600,
            color: mode === 'docs' ? 'var(--primary)' : 'var(--muted-foreground)',
            background: 'none',
            border: 'none',
            borderBottom: mode === 'docs' ? '2px solid var(--primary)' : '2px solid transparent',
            cursor: 'pointer',
            marginBottom: -1,
          }}
        >
          <DocsTabIcon />
          Docs
        </button>
      </div>

      {/* Content area: thread list or catalog explorer */}
      <div
        className="slim-scroll"
        style={{ flex: 1, overflowY: 'auto', padding: mode === 'chats' ? '4px 8px 12px' : '0' }}
      >
        {mode === 'chats' ? (
          <>
            {groups.length === 0 && (
              <div
                style={{
                  padding: '24px 8px',
                  textAlign: 'center',
                  fontSize: 12,
                  color: 'var(--muted-foreground)',
                }}
              >
                No conversations yet
              </div>
            )}
            {groups.map((group) => (
              <div key={group.label}>
                <div
                  style={{
                    padding: '12px 8px 4px',
                    fontSize: 11,
                    fontWeight: 600,
                    color: 'var(--muted-foreground)',
                    textTransform: 'uppercase',
                    letterSpacing: '0.06em',
                  }}
                >
                  {group.label}
                </div>
                {group.items.map((t) => (
                  <ThreadItem
                    key={t.id}
                    thread={t}
                    active={t.id === activeThreadId}
                    onClick={() => onSelectThread(t.id)}
                  />
                ))}
              </div>
            ))}
          </>
        ) : mode === 'catalog' ? (
          <CatalogExplorer />
        ) : (
          <DocumentsPanel />
        )}
      </div>

      {/* User row */}
      <div
        style={{
          padding: '10px 12px',
          borderTop: '1px solid var(--border)',
          display: 'flex',
          alignItems: 'center',
          gap: 10,
        }}
      >
        <AvatarUser size={24} fontSize={11} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div
            style={{
              fontSize: 12,
              fontWeight: 600,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {username}
          </div>
        </div>
        <button
          onClick={onToggleDark}
          type="button"
          title={darkMode ? 'Light mode' : 'Dark mode'}
          style={{
            background: 'none',
            border: 'none',
            cursor: 'pointer',
            color: 'var(--muted-foreground)',
            padding: 2,
            display: 'flex',
            alignItems: 'center',
          }}
        >
          {darkMode ? (
            <svg width="14" height="14" viewBox="0 0 16 16">
              <path fill="currentColor" d="M8 1a.5.5 0 0 1 .5.5v2a.5.5 0 0 1-1 0v-2A.5.5 0 0 1 8 1m0 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6m0-1a2 2 0 1 1 0-4 2 2 0 0 1 0 4" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 16 16">
              <path fill="currentColor" d="M6.5 1A6.5 6.5 0 0 0 1.038 9.15 7.001 7.001 0 0 0 6.85 14.962 6.5 6.5 0 0 0 6.5 1m0 1a5.49 5.49 0 0 1 2.09 10.56 8 8 0 0 1-1.426.323A6 6 0 0 1 2.117 8.836 5.5 5.5 0 0 1 6.5 2" />
            </svg>
          )}
        </button>
      </div>
    </aside>
  );
}
