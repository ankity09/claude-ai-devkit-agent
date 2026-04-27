export type ToolResult =
  | { columns: string[]; rows: Array<Array<string | number>> }
  | Record<string, unknown>;

export interface TextPart {
  type: 'text';
  text: string;
}

export interface ToolPart {
  type: 'tool';
  tool: string;
  args: Record<string, unknown>;
  status: 'pending' | 'ok' | 'error';
  result?: ToolResult;
  ms?: number;
}

export type MessagePart = TextPart | ToolPart;

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  parts: MessagePart[];
  _streaming?: boolean;
}

export interface Thread {
  id: string;
  title: string;
  preview: string;
  when: string;
  pinned?: boolean;
  lastUsedTool?: string;
  lastActivityAt?: Date;
}
