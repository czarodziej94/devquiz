import styles from "./Difficulty.module.css";

const MAX = 5;
const LABELS = ["", "podstawowa", "łatwa", "średnia", "trudna", "ekspercka"];

/** Question difficulty, 1 to 5, as filled dots plus text (never colour alone). */
export function Difficulty({ level }: { level: number }) {
  const clamped = Math.min(MAX, Math.max(1, Math.round(level)));
  return (
    <span className={styles.badge} title={`Trudność ${clamped} z ${MAX}`}>
      <span className={styles.label}>Trudność: {LABELS[clamped]}</span>
      <span className={styles.dots} role="img" aria-label={`${clamped} z ${MAX}`}>
        {Array.from({ length: MAX }, (_, i) => (
          <span key={i} className={i < clamped ? styles.on : styles.off} aria-hidden="true" />
        ))}
      </span>
    </span>
  );
}
