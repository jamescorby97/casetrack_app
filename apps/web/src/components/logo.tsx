/** Placeholder mark and name until there's a real logo. */
export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">
        <rect x="1" y="1" width="20" height="20" rx="5" className="fill-primary" />
        <path
          d="M6 15 L10 11 L13 13 L16 7"
          stroke="#87C695"
          strokeWidth="2"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span className="text-[15px] font-semibold tracking-tight">Casetrack</span>
    </span>
  );
}
