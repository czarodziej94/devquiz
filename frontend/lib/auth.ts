import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import { serverApi } from "@/lib/api/server";
import type { Me } from "@/lib/api/types";

const SESSION_COOKIE = "dq_session";

/**
 * The logged-in user, or null. Server Components run on the Next.js server, not in the
 * browser, so they have no cookies of their own: we read the browser's request cookie with
 * `cookies()` and forward it to FastAPI, which is the only place that validates sessions
 * (like a view calling an internal auth service with the user's session).
 *
 * `cookies()` is request-time data, so callers must render inside <Suspense> (cacheComponents).
 * `cache()` dedupes the call within one request: header and page share a single API round trip.
 */
export const getCurrentUser = cache(async (): Promise<Me | null> => {
  const headers = await sessionHeaders();
  if (!headers) return null;
  const { data } = await serverApi()
    .GET("/api/me", { headers })
    .catch(() => ({ data: undefined }));
  return data ?? null;
});

/** Headers that forward the browser's session cookie to the API; null when logged out. */
export async function sessionHeaders(): Promise<{ cookie: string } | null> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  return token ? { cookie: `${SESSION_COOKIE}=${token}` } : null;
}

/**
 * Page guard: returns the user or redirects to /login. This is a UX convenience only; the real
 * protection is the API answering 401 without a valid session. Call it in the page itself,
 * not in a layout: layouts are not re-rendered on client navigation between sibling pages,
 * so a guard there can be skipped.
 */
export async function requireUser(): Promise<Me> {
  const user = await getCurrentUser();
  if (!user) redirect("/login");
  return user;
}

/**
 * Page guard for the admin panel: logged out goes to /login, a regular user gets a 404 (the
 * panel is not advertised). Like `requireUser`, only a convenience: every /api/admin route
 * answers 401/403 on its own, so skipping this guard exposes nothing.
 */
export async function requireAdmin(): Promise<Me> {
  const user = await requireUser();
  if (!user.is_admin) notFound();
  return user;
}
