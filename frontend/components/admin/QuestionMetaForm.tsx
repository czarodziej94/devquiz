"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";
import { OPTION_LABELS, parseInteger, validateMeta } from "@/lib/adminForms";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import type { AdminCategory, AdminQuestionDetail } from "@/lib/api/types";
import styles from "@/app/admin/admin.module.css";
import { SaveBar, type SaveState } from "./SaveBar";

type Props = {
  question: AdminQuestionDetail;
  categories: AdminCategory[];
  /** Option texts (default locale) so the "correct answer" list shows what A-D mean. */
  optionTexts: string[];
};

/**
 * Edits the non-text fields of a question. A controlled form: every input shows a piece of
 * React state and writes changes back to it, so the state is always the value that would be
 * sent. Numbers are kept as strings while typing (a half-typed "3." must not be forced into a
 * number) and parsed only when validating and sending.
 */
export function QuestionMetaForm({ question, categories, optionTexts }: Props) {
  const router = useRouter();
  const id = useId();
  const [categoryId, setCategoryId] = useState(question.category.id);
  const [difficulty, setDifficulty] = useState(String(question.difficulty));
  const [correctIndex, setCorrectIndex] = useState(String(question.correct_index));
  const [timeLimit, setTimeLimit] = useState(String(question.time_limit_s));
  const [sourceUrl, setSourceUrl] = useState(question.source_url);
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  // Any edit clears the previous outcome, so "Zapisano." never describes unsaved changes.
  const edit = <T,>(set: (value: T) => void) => (value: T) => {
    set(value);
    setSave({ kind: "idle" });
  };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.kind === "saving") return;
    const problem = validateMeta({ difficulty, correctIndex, timeLimit, sourceUrl });
    if (problem) {
      setSave({ kind: "error", message: problem });
      return;
    }
    setSave({ kind: "saving" });
    const { error } = await browserApi.PATCH("/api/admin/questions/{question_id}", {
      params: { path: { question_id: question.id } },
      body: {
        category_id: categoryId,
        difficulty: parseInteger(difficulty),
        correct_index: parseInteger(correctIndex),
        time_limit_s: parseInteger(timeLimit),
        source_url: sourceUrl,
      },
    });
    if (error) {
      setSave({
        kind: "error",
        message:
          errorCode(error) === "CategoryNotFound"
            ? "Ta kategoria już nie istnieje."
            : "Nie udało się zapisać. Serwer odrzucił dane albo jest niedostępny.",
      });
      return;
    }
    setSave({ kind: "saved" });
    router.refresh(); // re-read the server data so the page and the list show the new values
  }

  return (
    <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
      <h2>Dane pytania</h2>
      <div className={styles.field}>
        <label htmlFor={`${id}-category`}>Kategoria</label>
        <select
          id={`${id}-category`}
          value={categoryId}
          onChange={(e) => edit(setCategoryId)(e.target.value)}
        >
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-difficulty`}>Trudność (1–5)</label>
        <input
          id={`${id}-difficulty`}
          inputMode="numeric"
          value={difficulty}
          onChange={(e) => edit(setDifficulty)(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-correct`}>Poprawna odpowiedź</label>
        <select
          id={`${id}-correct`}
          value={correctIndex}
          onChange={(e) => edit(setCorrectIndex)(e.target.value)}
        >
          {OPTION_LABELS.map((label, index) => (
            <option key={label} value={index}>
              {label}: {(optionTexts[index] ?? "").slice(0, 60)}
            </option>
          ))}
        </select>
        <span className={styles.hint}>
          Kolejność kanoniczna: gracz widzi opcje wymieszane, serwer sam to przelicza.
        </span>
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-time`}>Limit czasu w drabince (30–60 s)</label>
        <input
          id={`${id}-time`}
          inputMode="numeric"
          value={timeLimit}
          onChange={(e) => edit(setTimeLimit)(e.target.value)}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-source`}>Źródło (adres)</label>
        <input
          id={`${id}-source`}
          value={sourceUrl}
          onChange={(e) => edit(setSourceUrl)(e.target.value)}
        />
      </div>
      <SaveBar state={save} />
    </form>
  );
}
