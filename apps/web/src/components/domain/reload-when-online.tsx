"use client";

import { useBackOnline } from "@/hooks/use-back-online";

/** On the "you are offline" page only: it stands in for the page that was asked for, so load that
 * page once the internet is back. */
export function ReloadWhenOnline() {
  useBackOnline(() => window.location.reload());
  return null;
}
