import { parseInteger } from "@/lib/adminForms";

/** Mirrors the API: lowercase letters and digits, single dashes between them, up to 64 chars. */
export const SLUG_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/;

export type CategoryInput = { name: string; locked: boolean; unlockPoints: string };

/** The threshold as the API wants it: a positive integer, or null when the field is empty. */
export function parseUnlockPoints(value: string): number | null {
  return parseInteger(value);
}

export function validateCategory(input: CategoryInput): string | null {
  const name = input.name.trim();
  if (name === "") return "Nazwa nie może być pusta.";
  if (name.length > 128) return "Nazwa jest za długa (maksymalnie 128 znaków).";
  const raw = input.unlockPoints.trim();
  if (raw !== "") {
    const points = parseUnlockPoints(raw);
    if (points === null || points < 1) return "Próg to dodatnia liczba całkowita punktów.";
    if (!input.locked) return "Próg punktów ma sens tylko dla zablokowanej kategorii.";
  }
  return null;
}

export function validateNewCategory(input: CategoryInput & { slug: string; track: string }): string | null {
  if (input.track === "") return "Wybierz ścieżkę.";
  if (input.slug.length === 0 || input.slug.length > 64 || !SLUG_PATTERN.test(input.slug)) {
    return "Slug to małe litery i cyfry, rozdzielone pojedynczymi myślnikami (np. python-expert).";
  }
  return validateCategory(input);
}
