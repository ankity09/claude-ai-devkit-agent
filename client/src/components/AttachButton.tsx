import { useState, useRef } from 'react';

interface AttachButtonProps {
  onUploaded: (filename: string) => void;
}

export function AttachButton({ onUploaded }: AttachButtonProps) {
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch('/api/documents/upload', {
        method: 'POST',
        body: formData,
      });
      if (res.ok) {
        onUploaded(file.name);
      }
    } catch {
      // silently fail
    }
    setUploading(false);
    // reset so re-selecting the same file triggers onChange
    if (fileRef.current) fileRef.current.value = '';
  };

  return (
    <>
      <input
        ref={fileRef}
        type="file"
        accept=".pdf"
        style={{ display: 'none' }}
        onChange={handleFileChange}
      />
      <button
        className="composer-chip"
        title="Attach PDF"
        type="button"
        disabled={uploading}
        onClick={() => fileRef.current?.click()}
        style={uploading ? { opacity: 0.6, cursor: 'not-allowed' } : undefined}
      >
        {uploading ? (
          <div className="dots" style={{ padding: 0 }}>
            <span /><span /><span />
          </div>
        ) : (
          <svg width="12" height="12" viewBox="0 0 16 16">
            <path
              fill="currentColor"
              d="M11.5 1a3.5 3.5 0 0 1 2.45 6L7.7 13.26a2.5 2.5 0 0 1-3.54-3.54l5.3-5.3a.75.75 0 1 1 1.06 1.06l-5.3 5.3a1 1 0 0 0 1.42 1.42L12.89 5.94A2 2 0 1 0 10.06 3.1L3.1 10.06a3 3 0 1 0 4.24 4.24l6.36-6.36a.75.75 0 1 1 1.06 1.06l-6.36 6.36a4.5 4.5 0 0 1-6.36-6.36l6.96-6.96A3.48 3.48 0 0 1 11.5 1z"
            />
          </svg>
        )}
        {uploading ? 'Uploading...' : 'Attach PDF'}
      </button>
    </>
  );
}
