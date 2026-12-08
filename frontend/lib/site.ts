// Public origin of the site, for absolute URLs in share metadata, robots.txt and the sitemap.
// SITE_URL is a build argument (see Dockerfile): Next.js prerenders metadata at build time, so
// a runtime-only variable would bake "localhost" into every shared link.
export const SITE_URL = process.env.SITE_URL ?? "http://localhost:3000";

export const SITE_NAME = "DevQuiz";
export const SITE_DESCRIPTION =
  "Quiz z wiedzy fullstack: Python, bazy danych, frontend, DevOps. Codzienne pytanie, tryb nauki i ranking.";
