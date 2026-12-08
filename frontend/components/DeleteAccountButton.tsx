"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { browserApi } from "@/lib/api/browser";

// Client Component: the two-step confirmation is local UI state (like a modal's "open" flag).
// A plain inline confirmation instead of window.confirm(): it is testable and accessible.
export function DeleteAccountButton() {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState(false);
  const [pending, startTransition] = useTransition();

  async function remove() {
    setError(false);
    const { response } = await browserApi.DELETE("/api/me");
    if (!response.ok) {
      setError(true);
      return;
    }
    // The server cleared the session cookie; re-run Server Components so the app sees a guest.
    startTransition(() => {
      router.push("/");
      router.refresh();
    });
  }

  if (!confirming) {
    return (
      <button type="button" onClick={() => setConfirming(true)}>
        Usuń konto
      </button>
    );
  }

  return (
    <div role="alertdialog" aria-label="Potwierdzenie usunięcia konta">
      <p>
        Konto zostanie usunięte bezpowrotnie: znikniesz z rankingu, stracisz punkty, odblokowania i
        powtórki. Nie da się tego cofnąć.
      </p>
      <button type="button" disabled={pending} onClick={() => void remove()}>
        Tak, usuń konto
      </button>{" "}
      <button type="button" disabled={pending} onClick={() => setConfirming(false)}>
        Anuluj
      </button>
      {error && <p role="alert">Nie udało się usunąć konta. Spróbuj ponownie.</p>}
    </div>
  );
}
