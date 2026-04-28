import { useState, useCallback, useRef, useEffect } from 'react';
import type { Message } from '../types';

/* ─── Update last message helper ─── */
function updateLast(arr: Message[], fn: (m: Message) => Message): Message[] {
  if (!arr.length) return arr;
  const out = arr.slice();
  out[out.length - 1] = fn(out[out.length - 1]);
  return out;
}

/* ─── Real SSE streaming ─── */
async function streamFromBackend(
  text: string,
  conversationId: string,
  messages: Message[],
  setMessages: React.Dispatch<React.SetStateAction<Message[]>>,
  setStreaming: React.Dispatch<React.SetStateAction<boolean>>,
  abortController: AbortController,
  userEmail: string,
) {
  setStreaming(true);

  // Send FULL conversation history (user + assistant) so Claude has context
  // and knows what it already answered. Only send the new message at the end.
  const input = messages.map((m) => ({
    role: m.role as 'user' | 'assistant',
    content: m.parts
      .filter((p): p is { type: 'text'; text: string } => p.type === 'text')
      .map((p) => ({ type: 'input_text' as const, text: p.text })),
  }));

  // Append the new user message
  input.push({
    role: 'user',
    content: [{ type: 'input_text', text }],
  });

  const assistantMsg: Message = {
    id: 'a-' + Date.now(),
    role: 'assistant',
    parts: [],
    _streaming: true,
  };
  setMessages((m) => [...m, assistantMsg]);

  try {
    const response = await fetch('/invocations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model: 'chat-model',
        input,
        stream: true,
        context: { conversation_id: conversationId, user_id: userEmail },
      }),
      signal: abortController.signal,
    });

    if (!response.ok || !response.body) {
      throw new Error(`Backend error: ${response.status}`);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6).trim();
        if (data === '[DONE]') continue;

        try {
          const event = JSON.parse(data);

          if (event.type === 'response.output_text.delta') {
            setMessages((m) =>
              updateLast(m, (msg) => {
                const parts = [...msg.parts];
                const lastPart = parts[parts.length - 1];
                if (lastPart && lastPart.type === 'text') {
                  parts[parts.length - 1] = { type: 'text', text: lastPart.text + event.delta };
                } else {
                  parts.push({ type: 'text', text: event.delta });
                }
                return { ...msg, parts };
              }),
            );
          } else if (event.type === 'response.completed') {
            // Done
          }
        } catch {
          // Skip malformed JSON lines
        }
      }
    }
  } catch (err) {
    if ((err as Error).name !== 'AbortError') {
      console.error('Stream error:', err);
    }
  }

  setMessages((m) => updateLast(m, (msg) => ({ ...msg, _streaming: false })));
  setStreaming(false);
}

/* ─── Hook ─── */
export function useChat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [streaming, setStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const conversationIdRef = useRef('conv-' + Date.now());
  const messagesRef = useRef(messages);
  useEffect(() => { messagesRef.current = messages; }, [messages]);

  const send = useCallback(
    async (text: string, userEmail?: string) => {
      if (!text.trim()) return;
      const userMsg: Message = {
        id: 'u-' + Date.now(),
        role: 'user',
        parts: [{ type: 'text', text }],
      };
      setMessages((m) => [...m, userMsg]);

      const controller = new AbortController();
      abortRef.current = controller;
      await streamFromBackend(
        text,
        conversationIdRef.current,
        [...messagesRef.current, userMsg],
        setMessages,
        setStreaming,
        controller,
        userEmail || 'anonymous',
      );
    },
    [],
  );

  const stop = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
  }, []);

  const reset = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setMessages([]);
    setStreaming(false);
    conversationIdRef.current = 'conv-' + Date.now();
  }, []);

  const loadMessages = useCallback((saved: Array<{ role: string; content: string }>) => {
    setMessages(
      saved.map((m, i) => ({
        id: `saved-${i}`,
        role: m.role as 'user' | 'assistant',
        parts: [{ type: 'text' as const, text: m.content }],
      })),
    );
  }, []);

  return { messages, streaming, send, stop, reset, loadMessages };
}
