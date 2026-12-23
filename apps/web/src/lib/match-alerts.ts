/** Spec 056, story 5: what a tap on the bell of one match does, and what the person reads then. */

export type MatchAlertNote = "on" | "off" | "onlyHere" | "install" | "denied" | "unsupported" | "failed";
type Phone = "on" | "denied" | "unavailable" | "failed" | "install" | "unsupported";

/**
 * Members also see the line behind their bell on the website, so for them the wish is kept when the
 * phone cannot ring. A visitor would wait for nothing: then it stays off, with the reason.
 */
export function matchAlertNote(on: boolean, phone: Phone, signedIn: boolean): { keeps: boolean; note: MatchAlertNote } {
  if (!on) return { keeps: true, note: "off" };
  if (phone === "on") return { keeps: true, note: "on" };
  const why = phone === "unavailable" ? "failed" : phone;
  // On an iPhone the steps help more than the comfort.
  return { keeps: signedIn, note: signedIn && why !== "install" ? "onlyHere" : why };
}
