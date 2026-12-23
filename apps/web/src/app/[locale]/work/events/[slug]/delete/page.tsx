"use client";

import type { FestivalList } from "@moc-community/api-client";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { CleanUpForm } from "@/components/domain/work/clean-up-form";
import { useRouter } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { deleteEvent, previewEventDelete } from "@/lib/events/clean-up-api";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

/** ADR 0011: an event with everything under it, such as a testing event; Admins only. */
export default function DeleteEventPage() {
  const slug = String(useParams<{ slug: string }>()?.slug ?? "");
  const t = useTranslations("cleanUp");
  const locale = useLocale();
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const [event, setEvent] = React.useState<FestivalList | null | undefined>(undefined);

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) {
      router.replace(`/auth/login?next=${encodeURIComponent(`/work/events/${slug}/delete`)}`);
    }
  }, [isLoading, session.authenticated, router, slug]);

  React.useEffect(() => {
    if (!session.is_global_admin) return;
    void fetchFestivals(true).then((res) => {
      if (res.ok && res.data) setEvent(res.data.find((f) => f.slug === slug) ?? null);
    });
  }, [session.is_global_admin, slug]);

  const load = React.useCallback(() => previewEventDelete(slug), [slug]);
  const run = React.useCallback((confirm: string, seen: string) => deleteEvent(slug, confirm, seen), [slug]);

  if (isLoading || !session.authenticated) return null;
  if (!session.is_global_admin) return <p>{t("adminsOnly")}</p>;
  if (event === undefined) return <LoadingBox className="h-64 rounded-xl bg-secondary" />;

  return (
    <div className="max-w-2xl space-y-6 text-base">
      <TextLink href="/work/events">{t("toEvents")}</TextLink>
      {event === null ? (
        <p>{t("notFound")}</p>
      ) : (
        <>
          <div className="space-y-1.5">
            <h1 className={PAGE_TITLE}>{t("eventTitle", { name: pickField(locale, event, "title") })}</h1>
            <p className="text-muted-foreground">{t("eventText")}</p>
          </div>
          <CleanUpForm event={event} button={t("eventButton")} load={load} run={run}>
            {event.is_published && <p className="font-semibold text-destructive">{t("isPublic")}</p>}
          </CleanUpForm>
        </>
      )}
    </div>
  );
}
