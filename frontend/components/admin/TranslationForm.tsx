"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";
import { Markdown } from "@/components/Markdown";
import { OPTION_LABELS, validateTranslation } from "@/lib/adminForms";
import { browserApi } from "@/lib/api/browser";
import type { AdminTranslation } from "@/lib/api/types";
import styles from "@/app/admin/admin.module.css";
import { SaveBar, type SaveState } from "./SaveBar";

/** Edits the text of one translation (body, four options, explanation) with a live preview. */
export function TranslationForm({
  questionId,
  translation,
  approved,
}: {
  questionId: string;
  translation: AdminTranslation;
  approved: boolean;
}) {
  const router = useRouter();
  const id = useId();
  const [body, setBody] = useState(translation.body_md);
  const [options, setOptions] = useState(translation.options);
  const [explanation, setExplanation] = useState(translation.explanation_md);
  const [preview, setPreview] = useState(false);
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  const touch = () => setSave({ kind: "idle" });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.kind === "saving") return;
    const problem = validateTranslation({ body, options, explanation });
    if (problem) {
      setSave({ kind: "error", message: problem });
      return;
    }
    setSave({ kind: "saving" });
    const { error } = await browserApi.PUT(
      "/api/admin/questions/{question_id}/translations/{locale}",
      {
        params: { path: { question_id: questionId, locale: translation.locale } },
        body: {
          body_md: body.trim(),
          options: options.map((o) => o.trim()),
          explanation_md: explanation.trim(),
        },
      },
    );
    if (error) {
      setSave({
        kind: "error",
        message: "Nie udało się zapisać. Serwer odrzucił dane albo jest niedostępny.",
      });
      return;
    }
    setSave({ kind: "saved" });
    router.refresh();
  }

  return (
    <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
      <h2>Treść ({translation.locale})</h2>
      {approved && (
        <p className={styles.hint}>
          To pytanie jest zatwierdzone: zmiany są od razu widoczne dla graczy.
        </p>
      )}
      <div className={styles.field}>
        <label htmlFor={`${id}-body`}>Treść pytania (Markdown)</label>
        <textarea
          id={`${id}-body`}
          value={body}
          onChange={(e) => {
            setBody(e.target.value);
            touch();
          }}
        />
      </div>
      <p className={styles.hint}>
        Opcje są w kolejności kanonicznej: jeśli zmieniasz ich kolejność, popraw też „Poprawną
        odpowiedź” w danych pytania.
      </p>
      {OPTION_LABELS.map((label, index) => (
        <div key={label} className={styles.field}>
          <label htmlFor={`${id}-option-${index}`}>Opcja {label}</label>
          <input
            id={`${id}-option-${index}`}
            value={options[index] ?? ""}
            onChange={(e) => {
              setOptions(options.map((o, i) => (i === index ? e.target.value : o)));
              touch();
            }}
          />
        </div>
      ))}
      <div className={styles.field}>
        <label htmlFor={`${id}-explanation`}>Wyjaśnienie (Markdown)</label>
        <textarea
          id={`${id}-explanation`}
          value={explanation}
          onChange={(e) => {
            setExplanation(e.target.value);
            touch();
          }}
        />
      </div>
      <div className={styles.actions}>
        <button type="button" className={styles.secondary} onClick={() => setPreview(!preview)}>
          {preview ? "Ukryj podgląd" : "Pokaż podgląd"}
        </button>
      </div>
      {preview && (
        <div aria-label="Podgląd">
          <Markdown>{body}</Markdown>
          <ol type="A">
            {options.map((option, index) => (
              <li key={index}>
                <Markdown inline>{option}</Markdown>
              </li>
            ))}
          </ol>
          <Markdown>{explanation}</Markdown>
        </div>
      )}
      <SaveBar state={save} label="Zapisz treść" />
    </form>
  );
}
