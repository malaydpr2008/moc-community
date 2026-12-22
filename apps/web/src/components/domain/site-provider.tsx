"use client";

import * as React from "react";
import type { CurrentFestival, FestivalSections } from "@moc-community/api-client";

import { DEFAULT_SITE, type SiteInfo } from "@/lib/site/shared";

/** The event of the page being looked at, so the header and menus speak about that event (spec 038). */
export interface ViewedEvent {
  slug: string;
  title: string;
  title_hi: string;
  sections: FestivalSections | null;
}

interface SiteData {
  site: SiteInfo;
  current: CurrentFestival | null;
}

interface SiteContextValue extends SiteData {
  viewed: ViewedEvent | null;
  setViewed: (event: ViewedEvent | null) => void;
}

const SiteContext = React.createContext<SiteContextValue>({
  site: DEFAULT_SITE,
  current: null,
  viewed: null,
  setViewed: () => {},
});

/** The site settings and current event, read once on the server for every page (spec 015). */
export function SiteProvider({ site, current, children }: SiteData & { children: React.ReactNode }) {
  const [viewed, setViewed] = React.useState<ViewedEvent | null>(null);
  const value = React.useMemo(() => ({ site, current, viewed, setViewed }), [site, current, viewed]);
  return <SiteContext.Provider value={value}>{children}</SiteContext.Provider>;
}

export function useSite() {
  return React.useContext(SiteContext);
}
