// The Alfred mark: an A cut from tuxedo lapels, with a bow tie as the crossbar.
// The lapels take the current text color; the bow tie is the brand emerald (--brand).

export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} aria-hidden="true">
      <path d="M24 5 8 43h8l8-21z" fill="currentColor" />
      <path d="M24 5l16 38h-8l-8-21z" fill="currentColor" />
      <path d="M12.5 25.5l9.5 5-9.5 5z" fill="var(--brand)" />
      <path d="M35.5 25.5l-9.5 5 9.5 5z" fill="var(--brand)" />
      <circle cx="24" cy="30.5" r="3" fill="var(--brand)" />
    </svg>
  );
}
