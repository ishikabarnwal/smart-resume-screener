/** A CSS-only spinning ring. Inherits its colour from the surrounding text. */
export default function Spinner({ large = false }) {
  return <span className={large ? "spinner lg" : "spinner"} aria-hidden="true" />;
}

/** Full-width "Loading..." placeholder for a panel that has nothing to show yet. */
export function Loading({ label = "Loading..." }) {
  return (
    <div className="loading" role="status">
      <Spinner large />
      <span>{label}</span>
    </div>
  );
}
