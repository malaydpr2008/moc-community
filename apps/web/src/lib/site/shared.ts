/** Site settings as the pages use them, safe on the server and in the browser (spec 015 FR-008). */
import type { SiteSettings } from "@moc-community/api-client";

import { choiceOf, type CoverageChoice } from "@/lib/events/coverage-choice";
import { pick } from "@/lib/pick";

export interface SiteInfo {
  nameEn: string;
  nameHi: string;
  shortName: string;
  taglineEn: string;
  taglineHi: string;
  logoUrl: string | null;
  coverUrl: string | null;
  aboutEn: string;
  aboutHi: string;
  contactPhone: string;
  whatsapp: string;
  /** Spec 053: the links of the WhatsApp channel and of the group for everybody; empty: nothing about it is shown. */
  whatsappChannel: string;
  whatsappGroup: string;
  /** Spec 075: when visitors see the coverage. */
  coverage: CoverageChoice;
  /** Spec 036: what this website is, apart from the community and from every event. */
  platformLineEn: string;
  platformLineHi: string;
  purposeEn: string;
  purposeHi: string;
  isDefault: boolean;
}

/** The neutral defaults shown until an Admin fills in the site settings. */
export const DEFAULT_SITE: SiteInfo = {
  nameEn: "Our samaj",
  nameHi: "हमारा समाज",
  shortName: "",
  taglineEn: "",
  taglineHi: "",
  logoUrl: null,
  coverUrl: null,
  aboutEn: "",
  aboutHi: "",
  contactPhone: "",
  whatsapp: "",
  whatsappChannel: "",
  whatsappGroup: "",
  coverage: "auto",
  platformLineEn: "",
  platformLineHi: "",
  purposeEn: "",
  purposeHi: "",
  isDefault: true,
};

/**
 * The API builds image addresses from the address it was called on, which for server calls is the
 * internal one; keep only the path so the browser loads it from this site.
 */
export function mediaPath(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url, "http://placeholder.invalid");
    return `${parsed.pathname}${parsed.search}`;
  } catch {
    return null;
  }
}

export function toSiteInfo(data: SiteSettings): SiteInfo {
  return {
    // Spec 020: either name may be empty; each falls back to the other, then to the neutral default.
    nameEn: data.name_en?.trim() || data.name_hi?.trim() || DEFAULT_SITE.nameEn,
    nameHi: data.name_hi?.trim() || data.name_en?.trim() || DEFAULT_SITE.nameHi,
    shortName: data.short_name ?? "",
    taglineEn: data.tagline_en ?? "",
    taglineHi: data.tagline_hi ?? "",
    logoUrl: mediaPath(data.logo_url),
    coverUrl: mediaPath(data.cover_url),
    aboutEn: data.about_en ?? "",
    aboutHi: data.about_hi ?? "",
    contactPhone: data.contact_phone ?? "",
    whatsapp: data.whatsapp ?? "",
    whatsappChannel: data.whatsapp_channel ?? "",
    whatsappGroup: data.whatsapp_group ?? "",
    coverage: choiceOf(data),
    platformLineEn: data.platform_line_en ?? "",
    platformLineHi: data.platform_line_hi ?? "",
    purposeEn: data.purpose_en ?? "",
    purposeHi: data.purpose_hi ?? "",
    isDefault: data.is_default,
  };
}

export function siteName(site: SiteInfo, locale: string): string {
  return locale === "hi" ? site.nameHi : site.nameEn;
}

export function siteShortName(site: SiteInfo, locale: string): string {
  return site.shortName || siteName(site, locale);
}

export function siteTagline(site: SiteInfo, locale: string): string {
  return pick(locale, site.taglineEn, site.taglineHi);
}

export function siteAbout(site: SiteInfo, locale: string): string {
  return pick(locale, site.aboutEn, site.aboutHi);
}

export function sitePlatformLine(site: SiteInfo, locale: string): string {
  return pick(locale, site.platformLineEn, site.platformLineHi).trim();
}

export function sitePurpose(site: SiteInfo, locale: string): string {
  return pick(locale, site.purposeEn, site.purposeHi).trim();
}

/** Two letters for the logo spot when no logo is set. */
export function siteInitials(site: SiteInfo, locale: string): string {
  const words = siteShortName(site, locale).split(/\s+/).filter(Boolean);
  return words
    .slice(0, 2)
    .map((w) => Array.from(w)[0] ?? "")
    .join("")
    .toUpperCase();
}
