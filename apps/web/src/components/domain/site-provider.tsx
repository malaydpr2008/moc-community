"use client";

import * as React from "react";
import type { CurrentFestival } from "@moc-community/api-client";

import { DEFAULT_SITE, type SiteInfo } from "@/lib/site/shared";

interface SiteContextValue {
  site: SiteInfo;
  current: CurrentFestival | null;
}

const SiteContext = React.createContext<SiteContextValue>({ site: DEFAULT_SITE, current: null });

/** The site settings and current event, read once on the server for every page (spec 015). */
export function SiteProvider({
  site,
  current,
  children,
}: SiteContextValue & { children: React.ReactNode }) {
  const value = React.useMemo(() => ({ site, current }), [site, current]);
  return <SiteContext.Provider value={value}>{children}</SiteContext.Provider>;
}

export function useSite() {
  return React.useContext(SiteContext);
}
