import { useState, useEffect, useCallback, useRef } from 'react';

/* ─── Types ─── */

interface DocInfo {
  id: string;
  filename: string;
  chunk_count: number;
  uploaded_at: string;
}

type UploadState = 'idle' | 'uploading' | 'processing' | 'done';

/* ─── Helpers ─── */

function formatDate(dateStr: string): string {
  const d = new Date(dateStr);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return d.toLocaleDateString();
}

/* ─── Icons ─── */

function UploadIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16">
      <path
        fill="currentColor"
        d="M8 1.5 13.5 7l-1.06 1.06L8.75 4.37V11h-1.5V4.37L3.56 8.06 2.5 7z"
      />
      <path fill="currentColor" d="M2 13h12v1.5H2z" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16">
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M6.5 1.75a.25.25 0 0 1 .25-.25h2.5a.25.25 0 0 1 .25.25V3h-3V1.75zM5 3V1.75C5 .784 5.784 0 6.75 0h2.5C10.216 0 11 .784 11 1.75V3h3.25a.75.75 0 0 1 0 1.5h-.75v8.5A1.75 1.75 0 0 1 11.75 14.75h-7.5A1.75 1.75 0 0 1 2.5 13V4.5h-.75a.75.75 0 0 1 0-1.5H5zm-1 1.5v8.5c0 .138.112.25.25.25h7.5a.25.25 0 0 0 .25-.25V4.5H4z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function DocFileIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" style={{ flexShrink: 0 }}>
      <path
        fill="currentColor"
        fillRule="evenodd"
        d="M3.75 1.5A.25.25 0 0 0 3.5 1.75v12.5c0 .138.112.25.25.25h8.5a.25.25 0 0 0 .25-.25V5.5H9.25A1.75 1.75 0 0 1 7.5 3.75V1.5H3.75zM9 1.793V3.75c0 .138.112.25.25.25H11.207L9 1.793zM2 1.75C2 .784 2.784 0 3.75 0h4.586a1.5 1.5 0 0 1 1.06.44l3.164 3.163A1.5 1.5 0 0 1 13 4.664V14.25c0 .966-.784 1.75-1.75 1.75h-8.5A1.75 1.75 0 0 1 1 14.25V1.75z"
        clipRule="evenodd"
      />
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

/* ─── Document row ─── */

function DocumentRow({
  doc,
  onDelete,
}: {
  doc: DocInfo;
  onDelete: (id: string) => void;
}) {
  const [deleting, setDeleting] = useState(false);

  const handleDelete = async () => {
    setDeleting(true);
    try {
      const res = await fetch(`/api/documents/${encodeURIComponent(doc.id)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        onDelete(doc.id);
      }
    } catch {
      // silently fail
    }
    setDeleting(false);
  };

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        padding: '8px 12px',
        borderRadius: 4,
      }}
      onMouseEnter={(e) => {
        (e.currentTarget as HTMLDivElement).style.background = 'var(--action-default-bg-hover)';
      }}
      onMouseLeave={(e) => {
        (e.currentTarget as HTMLDivElement).style.background = 'transparent';
      }}
    >
      <span style={{ color: 'var(--muted-foreground)' }}>
        <DocFileIcon />
      </span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div
          style={{
            fontSize: 12,
            fontFamily: 'var(--font-mono)',
            fontWeight: 500,
            color: 'var(--foreground)',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
          }}
        >
          {doc.filename}
        </div>
        <div
          style={{
            fontSize: 11,
            color: 'var(--muted-foreground)',
            display: 'flex',
            gap: 8,
            marginTop: 1,
          }}
        >
          <span>{doc.chunk_count} chunks</span>
          <span>{formatDate(doc.uploaded_at)}</span>
        </div>
      </div>
      <button
        type="button"
        title="Delete document"
        onClick={handleDelete}
        disabled={deleting}
        style={{
          background: 'none',
          border: 'none',
          cursor: deleting ? 'not-allowed' : 'pointer',
          color: 'var(--destructive)',
          padding: 4,
          display: 'flex',
          alignItems: 'center',
          borderRadius: 4,
          opacity: deleting ? 0.5 : 0.7,
          transition: 'opacity 120ms',
        }}
        onMouseEnter={(e) => {
          if (!deleting) (e.currentTarget as HTMLButtonElement).style.opacity = '1';
        }}
        onMouseLeave={(e) => {
          (e.currentTarget as HTMLButtonElement).style.opacity = deleting ? '0.5' : '0.7';
        }}
      >
        <TrashIcon />
      </button>
    </div>
  );
}

/* ─── Main panel ─── */

export function DocumentsPanel() {
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [uploadState, setUploadState] = useState<UploadState>('idle');
  const fileRef = useRef<HTMLInputElement>(null);

  const fetchDocs = useCallback(async () => {
    try {
      const res = await fetch('/api/documents');
      if (res.ok) {
        const data = await res.json();
        setDocs(data.documents || []);
        setError('');
      } else {
        setError('Failed to load documents');
      }
    } catch (e) {
      setError(String(e));
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  const handleUpload = async (file: File) => {
    setUploadState('uploading');
    const formData = new FormData();
    formData.append('file', file);

    try {
      setUploadState('uploading');
      const res = await fetch('/api/documents/upload', {
        method: 'POST',
        body: formData,
      });
      if (res.ok) {
        setUploadState('processing');
        // Brief processing state before refreshing
        await new Promise((r) => setTimeout(r, 800));
        await fetchDocs();
        setUploadState('done');
        setTimeout(() => setUploadState('idle'), 1500);
      } else {
        setError('Upload failed');
        setUploadState('idle');
      }
    } catch (e) {
      setError(String(e));
      setUploadState('idle');
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      handleUpload(file);
    }
    // reset so re-selecting the same file triggers onChange
    if (fileRef.current) fileRef.current.value = '';
  };

  const handleDelete = (docId: string) => {
    setDocs((prev) => prev.filter((d) => d.id !== docId));
  };

  if (loading) {
    return (
      <div style={{ padding: '24px 8px', textAlign: 'center' }}>
        <LoadingDots />
      </div>
    );
  }

  const uploadLabel =
    uploadState === 'uploading'
      ? 'Uploading...'
      : uploadState === 'processing'
        ? 'Processing...'
        : uploadState === 'done'
          ? 'Done'
          : 'Upload PDF';

  return (
    <div style={{ padding: '8px 4px 12px' }}>
      {/* Upload button */}
      <div style={{ padding: '4px 8px 8px' }}>
        <input
          ref={fileRef}
          type="file"
          accept=".pdf"
          style={{ display: 'none' }}
          onChange={handleFileChange}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={uploadState !== 'idle'}
          style={{
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            padding: '7px 12px',
            fontSize: 12,
            fontWeight: 600,
            color: uploadState === 'done' ? 'var(--success)' : 'var(--primary-foreground)',
            background: uploadState === 'done' ? 'transparent' : 'var(--primary)',
            border: uploadState === 'done' ? '1px solid var(--success)' : '1px solid transparent',
            borderRadius: 4,
            cursor: uploadState !== 'idle' ? 'not-allowed' : 'pointer',
            opacity: uploadState !== 'idle' && uploadState !== 'done' ? 0.7 : 1,
            transition: 'all 150ms',
          }}
        >
          {uploadState === 'idle' && <UploadIcon />}
          {(uploadState === 'uploading' || uploadState === 'processing') && (
            <div className="dots" style={{ padding: 0 }}>
              <span /><span /><span />
            </div>
          )}
          {uploadLabel}
        </button>
      </div>

      {/* Error */}
      {error && (
        <div
          style={{
            padding: '6px 12px',
            fontSize: 11,
            color: 'var(--destructive)',
            textAlign: 'center',
          }}
        >
          {error}
        </div>
      )}

      {/* Empty state */}
      {docs.length === 0 && !error && (
        <div
          style={{
            padding: '24px 12px',
            textAlign: 'center',
            fontSize: 12,
            color: 'var(--muted-foreground)',
          }}
        >
          No documents yet. Upload a PDF to get started.
        </div>
      )}

      {/* Document list */}
      {docs.map((doc) => (
        <DocumentRow key={doc.id} doc={doc} onDelete={handleDelete} />
      ))}
    </div>
  );
}
