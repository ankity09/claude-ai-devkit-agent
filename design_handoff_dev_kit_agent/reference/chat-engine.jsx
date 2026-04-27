/* global React */
// Shared chat engine — fake streaming, threads, tool calls.
// Exposes: useChat(), TOOLS, SAMPLE_THREADS, runFakeTurn

const TOOLS = [
  { id: 'list_catalogs',    label: 'list_catalogs',    group: 'Unity Catalog', desc: 'List all UC catalogs the user can access' },
  { id: 'list_schemas',     label: 'list_schemas',     group: 'Unity Catalog', desc: 'List schemas in a catalog' },
  { id: 'list_tables',      label: 'list_tables',      group: 'Unity Catalog', desc: 'List tables in a schema' },
  { id: 'get_table',        label: 'get_table',        group: 'Unity Catalog', desc: 'Get table schema, columns, and metadata' },
  { id: 'execute_sql',      label: 'execute_sql',      group: 'SQL',           desc: 'Run a SELECT/SHOW/DESCRIBE query on a warehouse' },
  { id: 'sample_table',     label: 'sample_table',     group: 'SQL',           desc: 'Get a small sample of rows from a table' },
  { id: 'list_warehouses',  label: 'list_warehouses',  group: 'SQL',           desc: 'List available SQL warehouses' },
  { id: 'list_jobs',        label: 'list_jobs',        group: 'Workflows',     desc: 'List Databricks Jobs' },
  { id: 'run_job',          label: 'run_job',          group: 'Workflows',     desc: 'Trigger a Job run' },
  { id: 'list_dashboards',  label: 'list_dashboards',  group: 'AI/BI',         desc: 'List AI/BI dashboards' },
  { id: 'create_dashboard', label: 'create_dashboard', group: 'AI/BI',         desc: 'Create or update an AI/BI dashboard' },
  { id: 'genie_query',      label: 'genie_query',      group: 'Genie',         desc: 'Ask a natural-language question of a Genie space' },
  { id: 'run_code',         label: 'run_code',         group: 'Compute',       desc: 'Run Python on a serverless cluster' },
  { id: 'recall_memory',    label: 'recall_memory',    group: 'Memory',        desc: 'Recall a long-term fact about this user' },
  { id: 'save_memory',      label: 'save_memory',      group: 'Memory',        desc: 'Save a long-term fact about this user' },
];

const SAMPLE_THREADS = [
  { id: 't1', title: 'Q3 revenue by region', preview: 'execute_sql · sales.fct_orders', when: '2m', pinned: true },
  { id: 't2', title: 'Why is the etl_orders job slow?', preview: 'list_jobs · run_job', when: '1h' },
  { id: 't3', title: 'Build a churn dashboard', preview: 'create_dashboard · genie_query', when: 'Yesterday' },
  { id: 't4', title: 'Schema drift in marketing.events', preview: 'get_table · sample_table', when: '2d' },
  { id: 't5', title: 'Top 10 customers by ARR', preview: 'execute_sql', when: '4d' },
  { id: 't6', title: 'Document the bronze layer', preview: 'list_tables · get_table', when: '6d' },
  { id: 't7', title: 'Genie space for finance', preview: 'genie_query', when: 'Last week' },
];

// A canned multi-turn conversation that demonstrates streaming + tool use.
// Used for the demo "play" button and as the starting state.
const SEED_MESSAGES = [
  {
    id: 'm-greeting',
    role: 'assistant',
    parts: [
      { type: 'text', text: "Welcome back, Ankit. I have access to your **ankit_yadav** catalog and the **claude-agent-prod** warehouse. What would you like to explore?" },
    ],
  },
  {
    id: 'm-q1',
    role: 'user',
    parts: [{ type: 'text', text: 'Show me Q3 revenue broken down by region, and call out anything unusual.' }],
  },
];

// The streamed reply that runs when user sends the seed question.
const FAKE_REPLY = {
  id: 'm-r1',
  role: 'assistant',
  parts: [
    { type: 'text', text: "I'll pull Q3 revenue from `sales.fct_orders`. Let me find the right table first." },
    { type: 'tool', tool: 'list_tables', args: { catalog: 'ankit_yadav', schema: 'sales' }, status: 'ok',
      result: { rows: 14, sample: ['fct_orders', 'fct_returns', 'dim_customer', 'dim_region', 'dim_product'] }, ms: 412 },
    { type: 'tool', tool: 'get_table', args: { full_name: 'ankit_yadav.sales.fct_orders' }, status: 'ok',
      result: { columns: 18, rows: 4_812_337, partitions: ['order_date'], owner: 'ankit_yadav@databricks.com' }, ms: 218 },
    { type: 'text', text: "Found it — 4.8M rows partitioned on `order_date`. Running the rollup now." },
    { type: 'tool', tool: 'execute_sql', args: {
        warehouse: 'claude-agent-prod',
        sql: "SELECT region, SUM(amount_usd) AS revenue, COUNT(*) AS orders\nFROM ankit_yadav.sales.fct_orders\nWHERE order_date BETWEEN '2025-07-01' AND '2025-09-30'\nGROUP BY region\nORDER BY revenue DESC",
      }, status: 'ok',
      result: {
        columns: ['region', 'revenue', 'orders'],
        rows: [
          ['NA',     4_812_440, 28_104],
          ['EMEA',   3_204_188, 19_712],
          ['APAC',   1_988_612, 14_902],
          ['LATAM',    402_117,  3_188],
        ],
      }, ms: 1_840 },
    { type: 'text', text: "Here's the breakdown:\n\n- **NA** leads at **$4.81M** across 28,104 orders.\n- **EMEA** is steady at **$3.20M**.\n- **APAC** held **$1.99M** — about **9% below** the rolling 8-quarter average.\n- **LATAM** dropped to **$402K**, the lowest since Q1 2024.\n\nThe **LATAM** dip is the standout. Want me to drill into which products or customers drove it?" },
  ],
};

function useChat(initialMessages = SEED_MESSAGES) {
  const [messages, setMessages] = React.useState(initialMessages);
  const [streaming, setStreaming] = React.useState(false);
  const cancelRef = React.useRef(false);

  const send = React.useCallback(async (text, replyOverride) => {
    if (!text.trim()) return;
    const userMsg = { id: 'u-' + Date.now(), role: 'user', parts: [{ type: 'text', text }] };
    setMessages(m => [...m, userMsg]);
    await new Promise(r => setTimeout(r, 280));
    const reply = replyOverride || makeFakeReply(text);
    await streamReply(reply, setMessages, setStreaming, cancelRef);
  }, []);

  const stop = React.useCallback(() => { cancelRef.current = true; }, []);
  const reset = React.useCallback((msgs = SEED_MESSAGES) => {
    cancelRef.current = true;
    setMessages(msgs);
    setStreaming(false);
  }, []);

  return { messages, streaming, send, stop, reset };
}

async function streamReply(reply, setMessages, setStreaming, cancelRef) {
  cancelRef.current = false;
  setStreaming(true);
  const partial = { ...reply, parts: [], _streaming: true };
  setMessages(m => [...m, partial]);

  for (let pi = 0; pi < reply.parts.length; pi++) {
    if (cancelRef.current) break;
    const part = reply.parts[pi];
    if (part.type === 'text') {
      // Stream text token-by-token (split on whitespace, keep delimiters)
      const tokens = part.text.split(/(\s+)/);
      const acc = { type: 'text', text: '' };
      setMessages(m => updateLast(m, msg => ({ ...msg, parts: [...msg.parts, acc] })));
      for (let ti = 0; ti < tokens.length; ti++) {
        if (cancelRef.current) break;
        acc.text += tokens[ti];
        // Only re-render every other token to keep things smooth
        const snapshot = { ...acc, text: acc.text };
        setMessages(m => updateLast(m, msg => {
          const np = [...msg.parts];
          np[np.length - 1] = snapshot;
          return { ...msg, parts: np };
        }));
        await new Promise(r => setTimeout(r, 14 + Math.random() * 18));
      }
    } else if (part.type === 'tool') {
      // Show "calling…" then resolve
      const pending = { ...part, status: 'pending' };
      setMessages(m => updateLast(m, msg => ({ ...msg, parts: [...msg.parts, pending] })));
      await new Promise(r => setTimeout(r, 380 + Math.random() * 600));
      if (cancelRef.current) break;
      setMessages(m => updateLast(m, msg => {
        const np = [...msg.parts];
        np[np.length - 1] = part;
        return { ...msg, parts: np };
      }));
      await new Promise(r => setTimeout(r, 220));
    }
  }

  setMessages(m => updateLast(m, msg => ({ ...msg, _streaming: false })));
  setStreaming(false);
}

function updateLast(arr, fn) {
  if (!arr.length) return arr;
  const out = arr.slice();
  out[out.length - 1] = fn(out[out.length - 1]);
  return out;
}

// Generate a plausible fake reply for arbitrary user input.
function makeFakeReply(text) {
  const t = text.toLowerCase();
  // If they ask the seeded question, return the rich reply
  if (/(q3|revenue|region)/.test(t)) return FAKE_REPLY;

  if (/tool|capabilit|what can you/.test(t)) {
    return {
      id: 'r-' + Date.now(), role: 'assistant',
      parts: [
        { type: 'text', text: "I have access to the full AI Dev Kit toolset on this workspace. Here are the highlights:" },
        { type: 'tool', tool: 'list_warehouses', args: {}, status: 'ok',
          result: { warehouses: ['claude-agent-prod (running)', 'analytics-shared (stopped)', 'finance-xl (running)'] }, ms: 142 },
        { type: 'text', text: "I can query Unity Catalog, run SQL on any warehouse you own, manage Jobs and Pipelines, build AI/BI dashboards, ask Genie spaces, run Python on serverless compute, and remember things across sessions. What would you like to do?" },
      ],
    };
  }

  if (/job|workflow|pipeline/.test(t)) {
    return {
      id: 'r-' + Date.now(), role: 'assistant',
      parts: [
        { type: 'text', text: "Let me check the Jobs you own." },
        { type: 'tool', tool: 'list_jobs', args: { owner: 'me' }, status: 'ok',
          result: { jobs: [
            { name: 'etl_orders_hourly',    last_run: 'Succeeded · 14m ago', avg: '3m 12s' },
            { name: 'feature_refresh_daily', last_run: 'Succeeded · 3h ago', avg: '11m 04s' },
            { name: 'churn_model_train',     last_run: 'Failed · 1d ago',     avg: '42m 18s' },
          ]}, ms: 320 },
        { type: 'text', text: "**`churn_model_train`** failed yesterday — likely the one slowing your dashboard refresh. Want me to inspect the run logs?" },
      ],
    };
  }

  if (/dashboard|chart|visual|bi/.test(t)) {
    return {
      id: 'r-' + Date.now(), role: 'assistant',
      parts: [
        { type: 'text', text: "I can spin up an AI/BI dashboard. What metrics matter most — revenue, retention, pipeline health, or something else?" },
      ],
    };
  }

  // Generic fallback
  return {
    id: 'r-' + Date.now(), role: 'assistant',
    parts: [
      { type: 'text', text: "Got it. Let me see what's available in your workspace." },
      { type: 'tool', tool: 'list_catalogs', args: {}, status: 'ok',
        result: { catalogs: ['ankit_yadav', 'main', 'samples', 'system'] }, ms: 198 },
      { type: 'text', text: "You have access to **4 catalogs**. Tell me what you'd like to explore — a specific table, a metric, a job, or just have me poke around?" },
    ],
  };
}

// Lightweight markdown-ish renderer (bold, code, line breaks, lists)
function renderText(text) {
  const lines = text.split('\n');
  return lines.map((line, i) => {
    // bullet
    if (/^\s*[-*]\s/.test(line)) {
      return React.createElement('div', { key: i, className: 'cm-bullet' },
        React.createElement('span', { className: 'cm-dot' }),
        React.createElement('span', null, ...inlineParts(line.replace(/^\s*[-*]\s/, '')))
      );
    }
    return React.createElement('div', { key: i, className: 'cm-line' }, ...inlineParts(line));
  });
}

function inlineParts(line) {
  // split on ` and ** preserving order
  const out = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m;
  let key = 0;
  while ((m = regex.exec(line)) !== null) {
    if (m.index > last) out.push(line.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith('**')) {
      out.push(React.createElement('strong', { key: 'k' + (key++) }, tok.slice(2, -2)));
    } else {
      out.push(React.createElement('code', { key: 'k' + (key++) }, tok.slice(1, -1)));
    }
    last = m.index + tok.length;
  }
  if (last < line.length) out.push(line.slice(last));
  return out.length ? out : [line || '\u00a0'];
}

Object.assign(window, { useChat, TOOLS, SAMPLE_THREADS, SEED_MESSAGES, FAKE_REPLY, renderText, makeFakeReply });
