"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import styles from "./learn.module.css";

type Props = { trackSlug: string; categorySlug: string; disabled: boolean };

export function StartGameButton({ trackSlug, categorySlug, disabled }: Props) {
  const router = useRouter();
  // Two kinds of "busy": waiting for the API, and the route transition after it. Next.js keeps
  // hidden pages mounted (Activity), so state must never stay "busy" once we have navigated
  // away, or the button would still be disabled when the player comes back to play again.
  const [requesting, setRequesting] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const pending = requesting || navigating;

  async function start() {
    setRequesting(true);
    setError(null);
    // Browser -> Next.js /api rewrite -> FastAPI; the response sets the anonymous cookie.
    const { data, error: apiError } = await browserApi.POST("/api/games", {
      body: { mode: "learning", track_slug: trackSlug, category_slug: categorySlug },
    });
    setRequesting(false);
    if (data) {
      // The transition stays pending until the new page is shown, then resets by itself.
      startNavigation(() => router.push(`/play/${data.id}`));
      return;
    }
    const code = errorCode(apiError);
    setError(
      code === "NotEnoughQuestions"
        ? "Ta kategoria nie ma jeszcze dość pytań."
        : code === "CategoryLocked"
          ? "Ta kategoria jest jeszcze zablokowana."
          : "Nie udało się rozpocząć gry. Spróbuj ponownie.",
    );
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
