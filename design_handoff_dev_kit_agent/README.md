# Handoff: Dev Kit Agent — Conversational Chat UI

## Overview

This is the design for a **conversational AI agent UI for Databricks** — a chat experience where users converse with Claude, and Claude calls Databricks workspace tools (Unity Catalog, SQL warehouses, Jobs, AI/BI dashboards, Genie, etc.) on the user's behalf. The visible direction is the **"Refined Claude-like"** variation: a polished baseline that feels native to Databricks (DuBois design system) while drawing on the conversation patterns users already know from Claude.ai.

The design covers the chat experience itself — sidebar, conversation, composer, tool-call rendering, light/dark theming. It does not cover settings, workspace-admin surfaces, or onboarding.

## About the design files

The files in `reference/` are **HTML prototypes** built with React 18 + Babel-standalone. They are **design references**, not production code. They exist so the developer can:

- Run them locally to experience the interactions, animations, and streaming behavior.
- Inspect exact spacing, color, and typography decisions in the source.
- Copy SVG icon paths and component shapes verbatim where useful.

The task is to **recreate this design in the target codebase** using its existing patterns and libraries — **React + Tailwind**, in line with Databricks' standard frontend stack. Do not ship the HTML/JSX from `reference/` directly.

## Fidelity

**High fidelity.** All colors, spacing, typography, border radii, and shadows are final. They are pulled directly from the DuBois design system (see `reference/dubois.css`). The developer should match the prototype pixel-for-pixel — but should reach for DuBois React primitives (Button, Input, etc.) where they exist in the target codebase rather than reproducing custom HTML.

## Stack assumptions

- **React 18+** with hooks
- **Tailwind CSS** — but **prefer the existing DuBois CSS variables / tokens over hardcoded Tailwind colors**. If the codebase already exposes DuBois as Tailwind theme tokens, use those.
- **TypeScript**
- A streaming-capable chat backend (SSE or similar) that emits text tokens and tool-call events — see "Message data model" below.

## How to run the reference

```bash
cd reference/
python3 -m http.server 8080
# then open http://localhost:8080/Dev%20Kit%20Agent.html
```

No build step. The prototype loads React, ReactDOM, and Babel from unpkg.

---

## Screen: Main chat

**Purpose:** Single-screen workspace where the user converses with the agent. Everything happens here — thread switching, conversation, tool calls, composer.

**Layout:** Two-column flex.
- **Sidebar** — fixed `248px` wide, full height, vertical flex column.
- **Main panel** — fills remaining width, vertical flex column.
- Total layout: `100vw × 100vh`, no body scroll.

### Sidebar (left, 248px)

Background: `var(--secondary)` (light: `#f7f7f7`, dark: `#1f272d`).
Right border: `1px solid var(--border)`.

Vertical sections, top to bottom:

**1. Brand header** — `padding: 14px 16px`, `border-bottom: 1px solid var(--border)`.
- Brand mark: `22 × 22` rounded square (`border-radius: 5px`), background `#FF3621` (Databricks red — this is the only place that color appears). Inside: a 4-square-grid white SVG logo.
- Two-line label: "Dev Kit Agent" (`13px/600`) and "Claude · Sonnet 4.6" (`11px`, `var(--muted-foreground)`).

**2. New chat button** — `margin: 12px 12px 8px`, `padding: 8px 12px`.
- White background (`var(--background)`), `1px solid var(--border)`, `border-radius: 6px`, `box-shadow: var(--shadow-db-xs)`.
- Plus-icon SVG + "New chat" label (`13px/600`) + right-aligned `⌘K` hint in mono `11px`.

**3. Search box** — `margin: 0 12px 8px`, `padding: 6px 10px`.
- Same surface treatment as the new-chat button.
- Magnifier icon + "Search chats" placeholder (`12px`, muted).
- In production this should be a real input with debounced search.

**4. Threads list** — `flex: 1`, `overflow-y: auto`, slim scrollbar (see CSS). `padding: 4px 8px 12px`.
- Section headers: `padding: 12px 8px 4px`, `11px/600`, uppercase, letter-spacing `0.06em`, color `var(--muted-foreground)`. Sample headers: "Pinned" / "Today" / "Earlier".
- Thread item: `padding: 8px 10px`, `border-radius: 4px`. Two lines:
  - Title (`13px/500`, ellipsis if overflow)
  - Meta (`11px`, mono, muted, ellipsis) — shows the last tool used and a relative timestamp.
- **Active state:** background `rgba(34,114,180,0.10)` (10% primary blue), title color `var(--primary)`.
- **Hover (not yet active):** background `var(--action-default-bg-hover)` — apply this in your implementation.

**5. User row** — bottom-pinned (after threads `flex: 1`), `padding: 10px 12px`, `border-top: 1px solid var(--border)`.
- Circular avatar `24 × 24` with initials, background `var(--purple-500)`, white text, `11px/600`.
- Two-line label: username (`12px/600`) + role (`11px`, muted).
- Right-side overflow menu icon (3 dots).

### Main panel (right)

**Header** — `height: 48px`, `padding: 10px 24px`, `border-bottom: 1px solid var(--border)`. Flex row.
- Left: thread title (`13px/600`).
- Right: a row of "scope chips" + a "Share" chip.
  - **Scope chip** — `padding: 3px 8px`, `border-radius: 4px`, background `var(--blue-100)`, border `var(--blue-200)`, color `var(--blue-700)`. Mono font, `11px/500`. Icon + label. Used to show which UC catalog and which warehouse the agent is scoped to. Each chip is clickable and opens a picker.
  - **Share chip** — uses the standard `.composer-chip` style (transparent, `1px var(--border)`, `24px` tall).

**Conversation area** — `flex: 1`, the area between header and composer. Inside: a centered column, `max-width: 760px`, `padding: 32px 24px 200px` (200px bottom so the absolute-positioned composer doesn't overlap the last message).

Each **message row** is `display: flex; gap: 14px; margin-bottom: 28px`. Avatar on the left, message body on the right.

- **Avatar (user)** — `28 × 28` circle, background `var(--purple-500)`, white initials.
- **Avatar (assistant)** — `28 × 28` circle. White background with `1px var(--border)`. Inside: a 24×24 inset (`inset: 2px`) circle filled with the **AI gradient** (`linear-gradient(135deg, #4299e0 20.5%, #ca42e0 46.91%, #ff5f46 79.5%)`). A small white sparkle SVG sits on top.

- **Role label** — `12px/600`, "You" or "Dev Kit Agent". For assistant, append `· Claude Sonnet 4.6` in `11px` muted regular weight.

- **Message body** — flex column with `gap: 12px`. Text and tool calls stack vertically. Body text: `14px / 24px` line-height, `var(--foreground)`.

- **Streaming caret** — when the last text part is streaming, append a blinking 6×14 block cursor (`var(--primary)`) using a `::after` pseudo-element. See `.streaming-caret` in `app.css`.

**Composer** — absolutely positioned at the bottom of the main panel.
- Outer container: `position: absolute; bottom: 0; left: 0; right: 0; padding: 20px 24px 28px`. Background: `linear-gradient(to top, var(--background) 60%, transparent)` so messages fade beneath it as they scroll past.
- Inner: `max-width: 760px`, centered.

The **composer pill** itself (see `.composer-wrap` in `app.css`):
- `border: 1px solid var(--border)`, `border-radius: var(--radius-md)` (8px), `box-shadow: var(--shadow-db-md)`.
- Padding: `12px 14px 10px`.
- **Focus state:** border becomes `var(--primary)` and a 3px `rgba(34,114,180,0.12)` glow ring is added (in addition to the existing shadow).
- Inside: a textarea (auto-grows to max 200px), then a row with action chips on the left, the model name and send button on the right.
- **Action chips** ("Add context", "Tools") — `.composer-chip`: 24px tall, `1px var(--border)` outline, transparent background, `12px` muted text. Hover: background `var(--action-default-bg-hover)`, color `var(--foreground)`.
- **Model label** — `11px` muted text, mono-styled fallback OK. "claude-sonnet-4-6".
- **Send button** — `32 × 32`, `border-radius: 4px`, background `var(--primary)`, white up-arrow icon. Hover: `var(--primary-hover)`. Disabled: `var(--muted)` background, `var(--muted-foreground)` icon.
- **Stop button** (replaces send during streaming) — same dimensions, dark background (`var(--neutral-700)` works in light, switch to a dark-mode-safe equivalent or use the same `var(--foreground)` with inverted icon), white square icon.

**Bottom note** — below the composer pill, centered, `11px`, muted. "Always review responses. The agent can read and modify your workspace under [user]." The username should render in mono.

### Tool-call card

This is the most distinctive component. Tool calls render inline in the message body, inside the same flex column as text parts.

**Closed (collapsed) state:**
- `inline-flex` (so it doesn't stretch to full width on short args), border `1px solid var(--border)`, `border-radius: 4px`, `box-shadow: var(--shadow-db-xs)`.
- Header row only: `padding: 6px 10px`, `12px/16px` text, background `var(--secondary)`, cursor pointer.
- Header contents (left → right):
  1. Chevron `10 × 10`, rotates 90° when open (`transition: transform 120ms`).
  2. Tool icon — `16 × 16` square, `border-radius: 3px`, background `var(--blue-200)`, color `var(--blue-700)`, contains a small icon glyph (a wrench `⚒` is fine; pick per-tool icons in production).
  3. Tool name — `12px/600`, mono. e.g. `execute_sql`, `list_tables`.
  4. Status — right-aligned, `11px`. Three states:
     - **pending:** three pulsing dots (`var(--blue-600)`, see `.dots` keyframes in `app.css`)
     - **ok:** elapsed time, e.g. `412ms`, color `var(--success)`
     - **error:** "error", color `var(--destructive)`
- **Pending border tint** — when status is pending, override border to `var(--blue-300)`.

**Open (expanded) state** — header chevron rotates, body appears below.
- **Args body** — `padding: 8px 10px`, mono `12px/18px`. Each arg is a row: `key:` in `var(--muted-foreground)`, value in `var(--foreground)`. Long string values truncate to 80 chars + ellipsis.
- **Result body** — depends on type:
  - **Tabular** (`columns` is an array, `rows` is an array of arrays): render as a table. `font-family: var(--font-sans)`, `12px`. Header row: background `var(--secondary)`, uppercase `11px/600`, `letter-spacing: 0.04em`. Cells: `padding: 6px 10px`, `1px var(--border)` bottom border. **Numeric cells** (`typeof === 'number'`) render in mono, right-aligned, with thousands separators (`.toLocaleString()`).
  - **Anything else** (object, list, scalar): `<pre>` block. `padding: 8px 10px`, background `var(--code-bg)`, `1px var(--border)` top border, mono `12px/18px`. Pretty-printed JSON.

### Empty state (new chat)

Not yet rendered in the screenshots — the prototype starts with a seeded conversation. Spec for the new-chat empty state:
- Centered hero `max-width: 600px`, `margin: 120px auto 0`.
- Title `28px/600`, letter-spacing `-0.01em`. Suggested copy: "What can I do for you?"
- Subtitle `14px`, muted. Copy: "Ask about your data, jobs, or anything in your workspace."
- A row of suggestion chips below — pill-shaped (`border-radius: var(--radius-full)`), `28px` tall, `padding: 0 12px`, `13px`. See `.sugg-chip` in `app.css`. Examples: "Show me Q3 revenue", "Why is my job slow?", "Build a churn dashboard".
- Hover state: chip border becomes `var(--primary)`, text becomes `var(--primary)`, background `var(--action-default-bg-hover)`.

---

## Interactions & behavior

### Sending a message
- User types in the composer textarea. Enter sends, Shift+Enter inserts a newline. Empty messages don't send.
- On send: the message appears immediately as a user message in the conversation. The composer textarea clears and shrinks back to one row. The send button is replaced by the stop button.
- The view auto-scrolls to the bottom each time the message list changes.

### Streaming an assistant reply
- The assistant message appears as soon as the backend acknowledges. It renders incrementally:
  - **Text parts** stream token-by-token. The streaming caret blinks at the tail of the most recently received text.
  - **Tool call parts** appear as soon as the model invokes a tool. They render in the **pending** state (border `var(--blue-300)`, three pulsing dots) until the tool returns. When the result lands, the border returns to neutral, the dots become the elapsed time, and the card becomes expandable.
  - The default open/closed state of a tool card: **closed if completed**, **open if pending** (so the user sees it's running). Once it resolves, it stays in whatever state the user has set.
- The user can press the stop button at any time. The current request is cancelled; the partial reply remains in the conversation.

### Tool card interactions
- Click anywhere on the header → toggle open/closed.
- Chevron rotates 90° via 120ms transform transition.
- Currently no per-arg or per-cell interactions. In production: copy-to-clipboard on the SQL string, click-row to filter/drill, and "Open in [SQL Editor / Jobs UI / etc.]" links per tool type.

### Dark mode
- The prototype exposes a Tweaks panel toggle. In production: standard Databricks workspace theme toggle.
- Implementation: set `data-theme="dark"` on `<html>`. All semantic tokens flip. **Never use raw primitives** (`--neutral-050`, `--blue-200`, etc.) for surfaces that must adapt — always use semantic tokens (`--background`, `--secondary`, `--foreground`, `--muted-foreground`, `--border`, `--primary`).

### Thread switching
- Click a thread row → load that conversation into the main panel. (The prototype is single-thread; behavior is implied.)
- Pinned threads have a 📌 emoji in their title. In production: replace with a real pin icon and add a hover affordance to pin/unpin.

---

## State management

The reference uses a single `useChat()` hook (`reference/chat-engine.jsx`). For production, replace its fake-streaming guts with real backend calls but keep the same shape:

```ts
type Message = {
  id: string;
  role: 'user' | 'assistant';
  parts: MessagePart[];
  _streaming?: boolean;  // true while the last token hasn't arrived yet
};

type MessagePart =
  | { type: 'text'; text: string }
  | {
      type: 'tool';
      tool: string;             // e.g. 'execute_sql'
      args: Record<string, unknown>;
      status: 'pending' | 'ok' | 'error';
      result?: ToolResult;      // present when status !== 'pending'
      ms?: number;              // elapsed time in ms
    };

type ToolResult =
  | { columns: string[]; rows: Array<Array<string | number>> }  // tabular
  | Record<string, unknown>;                                     // anything else
```

`useChat` exposes:
- `messages: Message[]`
- `streaming: boolean` — true between user-send and final assistant token
- `send(text: string): Promise<void>`
- `stop(): void` — abort the current stream

### Thread state (not yet implemented in reference)

You'll also need:
- `threads: Thread[]` — list, including pinned, today, earlier groupings.
- `activeThreadId: string | null`
- `selectThread(id)` / `newThread()` / `pinThread(id)` / `renameThread(id, title)`.
- Each `Thread` should carry `lastUsedTool: string` and `lastActivityAt: Date` for the meta line.

---

## Design tokens

All tokens are defined in `reference/dubois.css`. Use the **semantic** tokens for surfaces; primitives only for chart series, badge backgrounds, and other categorical color use.

### Semantic — light mode
| Token | Light | Dark |
|---|---|---|
| `--background` | `#ffffff` | `#11171c` |
| `--foreground` | `#161616` | `#e8ecf0` |
| `--secondary` | `#f7f7f7` | `#1f272d` |
| `--muted-foreground` | `#6f6f6f` | `#92a4b3` |
| `--border` | `#ebebeb` | `#1f272d` |
| `--primary` | `#2272b4` | `#4299e0` |
| `--primary-hover` | `#0e538b` | `#8acaff` |
| `--primary-foreground` | `#ffffff` | `#11171c` |
| `--destructive` | `#c82d4c` | `#e65b77` |
| `--success` | `#277c43` | `#3ba65e` |
| `--warning` | `#be501e` | `#de7921` |
| `--code-bg` | `rgba(82,82,82,0.08)` | `#37444f` |

### Brand
- **Databricks red** `#FF3621` — used **only** for the brand mark in the sidebar header.

### Categorical (used here)
- **Scope chip** — `--blue-100` background, `--blue-200` border, `--blue-700` text.
- **Tool icon background** — `--blue-200`, glyph in `--blue-700`.
- **User avatar** — `--purple-500` (`#9b6ae8`).
- **AI avatar gradient** — `linear-gradient(135deg, #4299e0 20.5%, #ca42e0 46.91%, #ff5f46 79.5%)`.

### Spacing
Internal padding values used throughout: `4 / 6 / 8 / 10 / 12 / 14 / 16 / 24 / 32 px`. Stick to this scale.

### Border radius
- `4px` — buttons, inputs, badges, tool cards, scope chips.
- `6px` — sidebar new-chat button.
- `8px` (`--radius-md`) — composer pill.
- `9999px` (`--radius-full`) — suggestion chips, avatars.

### Shadows
- `--shadow-db-xs` — sidebar buttons, tool cards.
- `--shadow-db-md` — composer pill.

### Typography
- **Sans** (body, UI): SF Pro Text / system stack — see `--font-sans` in `dubois.css`.
- **Display** (h1–h3): SF Pro Display.
- **Mono** (code, tool args, scope chip values): SF Mono / system mono stack.
- All headings and emphasized labels are weight **600**. DuBois never uses 700.
- Body: `13px / 20px` (DuBois default). Conversation text bumps to `14px / 24px` for readability.

---

## Assets

- **Icons** — all icons in the reference are inline SVGs at `viewBox="0 0 16 16"`, single-color via `fill="currentColor"`. Path data for the most-used ones is in `reference/icons.jsx` and inlined throughout `variant-a.jsx`. Replace with the codebase's existing icon system (DuBois icon set if available; otherwise Phosphor or Lucide at 16px size, 1.5–2px stroke).
- **Brand mark** — the 4-square white-on-red logo is a placeholder. Use the real Databricks lockup.
- **Fonts** — system fonts; no custom font loading needed for product UI. (The reference also defines a `DM Sans` brand face but it is not used in this design.)

---

## Files in this bundle

```
design_handoff_dev_kit_agent/
├── README.md                          ← you are here
├── reference/
│   ├── Dev Kit Agent.html             ← entry point — open this in a browser
│   ├── variant-a.jsx                  ← the screen layout (sidebar + main + composer)
│   ├── chat-engine.jsx                ← useChat hook + fake streaming + tool data
│   ├── chat-atoms.jsx                 ← ToolCard, MessagePart, Composer, Avatars
│   ├── tweaks-panel.jsx               ← (prototype-only) dark-mode toggle panel
│   ├── app.css                        ← shared component styles
│   └── dubois.css                     ← DuBois design tokens (colors, type, radius, shadows)
└── screenshots/
    ├── 01-light-default.png           ← initial state, light mode
    ├── 02-dark-default.png            ← initial state, dark mode
    ├── 03-light-tool-card-open.png    ← tool call expanded with args
    └── 04-dark-tool-card-open.png     ← tool call expanded with args, dark mode
```

---

## Open questions for the developer / PM

These were not fully specified in the design and need product input:

1. **Empty / new-chat state** — described above but not yet rendered. Want suggestion chips? Want recent-tool shortcuts?
2. **Real tool catalog** — the reference uses a sample of 15 tools (`TOOLS` in `chat-engine.jsx`). The actual production catalog will differ.
3. **Scope chips** — how does scope actually work? Are catalog and warehouse independently changeable mid-conversation? What happens to in-flight tool calls when scope changes?
4. **Thread persistence** — server-side per-user? Across workspaces? What's the cap on thread list length before we paginate?
5. **Permissions** — the bottom-of-composer note says the agent runs as the user. Confirm that's the model (vs. a service principal).
6. **Mobile** — the reference is desktop-only (`width: 1440`). Mobile breakpoints are not designed. Punt for v1, or design separately?
