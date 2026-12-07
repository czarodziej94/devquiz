import styles from "@/app/admin/admin.module.css";

export type SaveState =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved" }
  | { kind: "error"; message: string };

/** The save button plus the outcome message, shared by the admin forms. */
export function SaveBar({ state, label = "Zapisz" }: { state: SaveState; label?: string }) {
  return (
    <div className={styles.actions}>
      <button type="submit" className={styles.primary} disabled={state.kind === "saving"}>
        {state.kind === "saving" ? "Zapisywanie…" : label}
      </button>
      {state.kind === "saved" && <span role="status">Zapisano.</span>}
      {state.kind === "error" && (
        <span role="alert" className={styles.error}>
          {state.message}
        </span>
      )}
    </div>
  );
}
