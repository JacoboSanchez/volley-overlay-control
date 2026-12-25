/** Leaves the app for a page the server renders, in place of this one. */
export function openPage(path: string): void {
  window.location.replace(path);
}
