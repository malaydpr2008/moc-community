/**
 * Who runs an event: an organization with its own name and picture (spec 032 FR-016). The name and the logo of the
 * site are another matter: they stand in only when the event names nobody.
 */
export interface Organization {
  en: string;
  hi: string;
  picture: string | null;
  /** False when the site stands in. */
  own: boolean;
}

export function organizationOf(
  event:
    | { organizer_name?: string | null; organizer_name_hi?: string | null; organizer_logo_url?: string | null }
    | null
    | undefined,
  site: { nameEn: string; nameHi: string; logoUrl: string | null },
): Organization {
  const en = event?.organizer_name?.trim() ?? "";
  const hi = event?.organizer_name_hi?.trim() ?? "";
  if (!en && !hi) return { en: site.nameEn, hi: site.nameHi, picture: site.logoUrl, own: false };
  // The API can put its inner address in front of the path.
  const picture = event?.organizer_logo_url?.replace(/^https?:\/\/[^/]+/, "") || null;
  return { en, hi, picture, own: true };
}

/**
 * A browser prints the title of the page above every sheet and names the PDF file after it. The title ends with the
 * name of the site; on a paper of an event its organization takes that place.
 */
export function paperTitle(title: string, siteNames: readonly string[], organization: string): string {
  const name = siteNames.find((n) => n && title.endsWith(n));
  return name && organization ? title.slice(0, -name.length) + organization : title;
}
