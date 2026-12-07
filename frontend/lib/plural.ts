/** Polish plural rules: 1 -> one, 2-4 (except 12-14) -> few, everything else -> many. */
export function pluralForm(n: number, one: string, few: string, many: string): string {
  const last = n % 10;
  const lastTwo = n % 100;
  if (n === 1) return one;
  if (last >= 2 && last <= 4 && !(lastTwo >= 12 && lastTwo <= 14)) return few;
  return many;
}
