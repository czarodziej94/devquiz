"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode, errorField } from "@/lib/api/errors";
import styles from "./ladder.module.css";

type Props = { trackSlug: string; categorySlug: string | null; disabled: boolean; label: string };

type Problem = { message: string; resumeGameId?: string; needsNickname?: boolean };

export function StartLadderButton({ trackSlug, categorySlug, disabled, label }: Props) {
  const router = useRouter();
  // Same two kinds of "busy" as the learning button: the API call, then the route transition.
  const [requesting, setRequesting] = useState(false);
  const [navigating, startNavigation] = useTransition();
  const [problem, setProblem] = useState<Problem | null>(null);
  const pending = requesting || navigating;

  async function start() {
    setRequesting(true);
    setProblem(null);
    const { data, error } = await browserApi.POST("/api/games", {
      // Without a category the server draws from every category (a mixed ladder).
      body: { mode: "ladder", track_slug: trackSlug, ...(categorySlug ? { category_slug: categorySlug } : {}) },
    });
    setRequesting(false);
    if (data) {
      startNavigation(() => router.push(`/ladder/${data.id}`));
      return;
    }
    switch (errorCode(error)) {
      case "ActiveLadderExists":
        setProblem({
          message: "Masz już rozpoczętą grę rankingową.",
          resumeGameId: errorField(error, "game_id") ?? undefined,
        });
        break;
      case "NicknameRequired":
        setProblem({ message: "Najpierw wybierz nick.", needsNickname: true });
        break;
      case "LoginRequired":
        setProblem({ message: "Zaloguj się, żeby grać o punkty." });
        break;
      case "CategoryLocked":
        setProblem({ message: "Ta kategoria jest jeszcze zablokowana." });
        break;
      case "NotEnoughQuestions":
        setProblem({ message: "Ta kategoria nie ma jeszcze dość pytań na drabinkę." });
        break;
      default:
        setProblem({ message: "Nie udało się rozpocząć gry. Spróbuj ponownie." });
    }
  }

  return (
    <div>
      <button
        type="button"
        className={styles.button}
        disabled={disabled || pending}
        onClick={() => void start()}
      >
        {pending ? "Start…" : label}
      </button>
      {problem && (
        <p role="alert">
          {problem.message}{" "}
          {problem.resumeGameId && <Link href={`/ladder/${problem.resumeGameId}`}>Kontynuuj grę</Link>}
          {problem.needsNickname && <Link href="/welcome">Wybierz nick</Link>}
        </p>
      )}
    </div>
  );
}
