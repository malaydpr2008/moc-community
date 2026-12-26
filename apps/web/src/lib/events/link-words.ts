/** Spec 075, step 2: what a photo or the winners of a group are called in a message. Pure: tested in plain Node. */
import type { CoverageCard } from "@moc-community/api-client";

import { pickField } from "../pick.ts";
import { namesOf } from "./coverage.ts";

/** `useTranslations()` or `getTranslations()`, for all texts. */
type Say = (key: string, values?: Record<string, string | number>) => string;

/** "Best costume, Juniors" */
export function programmeOf(card: CoverageCard, locale: string): string {
  return [pickField(locale, card, "game"), pickField(locale, card, "group")].filter(Boolean).join(", ");
}

/** "Asha Sample, Ravi Demo and 3 more" */
export function peopleOf(card: CoverageCard, locale: string, say: Say): string {
  const { names, more } = namesOf(card.photos, (photo) => pickField(locale, photo, "name"));
  const [a = "", b = ""] = names;
  return more ? say("coverage.many", { a, b, count: more }) : b ? say("coverage.two", { a, b }) : a;
}

/** "Best costume, Juniors: Asha Sample" or "Winners: Best costume, Juniors" */
export function cardTitle(card: CoverageCard, locale: string, say: Say): string {
  const parts = card.kind === "WINNERS" ? [say("coverage.winners"), programmeOf(card, locale)] : [programmeOf(card, locale), peopleOf(card, locale, say)];
  return parts.filter(Boolean).join(": ");
}

/** "1. Asha Sample, 2. Ravi Demo" */
export function placesOf(card: CoverageCard, locale: string, say: Say): string {
  return (card.winners?.places ?? []).map((p) => say("eventHome.placeName", { rank: p.rank, name: pickField(locale, p, "name") })).join(", ");
}
