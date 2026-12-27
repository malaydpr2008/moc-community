"use client";

import * as React from "react";
import { FlaskConical } from "lucide-react";
import { useTranslations } from "next-intl";

import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { useSite, type ViewedEvent } from "@/components/domain/site-provider";
import { fetchFestivalDetail, fetchFestivalSections } from "@/lib/events/api";

/**
 * Tells the header and menus which event is on the screen. The server cannot read a draft, so for one
 * the browser asks with the visitor's own session, and every page of it says that it is a test event
 * (spec 038, FR-019).
 */
export function EventScope({
  slug,
  event,
  children,
}: {
  slug: string;
  event: ViewedEvent | null;
  children: React.ReactNode;
}) {
  const t = useTranslations("eventHome");
  const { setViewed } = useSite();
  const tMissing = useTranslations("notFound");
  const [isDraft, setIsDraft] = React.useState(false);
  const [missing, setMissing] = React.useState(false);

  React.useEffect(() => {
    setMissing(false);
    if (event) {
      setIsDraft(false);
      setViewed(event);
      return () => setViewed(null);
    }
    let active = true;
    void Promise.all([fetchFestivalDetail(slug), fetchFestivalSections(slug).catch(() => null)])
      .then(([res, sections]) => {
        if (!active) return;
        if (res.status === 404) setMissing(true);
        if (!res.ok || !res.data) return;
        setIsDraft(!res.data.is_published);
        setViewed({
          slug,
          title: res.data.title ?? "",
          title_hi: res.data.title_hi ?? "",
          sections: sections?.data ?? null,
        });
      })
      .catch(() => {});
    return () => {
      active = false;
      setViewed(null);
    };
  }, [event, slug, setViewed]);

  if (missing) {
    return (
      <div className="max-w-xl space-y-4">
        <h1 className={PAGE_TITLE}>{tMissing("title")}</h1>
        <p>{tMissing("body")}</p>
        <TextLink href="/events">{tMissing("events")}</TextLink>
      </div>
    );
  }

  return (
    <>
      {isDraft && (
        <p
          role="status"
          className="mb-10 flex items-center gap-3 rounded-xl border-2 border-dashed border-amber-600 bg-amber-50 px-4 py-3 text-base font-semibold text-amber-950 dark:bg-amber-950/40 dark:text-amber-100 print:hidden"
        >
          <FlaskConical className="h-5 w-5 shrink-0" aria-hidden="true" />
          {t("testEvent")}
        </p>
      )}
      {children}
    </>
  );
}
