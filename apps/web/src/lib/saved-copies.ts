/**
 * Which saved copies leave the phone after an event was deleted (ADR 0011). A record with a change
 * that was not sent yet stays. Some keys hold two ids, such as a match and its side.
 */
export function savedKeysToDrop(keys: readonly string[], waiting: ReadonlySet<string>): string[] {
  const ids = [...waiting].filter(Boolean);
  return keys.filter((key) => !ids.some((id) => key.includes(id)));
}
