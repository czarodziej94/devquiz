"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { browserApi } from "@/lib/api/browser";

// Client Component: it handles a click. The browser sends Origin automatically, which the API
// requires for state-changing requests that carry the session cookie.
export function LogoutButton() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  async function logout() {
    await browserApi.POST("/api/auth/logout");
    // Re-run the Server Components so the header (and any guarded page) sees no session.
    startTransition(() => {
      router.push("/");
      router.refresh();
    });
  }

  return (
    <button type="button" disabled={pending} onClick={() => void logout()}>
      Wyloguj
    </button>
  );
}
