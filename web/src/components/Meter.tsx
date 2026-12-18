import { shares } from "../today";

/** A thin progress bar: the part known (right), the part missed, and what's left. The words
 * next to it say the same, so it is hidden from screen readers. */
export function Meter({
  right,
  answered,
  total,
}: {
  right: number;
  answered: number;
  total: number;
}) {
  const share = shares(right, answered, total);
  return (
    <span className="meter" aria-hidden="true">
      <span className="meter-right" style={{ width: `${share.right}%` }} />
      <span className="meter-wrong" style={{ width: `${share.wrong}%` }} />
    </span>
  );
}
