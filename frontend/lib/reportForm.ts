import type { ReportReason } from "@/lib/api/types";

export const MAX_COMMENT_LENGTH = 1000;

/** Reasons in the order shown to the player. The keys are the API's enum values. */
export const REASONS: { value: ReportReason; label: string }[] = [
  { value: "wrong_answer", label: "Poprawna odpowiedź jest błędna" },
  { value: "unclear", label: "Pytanie jest niejasne lub niejednoznaczne" },
  { value: "outdated", label: "Pytanie jest nieaktualne" },
  { value: "typo", label: "Literówka lub błąd w treści" },
  { value: "other", label: "Coś innego" },
];

/**
 * Client-side validation, mirroring the API rules so the player gets an instant message.
 * The API validates again (a client is never trusted); this only saves a round trip.
 * Returns an error message in Polish, or null when the form is fine.
 */
export function validateReport(reason: ReportReason | "", comment: string): string | null {
  if (reason === "") return "Wybierz powód zgłoszenia.";
  const trimmed = comment.trim();
  if (reason === "other" && trimmed === "") return "Opisz, co jest nie tak.";
  if (trimmed.length > MAX_COMMENT_LENGTH) {
    return `Komentarz jest za długi (maksymalnie ${MAX_COMMENT_LENGTH} znaków).`;
  }
  return null;
}
