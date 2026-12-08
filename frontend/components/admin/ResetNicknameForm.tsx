"use client";

import { useId, useState, type FormEvent } from "react";
import styles from "@/app/admin/admin.module.css";
import { browserApi } from "@/lib/api/browser";
import { SaveBar, type SaveState } from "./SaveBar";

export function ResetNicknameForm() {
  const id = useId();
  const [nick, setNick] = useState("");
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.kind === "saving") return;
    if (nick.trim() === "") {
      setSave({ kind: "error", message: "Podaj nick." });
      return;
    }
    setSave({ kind: "saving" });
    const { response } = await browserApi.POST("/api/admin/users/reset-nickname", {
      body: { display_name: nick.trim() },
    });
    if (response.status === 404) {
      setSave({ kind: "error", message: "Nie ma gracza o takim nicku." });
      return;
    }
    if (!response.ok) {
      setSave({ kind: "error", message: "Nie udało się wyczyścić nicku." });
      return;
    }
    setNick("");
    setSave({ kind: "saved" });
  }

  return (
    <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
      <div className={styles.field}>
        <label htmlFor={`${id}-nick`}>Nick do wyczyszczenia</label>
        <input
          id={`${id}-nick`}
          value={nick}
          maxLength={20}
          onChange={(e) => {
            setNick(e.target.value);
            setSave({ kind: "idle" });
          }}
        />
      </div>
      <SaveBar state={save} label="Wyczyść nick" />
    </form>
  );
}
