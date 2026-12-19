/** Rows per page of the account's match lists (reports and the match picker). */
export const MATCH_PAGE_SIZE = 20;

/** How many pages *total* matches fill — at least one, even when empty. */
export function pageCountFor(total: number): number {
  return Math.max(1, Math.ceil(total / MATCH_PAGE_SIZE));
}
