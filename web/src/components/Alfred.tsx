// Alfred as a presence: the glowing core on the home page, and a small avatar wherever Alfred
// speaks. Both are decoration for screen readers; what Alfred says is plain text next to them.
import type { ReactNode } from "react";

import { LogoMark } from "./Logo";

/** The animated core: rings turning around the logo, over a soft glow. */
export function AlfredCore({ size = 260 }: { size?: number }) {
  return (
    <div className="core" style={{ width: size, height: size }} aria-hidden="true">
      <div className="core-glow" />
      <svg className="core-ring core-ring-slow" viewBox="0 0 280 280">
        <circle cx="140" cy="140" r="134" className="core-hairline" />
        <circle cx="140" cy="140" r="124" className="core-ticks" />
        <path d="M140 6 A134 134 0 0 1 252 66" className="core-arc" />
      </svg>
      <svg className="core-ring core-ring-fast" viewBox="0 0 280 280">
        <circle cx="140" cy="140" r="106" className="core-orbit core-orbit-lilac" />
        <circle cx="140" cy="140" r="106" className="core-orbit core-orbit-brand" />
        <circle cx="140" cy="140" r="94" className="core-hairline core-hairline-faint" />
      </svg>
      <div className="core-center">
        <LogoMark size={Math.round(size * 0.27)} />
      </div>
    </div>
  );
}

/** A line from Alfred: the small glowing avatar, its name, then what it says. */
export function AlfredSays({
  children,
  tone = "plain",
}: {
  children: ReactNode;
  tone?: "plain" | "lit";
}) {
  return (
    <div className={tone === "lit" ? "alfred-says lit" : "alfred-says"}>
      <span className="avatar" aria-hidden="true">
        <LogoMark size={24} />
      </span>
      <div className="alfred-body">
        <span className="mono alfred-name">alfred</span>
        {children}
      </div>
    </div>
  );
}
