/** The War Council mark (a plan crosshair) and wordmark, as inline SVG. Colours follow the text colour. */
export function LogoMark({ className = "size-6" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      aria-hidden
    >
      <circle cx="12" cy="12" r="6.5" />
      <path d="M12 2.5v5M12 16.5v5M2.5 12h5M16.5 12h5" />
      <circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <span className="flex items-center gap-2">
      <LogoMark className="size-6 text-primary" />
      <svg viewBox="0 0 132 20" className="h-5 w-auto" role="img" aria-label="War Council">
        <text
          x="0"
          y="16"
          fontFamily="Oxanium, sans-serif"
          fontWeight={600}
          fontSize="18"
          letterSpacing="0.5"
          fill="currentColor"
        >
          WAR COUNCIL
        </text>
      </svg>
    </span>
  );
}
