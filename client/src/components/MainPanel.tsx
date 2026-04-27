import type { Message } from '../types';
import { MessageList } from './MessageList';
import { Composer } from './Composer';

interface MainPanelProps {
  messages: Message[];
  streaming: boolean;
  onSend: (text: string) => void;
  onStop: () => void;
  threadTitle: string;
  username: string;
}

export function MainPanel({ messages, streaming, onSend, onStop, threadTitle, username }: MainPanelProps) {
  return (
    <main
      style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        minWidth: 0,
      }}
    >
      {/* Header */}
      <header
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          padding: '10px 24px',
          borderBottom: '1px solid var(--border)',
          height: 48,
          flexShrink: 0,
        }}
      >
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--foreground)' }}>
          {threadTitle}
        </div>
      </header>

      {/* Conversation + Composer */}
      <div style={{ position: 'relative', flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
        <MessageList messages={messages} onSuggestion={onSend} />

        {/* Composer area */}
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            right: 0,
            padding: '20px 24px 28px',
            background:
              'linear-gradient(to top, var(--background) 60%, color-mix(in srgb, var(--background) 0%, transparent))',
          }}
        >
          <div style={{ maxWidth: 760, margin: '0 auto' }}>
            <Composer onSend={onSend} streaming={streaming} onStop={onStop} />
            <div
              style={{
                textAlign: 'center',
                fontSize: 11,
                color: 'var(--muted-foreground)',
                marginTop: 8,
              }}
            >
              Always review responses. The agent can read and modify your workspace under{' '}
              <span style={{ fontFamily: 'var(--font-mono)' }}>{username}</span>.
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}
