"use client";

import { Bell } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { AccessPanel } from "@/components/domain/alerts/access-panel";
import { AlertLines } from "@/components/domain/alerts/alert-lines";
import type { MyAlertsState } from "@/components/domain/alerts/use-my-alerts";
import { useAuth } from "@/components/domain/auth-provider";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { useSite } from "@/components/domain/site-provider";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Link, usePathname } from "@/i18n/routing";
import { isJournalist } from "@/lib/leads";
import { onlyScoresMatches, worksInControl } from "@/lib/roles";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** The bell on every page: what concerns this member, and for the site admin the rights of people. */
export function BellButton({ alerts }: { alerts: MyAlertsState }) {
  const t = useTranslations("alerts");
  const { session } = useAuth();
  const { current } = useSite();
  const pathname = usePathname();
  const [open, setOpen] = React.useState(false);
  const [tab, setTab] = React.useState<"alerts" | "access">("alerts");
  const { items, offline, count, load, markSeen } = alerts;
  const festival = current?.festival ?? null;
  const slug = festival?.slug ?? "";
  const isOwner = Boolean(session.is_global_admin && slug);
  const roles = session.profile?.roles ?? [];
  const writes = Boolean(festival) && isJournalist(session, festival?.id ?? "");
  // Not twice: "3 things need you" leads there too.
  const works = !items?.some((i) => i.kind === "NEEDS") && !onlyScoresMatches(roles) && Boolean(festival && worksInControl(roles, Boolean(session.is_global_admin), festival.id));

  React.useEffect(() => setOpen(false), [pathname]);
  // Lines that come while the panel is open are seen too.
  React.useEffect(() => {
    if (open && tab === "alerts") markSeen();
  }, [open, tab, markSeen]);

  if (!session.authenticated) return null;
  const close = () => setOpen(false);

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setOpen(true);
          void load();
        }}
        aria-label={count ? t("openCount", { count }) : t("open")}
        className="relative inline-flex h-12 w-12 items-center justify-center rounded-lg hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <Bell className="h-6 w-6" aria-hidden="true" />
        {count > 0 && (
          <span
            aria-hidden="true"
            className="absolute right-0 top-0 flex h-6 min-w-6 items-center justify-center rounded-full border-2 border-background bg-primary px-1 text-sm font-bold tabular-nums text-primary-foreground"
          >
            {count > 9 ? "9+" : count}
          </span>
        )}
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent className="gap-4 overflow-y-auto p-4 pb-[calc(1rem+env(safe-area-inset-bottom))] text-base sm:p-6">
          <SheetHeader className="min-h-12 justify-center">
            <SheetTitle className="font-heading text-xl">{t("title")}</SheetTitle>
            <SheetDescription className="sr-only">{t("about")}</SheetDescription>
          </SheetHeader>
          {isOwner && (
            <div role="group" aria-label={t("title")} className="grid grid-cols-2 gap-2">
              {(["alerts", "access"] as const).map((name) => (
                <button
                  key={name}
                  type="button"
                  aria-pressed={tab === name}
                  onClick={() => setTab(name)}
                  className={cn(BUTTON, "px-2", tab === name ? "border border-foreground bg-foreground text-background" : LINE)}
                >
                  {t(`tab.${name}`)}
                </button>
              ))}
            </div>
          )}
          {isOwner && tab === "access" ? (
            <AccessPanel slug={slug} />
          ) : (
            <>
              {offline && <p className={PROBLEM}>{t("offline")}</p>}
              {!items && !offline && <LoadingBox className="h-40 rounded-xl bg-secondary" />}
              {items && items.length > 0 && <AlertLines items={items} onGo={close} onAsked={load} />}
              {items && items.length === 0 && <p className="rounded-xl bg-secondary p-4">{t("nothing")}</p>}
              {slug && (works || writes) && (
                <div className="grid gap-2">
                  {works && (
                    <Link href={`/work/events/${slug}/control`} onClick={close} className={cn(BUTTON, LINE)}>
                      {t("openControl")}
                    </Link>
                  )}
                  {writes && (
                    <Link href={`/work/events/${slug}/news/new`} onClick={close} className={cn(BUTTON, LINE)}>
                      {t("writeNews")}
                    </Link>
                  )}
                </div>
              )}
              {slug && <AlertsCard slug={slug} purpose={t("phone")} />}
            </>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}
