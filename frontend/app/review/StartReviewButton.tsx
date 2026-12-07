"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";
import styles from "./review.module.css";

export function StartReviewButton({ disabled }: { disabled: boolean }) {
  const router = useRouter();
  // The same two kinds of "busy" as the other start buttons: the API call, then the navigation.
  const [requesting, setRequesting] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const pending = requesting || navigating;

  async function start() {
    setRequesting(true);
    setError(null);
    // No track or category: a review draws the due questions from every category.
    const { data, error: apiError } = await browserApi.POST("/api/games", {
      body: { mode: "review" },
    });
    setRequesting(false);
    if (data) {
      startNavigation(() => router.push(`/play/${data.id}`));
      return;
    }
    setError(
      errorCode(apiError) === "NothingToReview"
        ? "Nie masz teraz pytań do powtórki."
        : "Nie udało się rozpocząć powtórki. Spróbuj ponownie.",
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
        {pending ? "Start…" : "Zacznij powtórkę"}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
