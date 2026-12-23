"use client";

import type { VolunteerRecord } from "@moc-community/api-client";
import { ChevronDown, Download } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { NOTHING_BOX, PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { COMMUNITY_TIME_ZONE } from "@/lib/events/dates";
import { fetchVolunteerRecord, VOLUNTEER_RECORD_SHEET } from "@/lib/events/volunteer-record-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

/** What each volunteer did (spec 055, story 4). Only site admins get it from the server. */
export default function VolunteerRecordPage() {
  const t = useTranslations("volunteerRecord");
  const locale = useLocale();
  const router = useRouter();
  const { session, isLoading } = useAuth();
  const [people, setPeople] = React.useState<VolunteerRecord[] | null>(null);
  const [problem, setProblem] = React.useState<"offline" | "failed" | null>(null);
  const admin = session.is_global_admin;

  React.useEffect(() => {
    if (!isLoading && !session.authenticated) router.replace("/auth/login?next=/work/settings/volunteer-record");
  }, [isLoading, session.authenticated, router]);

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchVolunteerRecord());
    if (res.ok && res.data) {
      setPeople(res.data);
      setProblem(null);
    } else setProblem(res.status === 0 ? "offline" : "failed");
  }, []);
  React.useEffect(() => {
    if (admin) void load();
  }, [admin, load]);

  if (isLoading || !session.authenticated) return <LoadingBox className="h-64 rounded-xl bg-secondary" />;

  const when = new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone: COMMUNITY_TIME_ZONE,
  });
  const did = (p: VolunteerRecord) =>
    [
      p.scored ? t("scored", { count: p.scored }) : "",
      p.live ? t("live", { count: p.live }) : "",
      p.started ? t("started", { count: p.started }) : "",
      p.performances ? t("performances", { count: p.performances }) : "",
      p.news ? t("news", { count: p.news }) : "",
      p.taken_over ? t("takenOver", { count: p.taken_over }) : "",
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <div className="mx-auto max-w-3xl space-y-5 pb-10">
      <header className="space-y-1.5">
        <h1 className={PAGE_TITLE}>{t("title")}</h1>
        <p className="text-[17px]">{t("lead")}</p>
      </header>
      {!admin && <p className={NOTHING_BOX}>{t("denied")}</p>}
      {problem && (
        <p role="alert" className={PROBLEM}>
          {t(`problem.${problem}`)}{" "}
          <button type="button" onClick={() => void load()} className="min-h-12 font-bold underline">
            {t("tryAgain")}
          </button>
        </p>
      )}
      {admin && !people && !problem && <LoadingBox className="h-64 rounded-xl bg-secondary" />}
      {people?.length === 0 && <p className={NOTHING_BOX}>{t("empty")}</p>}
      {people && people.length > 0 && (
        <>
          <a href={VOLUNTEER_RECORD_SHEET} className={cn(BUTTON, LINE, "w-full sm:w-auto")}>
            <Download className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("sheet")}
          </a>
          <ul className="space-y-3">
            {people.map((p) => (
              <li key={p.id}>
                <details className="group rounded-[14px] border border-border bg-card">
                  <summary className="flex min-h-16 cursor-pointer list-none items-center gap-3 p-3.5 [&::-webkit-details-marker]:hidden">
                    <span className="min-w-0 flex-1 break-words">
                      <strong className="block text-lg leading-6">{pickField(locale, p, "name")}</strong>
                      <span className="block text-muted-foreground">{pickField(locale, p, "village_unit")}</span>
                      <span className="block">{did(p)}</span>
                      <span className="block text-muted-foreground">{t("lastAt", { when: when.format(new Date(p.last_at)) })}</span>
                    </span>
                    <span className="shrink-0 text-center">
                      <strong className="block font-heading text-2xl leading-7 tabular-nums">{p.points}</strong>
                      <span className="block text-muted-foreground">{t("points", { count: p.points })}</span>
                    </span>
                    <ChevronDown className="h-5 w-5 shrink-0 transition-transform group-open:rotate-180" aria-hidden="true" />
                  </summary>
                  <ul className="divide-y divide-border border-t border-border px-3.5">
                    {p.lines.map((line) => (
                      <li key={line.id} className="flex items-start gap-3 py-3">
                        <span className="min-w-0 flex-1 break-words">
                          <strong className="block">{t(`work.${line.work}`)}</strong>
                          <span className="block">{[pickField(locale, line, "game_name"), line.what].filter(Boolean).join(": ")}</span>
                          <span className="block text-muted-foreground">
                            {[pickField(locale, line, "event_name"), when.format(new Date(line.done_at)), line.undone ? t("undone") : ""]
                              .filter(Boolean)
                              .join(" · ")}
                          </span>
                        </span>
                        <span className={cn("shrink-0 font-bold tabular-nums", line.undone && "text-muted-foreground line-through")}>{line.points}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground">{t("how")}</p>
        </>
      )}
      <TextLink href="/work">{t("back")}</TextLink>
    </div>
  );
}
