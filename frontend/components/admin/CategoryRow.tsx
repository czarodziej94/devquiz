"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { parseUnlockPoints, validateCategory } from "@/lib/adminCategories";
import { browserApi } from "@/lib/api/browser";
import type { AdminCategory } from "@/lib/api/types";
import styles from "@/app/admin/admin.module.css";
import type { SaveState } from "./SaveBar";

/**
 * One category as an editable table row. It is a row of inputs, not a `<form>`, because a
 * `<form>` cannot sit directly inside a `<tr>`; the Enter key and the button both call `save`.
 */
export function CategoryRow({ category }: { category: AdminCategory }) {
  const router = useRouter();
  const id = useId();
  const [name, setName] = useState(category.name);
  const [locked, setLocked] = useState(category.is_locked_by_default);
  const [points, setPoints] = useState(category.unlock_points === null ? "" : String(category.unlock_points));
  const [state, setState] = useState<SaveState>({ kind: "idle" });

  const dirty =
    name !== category.name ||
    locked !== category.is_locked_by_default ||
    points !== (category.unlock_points === null ? "" : String(category.unlock_points));

  async function save() {
    if (state.kind === "saving") return;
    const problem = validateCategory({ name, locked, unlockPoints: points });
    if (problem) {
      setState({ kind: "error", message: problem });
      return;
    }
    setState({ kind: "saving" });
    const { error } = await browserApi.PATCH("/api/admin/categories/{category_id}", {
      params: { path: { category_id: category.id } },
      // null removes the threshold; the API tells "not sent" from "explicitly null".
      body: { name: name.trim(), is_locked_by_default: locked, unlock_points: parseUnlockPoints(points) },
    });
    if (error) {
      setState({
        kind: "error",
        message: "Nie udało się zapisać. Serwer odrzucił dane albo jest niedostępny.",
      });
      return;
    }
    setState({ kind: "saved" });
    router.refresh();
  }

  const onEnter = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      void save();
    }
  };
  const touch = () => setState({ kind: "idle" });

  return (
    <tr>
      <td>
        {category.track_slug}/{category.slug}
      </td>
      <td>
        <input
          aria-label={`Nazwa: ${category.slug}`}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            touch();
          }}
          onKeyDown={onEnter}
        />
      </td>
      <td>
        <label className={styles.check} htmlFor={`${id}-locked`}>
          <input
            id={`${id}-locked`}
            type="checkbox"
            checked={locked}
            onChange={(e) => {
              setLocked(e.target.checked);
              touch();
            }}
          />
          zablokowana
        </label>
      </td>
      <td>
        <input
          aria-label={`Próg punktów: ${category.slug}`}
          inputMode="numeric"
          value={points}
          disabled={!locked}
          placeholder="brak"
          onChange={(e) => {
            setPoints(e.target.value);
            touch();
          }}
          onKeyDown={onEnter}
          size={8}
        />
      </td>
      <td className={styles.num}>
        {category.questions.approved} / {category.questions.draft} / {category.questions.retired}
      </td>
      <td>
        <div className={styles.actions}>
          <button
            type="button"
            className={styles.primary}
            disabled={!dirty || state.kind === "saving"}
            onClick={() => void save()}
          >
            {state.kind === "saving" ? "Zapisywanie…" : "Zapisz"}
          </button>
          {state.kind === "saved" && <span role="status">Zapisano.</span>}
          {state.kind === "error" && (
            <span role="alert" className={styles.error}>
              {state.message}
            </span>
          )}
        </div>
      </td>
    </tr>
  );
}
