import { useState, useEffect, useCallback, useRef } from 'react';
import { useChat } from './hooks/useChat';
import { Sidebar } from './components/Sidebar';
import { MainPanel } from './components/MainPanel';
import type { Thread } from './types';

export interface UserInfo {
  email: string;
  username: string;
  catalog: string;
  warehouse: string;
}

export default function App() {
  const { messages, streaming, send, stop, reset, loadMessages } = useChat();
  const [darkMode, setDarkMode] = useState(false);
  const [threads, setThreads] = useState<Thread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [user, setUser] = useState<UserInfo>({
    email: 'anonymous',
    username: 'anonymous',
    catalog: 'ankit_yadav',
    warehouse: 'claude-sonnet-4-6',
  });
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const justStreamedRef = useRef(false);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  // Fetch user info on mount
  useEffect(() => {
    (async () => {
      try {
        const res = await fetch('/api/user');
        if (res.ok) {
          const data = await res.json();
          setUser(data);
        }
      } catch {
        // Keep defaults
      }
    })();
  }, []);

  // Fetch threads on mount
  useEffect(() => {
    fetchThreads();
  }, []);

  async function fetchThreads() {
    try {
      const res = await fetch('/api/threads');
      if (res.ok) {
        const data = await res.json();
        setThreads(
          (data.threads || []).map((t: Record<string, unknown>) => ({
            id: t.id as string,
            title: t.title as string,
            preview: '',
            when: (t.updated_at || t.created_at || '') as string,
            pinned: t.pinned as boolean,
            lastActivityAt: t.updated_at ? new Date(t.updated_at as string) : undefined,
          })),
        );
      }
    } catch {
      // Lakebase might not be ready
    }
  }

  // Create a thread when user sends first message in a new chat
  const handleSend = useCallback(
    async (text: string) => {
      if (!activeThreadId) {
        // Create a new thread
        try {
          const res = await fetch('/api/threads', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: text.slice(0, 80) }),
          });
          if (res.ok) {
            const thread = await res.json();
            setActiveThreadId(thread.id);

            // Save user message
            fetch(`/api/threads/${thread.id}/messages`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ role: 'user', content: text }),
            });

            // Refresh thread list
            fetchThreads();
          }
        } catch {
          // Continue without persistence
        }
      } else {
        // Save to existing thread
        fetch(`/api/threads/${activeThreadId}/messages`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role: 'user', content: text }),
        });
      }

      // Send to agent
      justStreamedRef.current = true;
      send(text, user.email);
    },
    [activeThreadId, send, user.email],
  );

  // Save assistant response after streaming completes
  useEffect(() => {
    if (!streaming && justStreamedRef.current && activeThreadId && messages.length > 0) {
      justStreamedRef.current = false;
      const last = messages[messages.length - 1];
      if (last.role === 'assistant' && last.parts.length > 0) {
        const text = last.parts
          .filter((p) => p.type === 'text')
          .map((p) => (p as { text: string }).text)
          .join('\n');
        if (text) {
          fetch(`/api/threads/${activeThreadId}/messages`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ role: 'assistant', content: text }),
          });
          // Update thread title from first user message
          if (messages.length <= 2) {
            const firstUser = messages.find((m) => m.role === 'user');
            if (firstUser) {
              const title = firstUser.parts
                .filter((p) => p.type === 'text')
                .map((p) => (p as { text: string }).text)
                .join(' ')
                .slice(0, 80);
              fetch(`/api/threads/${activeThreadId}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ title }),
              });
              fetchThreads();
            }
          }
        }
      }
    }
  }, [streaming]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleNewChat = useCallback(() => {
    reset();
    setActiveThreadId(null);
  }, [reset]);

  const handleSelectThread = useCallback(
    async (id: string) => {
      setActiveThreadId(id);
      // Load messages from backend
      try {
        const res = await fetch(`/api/threads/${id}/messages`);
        if (res.ok) {
          const data = await res.json();
          if (data.messages && data.messages.length > 0) {
            loadMessages(data.messages);
          } else {
            reset();
          }
        }
      } catch {
        reset();
      }
    },
    [loadMessages, reset],
  );

  const threadTitle =
    threads.find((t) => t.id === activeThreadId)?.title ||
    (messages.length > 0 ? 'New chat' : 'New chat');

  return (
    <div
      style={{
        display: 'flex',
        height: '100vh',
        width: '100vw',
        background: 'var(--background)',
        color: 'var(--foreground)',
        overflow: 'hidden',
      }}
    >
      <Sidebar
        threads={threads}
        activeThreadId={activeThreadId}
        onSelectThread={handleSelectThread}
        onNewChat={handleNewChat}
        darkMode={darkMode}
        onToggleDark={() => setDarkMode((d) => !d)}
        username={user.username}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
      />
      <MainPanel
        messages={messages}
        streaming={streaming}
        onSend={handleSend}
        onStop={stop}
        threadTitle={threadTitle}
        username={user.username}
      />
    </div>
  );
}
