/** Spec 028: the order in which honourees are called on stage. 0 or empty means "not set". */
export function ceremonyPlace(order: number | null | undefined): number | null {
  return order && order > 0 ? order : null;
}

/** People with an order first, lowest number first; the rest after them by reference code. */
export function sortForCeremony<
  T extends { ceremony_order?: number | null; reference_code: string },
>(items: readonly T[]): T[] {
  return [...items].sort((a, b) => {
    const placeA = ceremonyPlace(a.ceremony_order) ?? Number.POSITIVE_INFINITY;
    const placeB = ceremonyPlace(b.ceremony_order) ?? Number.POSITIVE_INFINITY;
    if (placeA !== placeB) return placeA < placeB ? -1 : 1;
    return a.reference_code.localeCompare(b.reference_code);
  });
}
