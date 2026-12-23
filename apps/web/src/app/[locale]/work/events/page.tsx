"use client";

import type { FestivalList } from "@moc-community/api-client";
import { ArrowLeft, CalendarPlus, ChevronRight, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { Link } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { pickField } from "@/lib/pick";
import { manageScope } from "@/lib/roles";
import { LoadingBox } from "@/components/ui/loading-box";

/** Spec 011 Part D: the events I run; drafts open the helper at their step, others the dashboard. */
export default function WorkEventsPage() {
  const t = useTranslations("eventHelper");
  const tCleanUp = useTranslations("cleanUp");
  const locale = useLocale();
  const { session, isLoading } = useAuth();
  const [events, setEvents] = useState<FestivalList[] | null>(null);
  const scope = manageScope(session.profile?.roles);

  useEffect(() => {
    if (!session.authenticated) return;
    void fetchFestivals(true).then((res) => {
      if (!res.ok || !res.data) return; // "No events" would be wrong; the grey box says it takes long.
      const all = res.data;
      setEvents(
        all.filter((f) => !f.is_casual_bucket && !f.is_practice && (scope.all || scope.eventIds.includes(f.id))),
      );
    });
    // scope comes from the session's roles, which the session already covers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session.authenticated]);

  if (isLoading || !session.authenticated) return null;

  return (
    <div className="space-y-6">
      <Link href="/work" className="inline-flex min-h-12 items-center gap-1.5 text-sm font-semibold text-muted-foreground">
        <ArrowLeft className="h-4 w-4" />
        {t("backToWorkspace")}
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t("eventsTitle")}</h1>
          <p className="text-sm text-muted-foreground">{t("eventsSubtitle")}</p>
        </div>
        {scope.all && (
          <Link
            href="/work/events/new"
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 font-semibold text-primary-foreground"
          >
            <CalendarPlus className="h-5 w-5" />
            {t("newEvent")}
          </Link>
        )}
      </div>

      {events === null ? (
        <LoadingBox className="h-24 rounded-xl bg-muted" />
      ) : events.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
          {t("noEvents")}
        </p>
      ) : (
        <ul className="space-y-3">
          {events.map((f) => (
            <li key={f.id}>
              <Link
                href={`/work/events/${f.slug ?? ""}`}
                className="flex min-h-16 items-center justify-between gap-3 rounded-xl border border-border bg-card p-4 hover:border-primary"
              >
                <span className="min-w-0">
                  <span className="block font-semibold">
                    {f.event_type?.icon ? `${f.event_type.icon} ` : ""}
                    {pickField(locale, f, "title")}
                  </span>
                  <span className="block text-sm text-muted-foreground">
                    {f.is_published ? t("published") : t("draft")}
                    {f.start_date ? ` · ${f.start_date}` : ""}
                  </span>
                </span>
                <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" />
              </Link>
              {session.is_global_admin && (
                <Link
                  href={`/work/events/${f.slug ?? ""}/delete`}
                  aria-label={tCleanUp("eventTitle", { name: pickField(locale, f, "title") })}
                  className="inline-flex min-h-12 items-center gap-2 px-4 text-base font-semibold text-muted-foreground hover:text-destructive"
                >
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                  {tCleanUp("deleteLink")}
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
