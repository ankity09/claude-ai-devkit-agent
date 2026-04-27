interface ScopeChipProps {
  icon: React.ReactNode;
  label: string;
  onClick?: () => void;
}

export function ScopeChip({ icon, label, onClick }: ScopeChipProps) {
  return (
    <button className="scope-chip" onClick={onClick} type="button">
      {icon}
      {label}
    </button>
  );
}
