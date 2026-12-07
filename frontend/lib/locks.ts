import type { Category } from "@/lib/api/types";
import { pluralForm } from "@/lib/plural";

/** "1 punkt", "2 punkty", "5 punktów". */
export function pointsLabel(n: number): string {
  return `${n.toLocaleString("pl-PL")} ${pluralForm(n, "punkt", "punkty", "punktów")}`;
}

/**
 * Why a category is locked, in words for the player; null when it is open.
 * `points` is the caller's permanent points, or null when logged out.
 */
export function lockMessage(
  category: Pick<Category, "locked" | "unlock_points">,
  points: number | null,
): string | null {
  if (!category.locked) return null;
  if (category.unlock_points === null) return "Ta kategoria jest zablokowana.";
  const need = `Odblokujesz ją za ${pointsLabel(category.unlock_points)} zdobytych w trybie rankingowym.`;
  if (points === null) return `${need} Zaloguj się, żeby je zbierać.`;
  const missing = Math.max(0, category.unlock_points - points);
  return `${need} Masz ${pointsLabel(points)}, brakuje ${pointsLabel(missing)}.`;
}
