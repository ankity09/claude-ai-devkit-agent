import { useRef, useEffect } from 'react';
import type { Message } from '../types';
import { MessageRow } from './MessageRow';
import { EmptyState } from './EmptyState';

interface MessageListProps {
  messages: Message[];
  onSuggestion: (text: string) => void;
}

export function MessageList({ messages, onSuggestion }: MessageListProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  return (
    <div
      ref={scrollRef}
      className="slim-scroll"
      style={{ flex: 1, overflowY: 'auto' }}
    >
      <div
        style={{
          maxWidth: 760,
          margin: '0 auto',
          padding: '32px 24px 200px',
        }}
      >
        {messages.length === 0 ? (
          <EmptyState onSuggestion={onSuggestion} />
        ) : (
          messages.map((m) => <MessageRow key={m.id} message={m} />)
        )}
      </div>
    </div>
  );
}
