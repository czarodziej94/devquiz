"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { browserApi } from "@/lib/api/browser";
import { errorCode } from "@/lib/api/errors";

const MESSAGES: Record<string, string> = {
  InvalidNickname: "Nick ma 3–20 znaków: litery, cyfry, podkreślenie lub myślnik.",
  NicknameTaken: "Ten nick jest już zajęty.",
  NicknameNotAllowed: "Ten nick jest niedozwolony. Wybierz inny.",
};

type Props = { initial?: string; redirectTo?: string };

// Client Component: a controlled input is state (like a form object kept between requests).
// The server stays the judge of validity; this only shows its verdict.
export function NicknameForm({ initial = "", redirectTo }: Props) {
  const router = useRouter();
  const [value, setValue] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, startTransition] = useTransition();

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSaved(false);
    const { data, error: apiError } = await browserApi.PATCH("/api/me", {
      body: { display_name: value },
    });
    if (!data) {
      setError(MESSAGES[errorCode(apiError) ?? ""] ?? "Nie udało się zapisać nicku.");
      return;
    }
    setSaved(true);
    startTransition(() => {
      if (redirectTo) router.push(redirectTo);
      router.refresh(); // re-render Server Components: the header shows the new nick
    });
  }

  return (
    <form onSubmit={(e) => void submit(e)}>
      <label>
        Nick (widoczny publicznie){" "}
        <input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          minLength={3}
          maxLength={20}
          required
        />
      </label>{" "}
      <button type="submit" disabled={pending}>
        Zapisz
      </button>
      {error && <p role="alert">{error}</p>}
      {saved && !error && <p role="status">Zapisano.</p>}
    </form>
  );
}
