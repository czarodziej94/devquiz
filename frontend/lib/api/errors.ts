/**
 * Domain errors from the API look like `{ "detail": "GameNotFound" }`; FastAPI validation
 * errors have a list in `detail`. Returns the domain code, or null for anything else.
 */
export function errorCode(error: unknown): string | null {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const { detail } = error;
    return typeof detail === "string" ? detail : null;
  }
  return null;
}

/** A string field next to `detail`, e.g. `game_id` of an `ActiveLadderExists` error. */
export function errorField(error: unknown, field: string): string | null {
  if (typeof error === "object" && error !== null && field in error) {
    const value = (error as Record<string, unknown>)[field];
    return typeof value === "string" ? value : null;
  }
  return null;
}
