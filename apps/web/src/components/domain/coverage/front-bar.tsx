"use client";

import { ChevronRight, Images } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { STAFF_BAR } from "@/components/domain/control/staff-bar";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { countFrontPhotos } from "@/lib/events/coverage-api";
import { choosesPhotos } from "@/lib/leads";
import { cn } from "@/lib/utils";

const AGAIN_MS = 60_000;

/** How many photos nobody has looked at yet. Null for whoever may not choose, and before the first answer. */
function useNewPhotos(slug: string, asks: boolean): number | null {
  const [count, setCount] = React.useState<number | null>(null);
  React.useEffect(() => {
    if (!asks) return;
    let here = true;
    const ask = () => {
      if (document.visibilityState !== "visible") return;
      void orOffline(countFrontPhotos(slug)).then((res) => {
        if (here && res.ok && res.data) setCount(res.data.new);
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
  }, [asks, slug]);
  return count;
}

/** For admins and journalists, on the front page. Without new photos there is no bar. */
export function FrontPhotosBar({ slug, festivalId, className }: { slug: string; festivalId: string; className?: string }) {
  const t = useTranslations("coverage.choose");
  const { session, isLoading } = useAuth();
  const count = useNewPhotos(slug, !isLoading && session.authenticated && choosesPhotos(session, festivalId));
  if (!count) return null;
  return (
    <Link href={`/work/events/${slug}/front-photos`} className={cn(STAFF_BAR, className)}>
      <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1">{t("bar", { count })}</span>
      <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
    </Link>
  );
}

/** The same way in the workspace, always there for whoever may choose. */
export function FrontPhotosLink({ slug }: { slug: string }) {
  const t = useTranslations("coverage.choose");
  const count = useNewPhotos(slug, true);
  if (count === null) return null;
  return (
    <Link
      href={`/work/events/${slug}/front-photos`}
      className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
    >
      <Images className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("title")}
      {count > 0 && (
        <span className="ml-auto rounded-full bg-primary px-2.5 py-0.5 text-base font-bold tabular-nums text-primary-foreground">
          <span aria-hidden="true">{count}</span>
          <span className="sr-only">{t("bar", { count })}</span>
        </span>
      )}
    </Link>
  );
}
