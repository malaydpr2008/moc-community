"use client";

import type { FestivalList } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { CleanUpForm } from "@/components/domain/work/clean-up-form";
import { Label } from "@/components/ui/label";
import { useRouter } from "@/i18n/routing";
import { fetchFestivals } from "@/lib/events/api";
import { type FreshStartChoice, freshStart, previewFreshStart } from "@/lib/events/clean-up-api";
import { pickField } from "@/lib/pick";

/** ADR 0011: everything goes except one event, its games, and the accounts; Admins only. */
export default function FreshStartPage() {
  const t = useTranslations("cleanUp");
  const locale = useLocale();
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const [events, setEvents] = React.useState<FestivalList[] | null>(null);
  const [choice, setChoice] = React.useState<FreshStartChoice>({ keep: "", games: false, accounts: false });

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace("/auth/login?next=/work/settings/fresh-start");
  }, [isLoading, session.authenticated, router]);

  React.useEffect(() => {
    if (!session.is_global_admin) return;
    void fetchFestivals(true).then((res) => {
      const found = (res.ok && res.data ? res.data : []).filter((f) => !f.is_casual_bucket && !f.is_practice);
      setEvents(found);
      const main = found.find((f) => f.is_current) ?? found.find((f) => f.is_published) ?? found[0];
      if (main?.slug) setChoice((c) => ({ ...c, keep: main.slug ?? "" }));
    });
  }, [session.is_global_admin]);

  const load = React.useCallback(() => previewFreshStart(choice), [choice]);
  const run = React.useCallback(
    (confirm: string, seen: string) => freshStart(choice, confirm, seen),
    [choice],
  );

  if (isLoading || !session.authenticated) return null;
  if (!session.is_global_admin) return <p>{t("adminsOnly")}</p>;
  if (!events) return <div className="h-64 animate-pulse rounded-xl bg-secondary" />;
  const kept = events.find((f) => f.slug === choice.keep);

  const tick = (key: "games" | "accounts") => (
    <label className="flex min-h-12 cursor-pointer items-start gap-3 py-2">
      <input
        type="checkbox"
        checked={choice[key]}
        onChange={(e) => setChoice({ ...choice, [key]: e.target.checked })}
        className="mt-0.5 h-6 w-6 shrink-0 accent-primary"
      />
      <span>
        <span className="block font-semibold">{t(`also.${key}`)}</span>
        <span className="block text-muted-foreground">{t(`also.${key}Hint`)}</span>
      </span>
    </label>
  );

  return (
    <div className="max-w-2xl space-y-6 text-base">
      <TextLink href="/work">{t("back")}</TextLink>
      <div className="space-y-1.5">
        <h1 className={PAGE_TITLE}>{t("freshTitle")}</h1>
        <p className="text-muted-foreground">{t("freshText")}</p>
      </div>
      {!kept ? (
        <p>{t("noEvent")}</p>
      ) : (
        <CleanUpForm event={kept} button={t("freshButton")} load={load} run={run}>
          <section className="space-y-3">
            <div className="space-y-2">
              <Label htmlFor="keep-event">{t("keepEvent")}</Label>
              <select
                id="keep-event"
                value={choice.keep}
                onChange={(e) => setChoice({ ...choice, keep: e.target.value })}
                className="min-h-12 w-full rounded-lg border border-input bg-background px-3"
              >
                {events.map((f) => (
                  <option key={f.id} value={f.slug ?? ""}>
                    {pickField(locale, f, "title")}
                  </option>
                ))}
              </select>
              <p className="text-muted-foreground">{t("whatStays")}</p>
            </div>
            {tick("games")}
            {tick("accounts")}
          </section>
        </CleanUpForm>
      )}
    </div>
  );
}
