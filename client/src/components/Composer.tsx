import { useState, useRef, useEffect, useCallback } from 'react';
import { AttachButton } from './AttachButton';

/* ─── Static tool list ─── */
const TOOLS = [
  { name: 'execute_sql', description: 'Run a SQL query' },
  { name: 'execute_sql_multi', description: 'Run multiple SQL statements' },
  { name: 'get_table_stats_and_schema', description: 'Get table schemas and row counts' },
  { name: 'manage_uc_objects', description: 'Manage catalogs, schemas, tables, volumes' },
  { name: 'manage_uc_grants', description: 'Manage UC permissions' },
  { name: 'manage_uc_tags', description: 'Manage tags and classifications' },
  { name: 'manage_volume_files', description: 'Manage volume files' },
  { name: 'manage_dashboard', description: 'Create/manage AI/BI dashboards' },
  { name: 'execute_code', description: 'Run code on serverless compute' },
  { name: 'manage_serving_endpoint', description: 'Query model serving endpoints' },
  { name: 'manage_jobs', description: 'Manage Databricks jobs' },
  { name: 'manage_job_runs', description: 'Manage job runs' },
  { name: 'manage_pipeline', description: 'Manage DLT pipelines' },
  { name: 'manage_pipeline_run', description: 'Manage pipeline runs' },
  { name: 'manage_genie', description: 'Manage Genie Spaces' },
  { name: 'ask_genie', description: 'Query a Genie Space' },
  { name: 'list_compute', description: 'List compute resources' },
  { name: 'get_current_user', description: 'Get current user info' },
];

interface ComposerProps {
  onSend: (text: string) => void;
  streaming: boolean;
  onStop: () => void;
  placeholder?: string;
}

export function Composer({
  onSend,
  streaming,
  onStop,
  placeholder = 'Ask anything about your data, jobs, or workspace...',
}: ComposerProps) {
  const [val, setVal] = useState('');
  const [contextText, setContextText] = useState('');
  const [showContext, setShowContext] = useState(false);
  const [showTools, setShowTools] = useState(false);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const contextRef = useRef<HTMLTextAreaElement>(null);
  const toolsRef = useRef<HTMLDivElement>(null);
  const toolsBtnRef = useRef<HTMLButtonElement>(null);
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const handleUploaded = useCallback((filename: string) => {
    setUploadNotice(filename);
    if (noticeTimer.current) clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setUploadNotice(null), 3000);
  }, []);

  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 200) + 'px';
  }, [val]);

  // Close tools dropdown on outside click
  useEffect(() => {
    if (!showTools) return;
    const handler = (e: MouseEvent) => {
      if (
        toolsRef.current &&
        !toolsRef.current.contains(e.target as Node) &&
        toolsBtnRef.current &&
        !toolsBtnRef.current.contains(e.target as Node)
      ) {
        setShowTools(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [showTools]);

  // Focus context textarea when opened
  useEffect(() => {
    if (showContext && contextRef.current) {
      contextRef.current.focus();
    }
  }, [showContext]);

  const submit = () => {
    if (!val.trim() || streaming) return;
    const message = contextText.trim()
      ? `${contextText.trim()}\n\n${val}`
      : val;
    onSend(message);
    setVal('');
    setContextText('');
    setShowContext(false);
  };

  return (
    <div className="composer-wrap">
      {/* Context textarea area */}
      {showContext && (
        <div
          style={{
            padding: '8px 12px 0',
            borderBottom: '1px solid var(--border)',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              marginBottom: 4,
            }}
          >
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                color: 'var(--muted-foreground)',
                textTransform: 'uppercase' as const,
                letterSpacing: '0.5px',
              }}
            >
              Context
            </span>
            <button
              type="button"
              onClick={() => {
                setShowContext(false);
                setContextText('');
              }}
              style={{
                background: 'none',
                border: 'none',
                cursor: 'pointer',
                color: 'var(--muted-foreground)',
                padding: '2px 4px',
                fontSize: 11,
              }}
            >
              Clear
            </button>
          </div>
          <textarea
            ref={contextRef}
            value={contextText}
            onChange={(e) => setContextText(e.target.value)}
            placeholder="Paste or type context to prepend to your message..."
            rows={3}
            style={{
              width: '100%',
              resize: 'vertical',
              background: 'var(--action-default-bg-hover)',
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius)',
              padding: '8px 10px',
              fontSize: 12,
              fontFamily: 'var(--font-mono)',
              color: 'var(--foreground)',
              outline: 'none',
              marginBottom: 8,
              minHeight: 60,
              maxHeight: 150,
            }}
          />
        </div>
      )}

      {/* Upload notification */}
      {uploadNotice && (
        <div
          style={{
            padding: '4px 12px 2px',
            fontSize: 11,
            color: 'var(--success)',
            fontFamily: 'var(--font-mono)',
            transition: 'opacity 300ms',
          }}
        >
          {'\uD83D\uDCC4'} {uploadNotice} uploaded
        </div>
      )}

      <textarea
        ref={taRef}
        className="composer-input"
        rows={1}
        placeholder={placeholder}
        value={val}
        onChange={(e) => setVal(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
      />
      <div className="composer-row" style={{ position: 'relative' }}>
        <AttachButton onUploaded={handleUploaded} />
        <button
          className="composer-chip"
          title="Attach context"
          type="button"
          onClick={() => {
            setShowTools(false);
            setShowContext((v) => !v);
          }}
          style={{
            position: 'relative',
          }}
        >
          <svg width="12" height="12" viewBox="0 0 16 16">
            <path fill="currentColor" d="M7.25 1v6.25H1v1.5h6.25V15h1.5V8.75H15v-1.5H8.75V1z" />
          </svg>
          Add context
          {contextText.trim() && (
            <span
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                width: 6,
                height: 6,
                borderRadius: '50%',
                background: 'var(--accent)',
                marginLeft: 4,
                flexShrink: 0,
              }}
            />
          )}
        </button>
        <button
          ref={toolsBtnRef}
          className="composer-chip"
          title="Tool catalog"
          type="button"
          onClick={() => {
            setShowContext(false);
            setShowTools((v) => !v);
          }}
        >
          <svg width="12" height="12" viewBox="0 0 16 16">
            <path
              fill="currentColor"
              d="M3.5 1.5h9v1h-9zM2 4h12v1H2zM3.5 7h9v1h-9zM2 10h12v1H2zM3.5 13h9v1h-9z"
            />
          </svg>
          Tools
          <span
            style={{
              fontSize: 10,
              fontFamily: 'var(--font-mono)',
              color: 'var(--muted-foreground)',
              marginLeft: 2,
            }}
          >
            {TOOLS.length}
          </span>
        </button>

        {/* Tools dropdown */}
        {showTools && (
          <div
            ref={toolsRef}
            style={{
              position: 'absolute',
              bottom: '100%',
              left: 0,
              marginBottom: 6,
              width: 360,
              maxHeight: 340,
              overflowY: 'auto',
              background: 'var(--background)',
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius)',
              boxShadow: 'var(--shadow-db-md)',
              zIndex: 50,
              padding: '6px 0',
            }}
          >
            <div
              style={{
                padding: '6px 12px 8px',
                fontSize: 11,
                fontWeight: 600,
                color: 'var(--muted-foreground)',
                textTransform: 'uppercase' as const,
                letterSpacing: '0.5px',
                borderBottom: '1px solid var(--border)',
                marginBottom: 2,
              }}
            >
              Available Tools
            </div>
            {TOOLS.map((tool) => (
              <div
                key={tool.name}
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 1,
                  padding: '5px 12px',
                }}
              >
                <span
                  style={{
                    fontSize: 12,
                    fontFamily: 'var(--font-mono)',
                    color: 'var(--foreground)',
                  }}
                >
                  {tool.name}
                </span>
                <span
                  style={{
                    fontSize: 11,
                    color: 'var(--muted-foreground)',
                  }}
                >
                  {tool.description}
                </span>
              </div>
            ))}
          </div>
        )}

        <span className="flex-1" />
        <span
          style={{
            fontSize: 11,
            color: 'var(--muted-foreground)',
            fontFamily: 'var(--font-mono)',
          }}
        >
          claude-sonnet-4-6
        </span>
        {streaming ? (
          <button
            className="composer-send"
            style={{ background: 'var(--neutral-700)' }}
            onClick={onStop}
            type="button"
          >
            <svg width="10" height="10" viewBox="0 0 16 16">
              <rect width="10" height="10" x="3" y="3" fill="currentColor" rx="1" />
            </svg>
          </button>
        ) : (
          <button
            className="composer-send"
            onClick={submit}
            disabled={!val.trim()}
            type="button"
          >
            <svg width="14" height="14" viewBox="0 0 16 16">
              <path
                fill="currentColor"
                d="M8 1.5 13.5 7l-1.06 1.06L8.75 4.37V14.5h-1.5V4.37L3.56 8.06 2.5 7z"
              />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
}
