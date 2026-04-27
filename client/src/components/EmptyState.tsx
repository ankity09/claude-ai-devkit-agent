interface EmptyStateProps {
  onSuggestion: (text: string) => void;
}

const SUGGESTIONS = [
  'Show me Q3 revenue',
  'Why is my job slow?',
  'Build a churn dashboard',
  'What tools can you use?',
];

export function EmptyState({ onSuggestion }: EmptyStateProps) {
  return (
    <div
      style={{
        maxWidth: 600,
        margin: '120px auto 0',
        textAlign: 'center',
      }}
    >
      <h1
        style={{
          fontSize: 28,
          fontWeight: 600,
          marginBottom: 8,
          letterSpacing: '-0.01em',
          color: 'var(--foreground)',
          fontFamily: 'var(--font-display)',
        }}
      >
        What can I do for you?
      </h1>
      <p
        style={{
          fontSize: 14,
          color: 'var(--muted-foreground)',
          marginBottom: 28,
        }}
      >
        Ask about your data, jobs, or anything in your workspace.
      </p>
      <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            className="sugg-chip"
            onClick={() => onSuggestion(s)}
            type="button"
          >
            {s}
          </button>
        ))}
      </div>
    </div>
  );
}
