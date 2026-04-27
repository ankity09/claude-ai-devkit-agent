import { useState, useEffect, useCallback } from 'react';

/* ─── Icons (14x14) ─── */

function CatalogIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" style={{ flexShrink: 0 }}>
      <path
        fill="currentColor"
        d="M1 2.5A1.5 1.5 0 0 1 2.5 1h4.586a1.5 1.5 0 0 1 1.06.44l.915.914a.5.5 0 0 0 .353.146H13.5A1.5 1.5 0 0 1 15 4v8.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 1 12.5v-10z"
      />
    </svg>
  );
}

function SchemaIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" style={{ flexShrink: 0 }}>
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M8 1c-3.5 0-6 1.12-6 2.5V12.5C2 13.88 4.5 15 8 15s6-1.12 6-2.5V3.5C14 2.12 11.5 1 8 1zM3.5 3.5C3.5 3.08 5.29 2.5 8 2.5s4.5.58 4.5 1S10.71 4.5 8 4.5 3.5 3.92 3.5 3.5zM3.5 6v1c0 .42 1.79 1 4.5 1s4.5-.58 4.5-1V6c-1.18.63-2.82 1-4.5 1S4.68 6.63 3.5 6zm0 3.5V8.5c-1.18.63 0 1 0 1 0 0 1.18.63 0 0zm0 0v1c0 .42 1.79 1 4.5 1s4.5-.58 4.5-1v-1c-1.18.63-2.82 1-4.5 1s-3.32-.37-4.5-1zm0 2.5v.5c0 .42 1.79 1 4.5 1s4.5-.58 4.5-1V12c-1.18.63-2.82 1-4.5 1s-3.32-.37-4.5-1z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function TableIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" style={{ flexShrink: 0 }}>
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M1 2.75A.75.75 0 0 1 1.75 2h12.5a.75.75 0 0 1 .75.75v10.5a.75.75 0 0 1-.75.75H1.75a.75.75 0 0 1-.75-.75V2.75zM2.5 6v2.5H6V6H2.5zm0 4v2.5H6V10H2.5zM7.5 10v2.5h6V10h-6zm6-1.5h-6V6h6v2.5zm0-4h-11v1h11v-1z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function ChevronIcon({ open }: { open: boolean }) {
  return (
    <svg
      width="10"
      height="10"
      viewBox="0 0 16 16"
      style={{
        flexShrink: 0,
        transition: 'transform 120ms',
        transform: open ? 'rotate(90deg)' : 'rotate(0deg)',
        color: 'var(--muted-foreground)',
      }}
    >
      <path fill="currentColor" d="M6 3l5 5-5 5z" />
    </svg>
  );
}

function LoadingDots() {
  return (
    <div className="dots" style={{ padding: '8px 12px' }}>
      <span /><span /><span />
    </div>
  );
}

/* ─── Types ─── */

interface ColumnInfo {
  name: string;
  type: string;
}

/* ─── Tree node components ─── */

function ColumnNode({ name, type }: ColumnInfo) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 6,
        padding: '3px 8px 3px 66px',
        fontSize: 11,
        fontFamily: 'var(--font-mono)',
        color: 'var(--foreground)',
        cursor: 'default',
        borderRadius: 4,
      }}
      onMouseEnter={(e) => {
        (e.currentTarget as HTMLDivElement).style.background = 'var(--action-default-bg-hover)';
      }}
      onMouseLeave={(e) => {
        (e.currentTarget as HTMLDivElement).style.background = 'transparent';
      }}
    >
      <span
        style={{
          width: 4,
          height: 4,
          borderRadius: '50%',
          background: 'var(--muted-foreground)',
          flexShrink: 0,
          opacity: 0.6,
        }}
      />
      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
        {name}
      </span>
      <span
        style={{
          fontSize: 10,
          color: 'var(--muted-foreground)',
          flexShrink: 0,
          marginLeft: 'auto',
        }}
      >
        {type}
      </span>
    </div>
  );
}

function TableNode({
  name,
  catalog,
  schema,
}: {
  name: string;
  catalog: string;
  schema: string;
}) {
  const [open, setOpen] = useState(false);
  const [columns, setColumns] = useState<ColumnInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const toggle = useCallback(async () => {
    if (!open && columns.length === 0 && !loading) {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(
          `/api/catalog/${encodeURIComponent(catalog)}/${encodeURIComponent(schema)}/${encodeURIComponent(name)}/columns`
        );
        if (res.ok) {
          const data = await res.json();
          if (data.error) setError(data.error);
          setColumns(data.columns || []);
        }
      } catch (e) {
        setError(String(e));
      }
      setLoading(false);
    }
    setOpen((o) => !o);
  }, [open, columns.length, loading, catalog, schema, name]);

  return (
    <div>
      <div
        onClick={toggle}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 8px 4px 48px',
          fontSize: 12,
          fontFamily: 'var(--font-mono)',
          color: 'var(--foreground)',
          cursor: 'pointer',
          borderRadius: 4,
        }}
        onMouseEnter={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'var(--action-default-bg-hover)';
        }}
        onMouseLeave={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'transparent';
        }}
      >
        <ChevronIcon open={open} />
        <span style={{ color: 'var(--muted-foreground)' }}>
          <TableIcon />
        </span>
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {name}
        </span>
      </div>
      {open && (
        <div>
          {loading && <LoadingDots />}
          {error && (
            <div style={{ padding: '3px 8px 3px 66px', fontSize: 11, color: 'var(--destructive)' }}>
              {error}
            </div>
          )}
          {!loading && !error && columns.length === 0 && (
            <div style={{ padding: '3px 8px 3px 66px', fontSize: 11, color: 'var(--muted-foreground)' }}>
              No columns
            </div>
          )}
          {columns.map((col) => (
            <ColumnNode key={col.name} name={col.name} type={col.type} />
          ))}
        </div>
      )}
    </div>
  );
}

function SchemaNode({ catalog, name }: { catalog: string; name: string }) {
  const [open, setOpen] = useState(false);
  const [tables, setTables] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const toggle = useCallback(async () => {
    if (!open && tables.length === 0 && !loading) {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(`/api/catalog/${encodeURIComponent(catalog)}/${encodeURIComponent(name)}/tables`);
        if (res.ok) {
          const data = await res.json();
          if (data.error) setError(data.error);
          setTables(data.tables || []);
        }
      } catch (e) {
        setError(String(e));
      }
      setLoading(false);
    }
    setOpen((o) => !o);
  }, [open, tables.length, loading, catalog, name]);

  return (
    <div>
      <div
        onClick={toggle}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 8px 4px 30px',
          fontSize: 12,
          fontFamily: 'var(--font-mono)',
          color: 'var(--foreground)',
          cursor: 'pointer',
          borderRadius: 4,
        }}
        onMouseEnter={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'var(--action-default-bg-hover)';
        }}
        onMouseLeave={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'transparent';
        }}
      >
        <ChevronIcon open={open} />
        <span style={{ color: 'var(--muted-foreground)' }}>
          <SchemaIcon />
        </span>
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {name}
        </span>
      </div>
      {open && (
        <div>
          {loading && <LoadingDots />}
          {error && (
            <div style={{ padding: '4px 8px 4px 48px', fontSize: 11, color: 'var(--destructive)' }}>
              {error}
            </div>
          )}
          {!loading && !error && tables.length === 0 && (
            <div style={{ padding: '4px 8px 4px 48px', fontSize: 11, color: 'var(--muted-foreground)' }}>
              No tables
            </div>
          )}
          {tables.map((t) => (
            <TableNode key={t} name={t} catalog={catalog} schema={name} />
          ))}
        </div>
      )}
    </div>
  );
}

function CatalogNode({ name }: { name: string }) {
  const [open, setOpen] = useState(false);
  const [schemas, setSchemas] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const toggle = useCallback(async () => {
    if (!open && schemas.length === 0 && !loading) {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(`/api/catalog/${encodeURIComponent(name)}/schemas`);
        if (res.ok) {
          const data = await res.json();
          if (data.error) setError(data.error);
          setSchemas(data.schemas || []);
        }
      } catch (e) {
        setError(String(e));
      }
      setLoading(false);
    }
    setOpen((o) => !o);
  }, [open, schemas.length, loading, name]);

  return (
    <div>
      <div
        onClick={toggle}
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 8px 4px 12px',
          fontSize: 12,
          fontFamily: 'var(--font-mono)',
          color: 'var(--foreground)',
          cursor: 'pointer',
          borderRadius: 4,
        }}
        onMouseEnter={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'var(--action-default-bg-hover)';
        }}
        onMouseLeave={(e) => {
          (e.currentTarget as HTMLDivElement).style.background = 'transparent';
        }}
      >
        <ChevronIcon open={open} />
        <span style={{ color: 'var(--muted-foreground)' }}>
          <CatalogIcon />
        </span>
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {name}
        </span>
      </div>
      {open && (
        <div>
          {loading && <LoadingDots />}
          {error && (
            <div style={{ padding: '4px 8px 4px 30px', fontSize: 11, color: 'var(--destructive)' }}>
              {error}
            </div>
          )}
          {!loading && !error && schemas.length === 0 && (
            <div style={{ padding: '4px 8px 4px 30px', fontSize: 11, color: 'var(--muted-foreground)' }}>
              No schemas
            </div>
          )}
          {schemas.map((s) => (
            <SchemaNode key={s} catalog={name} name={s} />
          ))}
        </div>
      )}
    </div>
  );
}

/* ─── Main component ─── */

export function CatalogExplorer() {
  const [catalogs, setCatalogs] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      try {
        const res = await fetch('/api/catalog');
        if (res.ok) {
          const data = await res.json();
          if (data.error) setError(data.error);
          setCatalogs(data.catalogs || []);
        }
      } catch (e) {
        setError(String(e));
      }
      setLoading(false);
    })();
  }, []);

  if (loading) {
    return (
      <div style={{ padding: '24px 8px', textAlign: 'center' }}>
        <LoadingDots />
      </div>
    );
  }

  if (error && catalogs.length === 0) {
    return (
      <div
        style={{
          padding: '16px 12px',
          fontSize: 12,
          color: 'var(--destructive)',
          textAlign: 'center',
        }}
      >
        {error}
      </div>
    );
  }

  if (catalogs.length === 0) {
    return (
      <div
        style={{
          padding: '24px 8px',
          textAlign: 'center',
          fontSize: 12,
          color: 'var(--muted-foreground)',
        }}
      >
        No catalogs found
      </div>
    );
  }

  return (
    <div style={{ padding: '4px 4px 12px' }}>
      {catalogs.map((c) => (
        <CatalogNode key={c} name={c} />
      ))}
    </div>
  );
}
