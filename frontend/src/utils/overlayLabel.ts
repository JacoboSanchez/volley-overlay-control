/** "court1 — Centre court" for a scoreboard picker, or just the id when the
 *  overlay has no description. */
export function overlayLabel(overlay: { oid: string; description?: string | null }): string {
  return overlay.description ? `${overlay.oid} — ${overlay.description}` : overlay.oid;
}
