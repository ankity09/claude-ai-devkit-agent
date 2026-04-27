interface AvatarUserProps {
  initials?: string;
  size?: number;
  fontSize?: number;
}

export function AvatarUser({ initials = 'AY', size, fontSize }: AvatarUserProps) {
  return (
    <div
      className="avatar avatar-user"
      style={size ? { width: size, height: size, fontSize: fontSize ?? 11 } : undefined}
    >
      {initials}
    </div>
  );
}

export function AvatarAI() {
  return (
    <div className="avatar avatar-ai">
      <svg width="14" height="14" viewBox="0 0 16 16">
        <path
          fill="currentColor"
          d="M8 1l1.5 4.5L14 7l-4.5 1.5L8 13l-1.5-4.5L2 7l4.5-1.5z"
        />
      </svg>
    </div>
  );
}
