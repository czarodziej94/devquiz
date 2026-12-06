import { serverApi } from "@/lib/api/server";
import type { Category, Track } from "@/lib/api/types";

export type CatalogSection = { track: Track; categories: Category[] };

/** All tracks with their categories, or null when the API is unreachable. */
export async function fetchCatalog(): Promise<CatalogSection[] | null> {
  const api = serverApi();
  const tracks = await api.GET("/api/tracks").catch(() => null);
  if (!tracks?.data) return null;
  return Promise.all(
    tracks.data.map(async (track) => ({
      track,
      categories:
        (
          await api
            .GET("/api/tracks/{slug}/categories", { params: { path: { slug: track.slug } } })
            .catch(() => null)
        )?.data ?? [],
    })),
  );
}
