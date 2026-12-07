import { sessionHeaders } from "@/lib/auth";
import { serverApi } from "@/lib/api/server";
import type { Category, Track } from "@/lib/api/types";

export type CatalogSection = { track: Track; categories: Category[] };

/**
 * All tracks with their categories, or null when the API is unreachable.
 *
 * The browser's session cookie is forwarded, because `locked` is per user: without it every
 * visitor would look anonymous and a category you have already unlocked would still show a lock.
 * Reading cookies is request-time data, so callers render inside <Suspense>.
 */
export async function fetchCatalog(): Promise<CatalogSection[] | null> {
  const api = serverApi();
  const headers = (await sessionHeaders()) ?? undefined;
  const tracks = await api.GET("/api/tracks").catch(() => null);
  if (!tracks?.data) return null;
  return Promise.all(
    tracks.data.map(async (track) => ({
      track,
      categories:
        (
          await api
            .GET("/api/tracks/{slug}/categories", {
              params: { path: { slug: track.slug } },
              headers,
            })
            .catch(() => null)
        )?.data ?? [],
    })),
  );
}
