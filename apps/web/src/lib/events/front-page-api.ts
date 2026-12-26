import { apiFetch, type CurrentFestival, type FestivalList, type SiteSettings } from "@moc-community/api-client";

import { choiceOf, fieldsOf, type CoverageChoice } from "./coverage-choice";

const SITE = "/api/v1/site/";
const fresh = { cache: "no-store" } as const;

export interface FrontPage {
  choice: CoverageChoice;
  /** The event that stands on the front page now. */
  event: FestivalList | null;
}

/** Null when there is no answer. */
export async function fetchFrontPage(): Promise<FrontPage | null> {
  const [site, current] = await Promise.all([
    apiFetch<SiteSettings>(SITE, fresh),
    apiFetch<CurrentFestival>("/api/v1/festivals/current/", fresh),
  ]);
  return site.data && current.data ? { choice: choiceOf(site.data), event: current.data.festival } : null;
}

export const saveChoice = (choice: CoverageChoice) =>
  apiFetch<SiteSettings>(SITE, { method: "PATCH", body: JSON.stringify(fieldsOf(choice)) });

/** The website keeps its pages for up to a minute. After this the next visitor gets new ones. */
export const renewPages = () => apiFetch<null>("/site-changed", { method: "POST" });
