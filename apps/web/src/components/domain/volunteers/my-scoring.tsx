"use client";

import type { MatchToScore, MyScoring } from "@moc-community/api-client";
import { Check, Pencil } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { SECTION_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { askForMatch, fetchMyScoring, giveUpMatch } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { stageHref } from "@/lib/events/stage";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const CARD = "space-y-3 rounded-xl border border-border bg-card p-3.5";
const FEW = 5;
const PROBLEMS = ["asked_other", "scores_other", "already_given", "already_done", "not_a_scorer"];

/** For a volunteer who scores: my matches, and matches that still need somebody (spec 055, stories 2 and 5). */
export function MyScoringBox({ slug }: { slug: string }) {
  const t = useTranslations("volunteer.scoring");
  const locale = useLocale();
  const [data, setData] = React.useState<MyScoring | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [all, setAll] = React.useState(false);

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchMyScoring(slug));
    if (res.ok && res.data) setData(res.data);
    else if (res.status === 0) setProblem((old) => old ?? "offline");
  }, [slug]);

  React.useEffect(() => {
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    const timer = setInterval(again, 30_000);
    document.addEventListener("visibilitychange", again);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
    };
  }, [load]);

  const save = async (send: ReturnType<typeof askForMatch>) => {
    setBusy(true);
    const res = await orOffline(send);
    setBusy(false);
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
      return;
    }
    const code = String(res.errorBody?.code ?? "");
    setProblem(res.status === 0 ? "offline" : PROBLEMS.includes(code) ? code : "failed");
    if (res.status !== 0) void load();
  };

  const what = (m: MatchToScore) =>
    m.side_a || m.side_b
      ? t("versus", { a: sideName(m.side_a, locale), b: sideName(m.side_b, locale) })
      : [pickField(locale, m, "game"), pickField(locale, m, "place")].filter(Boolean).join(" · ");
  const about = (m: MatchToScore) => (
    <p>
      <span className="block break-words text-muted-foreground">
        {m.kind === "MATCH" && [pickField(locale, m, "game"), pickField(locale, m, "place")].filter(Boolean).join(" · ")}
      </span>
      <strong className="block break-words text-[17px] leading-6">{what(m)}</strong>
      <span className="font-semibold">{m.live ? t("live") : m.planned_at ? timeInWords(locale, m.planned_at) : t("noTime")}</span>
    </p>
  );

  const problemBox = problem && (
    <p role="alert" className={PROBLEM}>
      {t(`problem.${problem}`)}
    </p>
  );
  if (!data) return problemBox || <LoadingBox className="h-24 rounded-xl bg-secondary" />;
  if (!data.approved && data.mine.length === 0) return null;
  // Matches are found on the schedule. Here stands only what this person asked for.
  const found = data.practice && data.may_ask ? data.free : data.free.filter((m) => m.asked_by_me);
  const free = all ? found : found.slice(0, FEW);

  return (
    <>
      {data.mine.length > 0 && (
        <section className="space-y-3">
          <h2 className={SECTION_TITLE}>{t("mine", { count: data.mine.length })}</h2>
          <ul className="space-y-3">
            {data.mine.map((m) => (
              <li key={m.id} className={cn(CARD, "border-2 border-emerald-700")}>
                {about(m)}
                <Link
                  href={m.kind === "PROGRAMME" ? stageHref(slug, m.id) : `/work/events/${slug}/control`}
                  aria-label={`${t("open")}: ${what(m)}`}
                  className={cn(BUTTON, "w-full bg-primary text-primary-foreground hover:bg-primary-strong")}
                >
                  <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
                  {t("open")}
                </Link>
                <button
                  type="button"
                  disabled={busy}
                  aria-label={`${t("cannot")}: ${what(m)}`}
                  onClick={() => {
                    if (window.confirm(t("confirmCannot"))) void save(giveUpMatch(slug, m.id));
                  }}
                  className={cn(BUTTON, LINE, "w-full")}
                >
                  {t("cannot")}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {problemBox}
      {data.approved && (
        <section className="space-y-3">
          <h2 className={SECTION_TITLE}>{t("free")}</h2>
          {data.somebody_else && <p className="rounded-xl bg-secondary p-3.5">{t("somebodyElse")}</p>}
          <p className="text-muted-foreground">{t(data.mine.length ? "firstFinish" : !data.may_ask ? "oneAsked" : data.free.length ? "freeHint" : "noneFree")}</p>
          {!data.practice && data.may_ask && data.free.length > 0 && (
            <Link href={`/events/${slug}/schedule?scorer=free`} className={cn(BUTTON, "w-full bg-primary text-primary-foreground hover:bg-primary-strong")}>
              {t("find", { count: data.free.length })}
            </Link>
          )}
          <ul className="space-y-3">
            {free.map((m) => (
              <li key={m.id} className={CARD}>
                {about(m)}
                {m.asked_by_me ? (
                  <div className="flex items-center gap-2.5 rounded-lg bg-emerald-50 p-2.5 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100">
                    <Check className="h-5 w-5 shrink-0" strokeWidth={3} aria-hidden="true" />
                    <span className="min-w-0 flex-1 font-semibold">{t("asked")}</span>
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`${t("takeBack")}: ${what(m)}`}
                      onClick={() => void save(askForMatch(slug, m.id, false))}
                      className={cn(BUTTON, LINE, "min-h-12 shrink-0 text-base text-foreground")}
                    >
                      {t("takeBack")}
                    </button>
                  </div>
                ) : (
                  <>
                    {m.asked_by_others && <p className="text-muted-foreground">{t("othersAsked")}</p>}
                    <button
                      type="button"
                      disabled={busy}
                      aria-label={`${t("iCan")}: ${what(m)}`}
                      onClick={() => void save(askForMatch(slug, m.id, true))}
                      className={cn(BUTTON, LINE, "w-full")}
                    >
                      {t("iCan")}
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
          {found.length > FEW && !all && (
            <button type="button" onClick={() => setAll(true)} className={cn(BUTTON, LINE, "w-full")}>
              {t("more", { count: found.length - FEW })}
            </button>
          )}
        </section>
      )}
    </>
  );
}
