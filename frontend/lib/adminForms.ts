/**
 * Validation for the admin forms. These mirror the API's rules (SPEC.md, admin API) so the
 * admin gets an instant message; the API validates again and has the last word.
 * Every function returns a Polish error message, or null when the input is fine.
 */

export const OPTION_LABELS = ["A", "B", "C", "D"] as const;
export const MIN_TIME_LIMIT = 30;
export const MAX_TIME_LIMIT = 60;

export type MetaInput = {
  difficulty: string;
  correctIndex: string;
  timeLimit: string;
  sourceUrl: string;
};

export type TranslationInput = {
  body: string;
  options: string[];
  explanation: string;
};

/** Parses a whole number typed into a field; null for empty, decimals or junk like "3abc". */
export function parseInteger(value: string): number | null {
  const trimmed = value.trim();
  return /^-?\d+$/.test(trimmed) ? Number.parseInt(trimmed, 10) : null;
}

export function validateMeta(input: MetaInput): string | null {
  const difficulty = parseInteger(input.difficulty);
  if (difficulty === null || difficulty < 1 || difficulty > 5) {
    return "Trudność to liczba od 1 do 5.";
  }
  const correct = parseInteger(input.correctIndex);
  if (correct === null || correct < 0 || correct > 3) return "Wybierz poprawną odpowiedź.";
  const limit = parseInteger(input.timeLimit);
  if (limit === null || limit < MIN_TIME_LIMIT || limit > MAX_TIME_LIMIT) {
    return `Limit czasu to liczba sekund od ${MIN_TIME_LIMIT} do ${MAX_TIME_LIMIT}.`;
  }
  if (input.sourceUrl.length > 2000) return "Adres źródła jest za długi (maksymalnie 2000 znaków).";
  return null;
}

export function validateTranslation(input: TranslationInput): string | null {
  if (input.body.trim() === "") return "Treść pytania nie może być pusta.";
  if (input.explanation.trim() === "") return "Wyjaśnienie nie może być puste.";
  if (input.options.length !== 4) return "Pytanie musi mieć dokładnie 4 opcje.";
  const trimmed = input.options.map((o) => o.trim());
  const empty = trimmed.findIndex((o) => o === "");
  if (empty !== -1) return `Opcja ${OPTION_LABELS[empty]} jest pusta.`;
  if (new Set(trimmed).size !== 4) return "Opcje muszą być różne.";
  return null;
}
