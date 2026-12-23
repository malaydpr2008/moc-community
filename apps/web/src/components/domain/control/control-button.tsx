"use client";

import { SlidersHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { useWorksHere } from "@/components/domain/control/staff-bar";
import { useSite } from "@/components/domain/site-provider";
import { Link, usePathname } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { hidesControlButton } from "@/lib/control";
import { fetchControlCount } from "@/lib/events/control-api";
import { onlyScoresMatches } from "@/lib/roles";

const AGAIN_MS = 60_000;

/** Spec 046 FR-001: Control is one tap away on every page, with the number of what needs this person. */
export function ControlButton() {
  const t = useTranslations("control");
  const pathname = usePathname();
  const { session } = useAuth();
  const { current } = useSite();
  const festival = current?.festival ?? null;
  const slug = festival?.slug ?? null;
  const works = useWorksHere(festival?.id);
  const show = Boolean(works && slug) && !onlyScoresMatches(session.profile?.roles) && !hidesControlButton(pathname);
  const [count, setCount] = React.useState(0);

  React.useEffect(() => {
    if (!show || !slug) return;
    let here = true;
    const ask = () => {
      if (document.visibilityState !== "visible") return;
      void orOffline(fetchControlCount(slug)).then((res) => {
        // Without internet the last number stays: things rarely settle themselves.
        if (here && res.status !== 0) setCount(res.ok && res.data ? res.data.count : 0);
      });
    };
    ask();
    const timer = setInterval(ask, AGAIN_MS);
    document.addEventListener("visibilitychange", ask);
    return () => {
      here = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", ask);
    };
  }, [show, slug]);

  if (!show || !slug) return null;
  return (
    <Link
      href={`/work/events/${slug}/control`}
      aria-label={count ? t("openControlCount", { count }) : t("openControl")}
      className="fixed bottom-[calc(5rem+env(safe-area-inset-bottom))] right-4 z-30 flex h-14 w-14 items-center justify-center rounded-full bg-stone-900 text-white shadow-lg hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 dark:bg-stone-700 lg:bottom-6 lg:right-6 print:hidden"
    >
      <SlidersHorizontal className="h-6 w-6" aria-hidden="true" />
      {count > 0 && (
        <span
          aria-hidden="true"
          className="absolute -right-1.5 -top-1.5 flex h-7 min-w-7 items-center justify-center rounded-full border-2 border-background bg-primary px-1.5 text-base font-bold tabular-nums text-primary-foreground"
        >
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}
