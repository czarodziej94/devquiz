"use client";

import { useRouter } from "next/navigation";
import { useId, useState, type FormEvent } from "react";
import { parseUnlockPoints, validateNewCategory } from "@/lib/adminCategories";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import styles from "@/app/admin/admin.module.css";
import { SaveBar, type SaveState } from "./SaveBar";

export function CategoryCreateForm({ tracks }: { tracks: { slug: string; name: string }[] }) {
  const router = useRouter();
  const id = useId();
  const [track, setTrack] = useState(tracks[0]?.slug ?? "");
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [locked, setLocked] = useState(true);
  const [points, setPoints] = useState("");
  const [save, setSave] = useState<SaveState>({ kind: "idle" });

  const touch = () => setSave({ kind: "idle" });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.kind === "saving") return;
    const problem = validateNewCategory({ track, slug, name, locked, unlockPoints: points });
    if (problem) {
      setSave({ kind: "error", message: problem });
      return;
    }
    setSave({ kind: "saving" });
    const { error } = await browserApi.POST("/api/admin/categories", {
      body: {
        track_slug: track,
        slug,
        name: name.trim(),
        is_locked_by_default: locked,
        unlock_points: parseUnlockPoints(points),
      },
    });
    if (error) {
      setSave({
        kind: "error",
        message:
          errorCode(error) === "SlugTaken"
            ? "Taki slug już istnieje w tej ścieżce."
            : "Nie udało się utworzyć kategorii.",
      });
      return;
    }
    setSlug("");
    setName("");
    setPoints("");
    setSave({ kind: "saved" });
    router.refresh();
  }

  return (
    <form className={styles.form} onSubmit={(e) => void submit(e)} noValidate>
      <h2>Nowa kategoria</h2>
      <p className={styles.hint}>
        Żeby wydzielić trudne pytania: utwórz zablokowaną kategorię (np. python-expert, próg 2500),
        a potem przenieś do niej pytania w ich edytorze.
      </p>
      <div className={styles.field}>
        <label htmlFor={`${id}-track`}>Ścieżka</label>
        <select
          id={`${id}-track`}
          value={track}
          onChange={(e) => {
            setTrack(e.target.value);
            touch();
          }}
        >
          {tracks.map((t) => (
            <option key={t.slug} value={t.slug}>
              {t.name}
            </option>
          ))}
        </select>
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-slug`}>Slug</label>
        <input
          id={`${id}-slug`}
          value={slug}
          maxLength={64}
          onChange={(e) => {
            setSlug(e.target.value);
            touch();
          }}
        />
      </div>
      <div className={styles.field}>
        <label htmlFor={`${id}-name`}>Nazwa</label>
        <input
          id={`${id}-name`}
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            touch();
          }}
        />
      </div>
      <label className={styles.check}>
        <input
          type="checkbox"
          checked={locked}
          onChange={(e) => {
            setLocked(e.target.checked);
            touch();
          }}
        />
        zablokowana (odblokowywana punktami)
      </label>
      <div className={styles.field}>
        <label htmlFor={`${id}-points`}>Próg punktów trwałych</label>
        <input
          id={`${id}-points`}
          inputMode="numeric"
          value={points}
          disabled={!locked}
          placeholder="np. 2500"
          onChange={(e) => {
            setPoints(e.target.value);
            touch();
          }}
        />
      </div>
      <SaveBar state={save} label="Utwórz kategorię" />
    </form>
  );
}
