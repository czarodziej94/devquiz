"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import styles from "./learn.module.css";

type Props = { trackSlug: string; categorySlug: string; disabled: boolean };

export function StartGameButton({ trackSlug, categorySlug, disabled }: Props) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setPending(true);
    setError(null);
    // Browser -> Next.js /api rewrite -> FastAPI; the response sets the anonymous cookie.
    const { data, error: apiError } = await browserApi.POST("/api/games", {
      body: { mode: "learning", track_slug: trackSlug, category_slug: categorySlug },
    });
    if (data) {
      router.push(`/play/${data.id}`);
      return; // keep "pending" so the button stays disabled while navigating
    }
    setError(
      errorCode(apiError) === "NotEnoughQuestions"
        ? "Ta kategoria nie ma jeszcze dość pytań."
        : "Nie udało się rozpocząć gry. Spróbuj ponownie.",
    );
    setPending(false);
  }

  return (
    <div>
      <button
        type="button"
        className={styles.button}
        disabled={disabled || pending}
        onClick={() => void start()}
      >
        {pending ? "Start…" : "Zacznij naukę"}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
