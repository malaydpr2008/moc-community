"use client";

import type { MatchByCode, WhichMatch } from "@moc-community/api-client";
import { Check, Pencil } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { GoogleMark } from "@/components/domain/google-mark";
import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { NOTHING_BOX, PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Link, useRouter } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { sideName } from "@/lib/draw";
import { askByCode, askForMatch, fetchByCode } from "@/lib/events/control-api";
import { timeInWords } from "@/lib/events/event-home";
import { stageHref } from "@/lib/events/stage";
import { missingFields, signInHref, welcomePath } from "@/lib/join";
import { askAgainIn, askKey, codePath, wantedBefore } from "@/lib/match-code";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const MAIN = "bg-primary text-primary-foreground hover:bg-primary-strong";

function tab(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

type Problem = "offline" | "failed" | "notFound" | "declined";

/** After the scan: sign in once, ask with one tap, and wait here until the admin allows it. */
export function MatchCodePage({ itemId, inSheet = false }: { itemId: string; inSheet?: boolean }) {
  const t = useTranslations("matchCode");
  const tv = useTranslations("volunteer");
  const locale = useLocale();
  const router = useRouter();
  const { session, isLoading, refreshSession } = useAuth();
  const [data, setData] = React.useState<MatchByCode | null>(null);
  const [problem, setProblem] = React.useState<Problem | null>(null);
  const [busy, setBusy] = React.useState(false);

  const profile = session.authenticated ? session.profile : null;
  const personId = profile?.id;
  const noName = profile ? missingFields(profile).includes("name") : false;
  const here = codePath(locale, itemId);

  const read = React.useCallback((res: Awaited<ReturnType<typeof fetchByCode>>) => {
    if (res.ok && res.data) {
      setData(res.data);
      setProblem(null);
      return;
    }
    setProblem(
      res.status === 0
        ? "offline"
        : res.status === 404
          ? "notFound"
          : res.errorBody?.code === "already_answered"
            ? "declined"
            : "failed",
    );
  }, []);

  const load = React.useCallback(async () => read(await orOffline(fetchByCode(itemId))), [itemId, read]);

  const ask = React.useCallback(
    async (instead = false) => {
      setBusy(true);
      read(await orOffline(askByCode(itemId, instead)));
      setBusy(false);
    },
    [itemId, read],
  );

  React.useEffect(() => {
    if (isLoading) return;
    const wanted = wantedBefore(tab()?.getItem(askKey(itemId)) ?? null, Date.now());
    if (personId && !noName && wanted) {
      tab()?.removeItem(askKey(itemId));
      void ask();
    } else void load();
  }, [isLoading, personId, noName, itemId, ask, load]);

  const state = data?.state ?? "";
  const live = data?.live ?? false;
  const again = askAgainIn(state, live);
  React.useEffect(() => {
    if (!again) return;
    const now = () => {
      if (document.visibilityState === "visible") void load();
    };
    const timer = setInterval(now, again);
    document.addEventListener("visibilitychange", now);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", now);
    };
  }, [again, load]);

  // The new right must be known on this phone before the points open.
  const yours = state === "YOURS";
  const points = yours && live && data?.is_match === true;
  React.useEffect(() => {
    if (!yours) return;
    void refreshSession().then(() => {
      if (points) router.replace(`/work/score/${itemId}`);
    });
  }, [yours, points, refreshSession, router, itemId]);

  const keep = () => tab()?.setItem(askKey(itemId), String(Date.now()));
  const want = () => {
    if (!noName) return void ask();
    keep();
    window.location.assign(welcomePath(here, locale));
  };
  const takeBack = async () => {
    if (!data) return;
    setBusy(true);
    const res = await orOffline(askForMatch(data.event, itemId, false));
    if (res.ok) await load();
    else setProblem(res.status === 0 ? "offline" : "failed");
    setBusy(false);
  };

  const nameOf = (m: MatchByCode | WhichMatch) =>
    m.side_a || m.side_b
      ? tv("scoring.versus", { a: sideName(m.side_a, locale), b: sideName(m.side_b, locale) })
      : [pickField(locale, m, "game"), "place" in m ? pickField(locale, m, "place") : pickField(locale, m, "group")].filter(Boolean).join(" · ");
  const what = data ? nameOf(data) : "";
  const other = data?.other ?? null;

  return (
    <div className="mx-auto max-w-xl space-y-5">
      <header className="space-y-2">
        {!inSheet && <h1 className={PAGE_TITLE}>{t("title")}</h1>}
        {data && (
          <div className="rounded-xl border border-border bg-card p-4">
            <strong className="block break-words font-heading text-[22px] leading-7">{what}</strong>
            <span className="text-muted-foreground">
              {[
                data.is_match ? pickField(locale, data, "game") : "",
                data.is_match ? pickField(locale, data, "place") : "",
                live ? tv("scoring.live") : data.planned_at ? timeInWords(locale, data.planned_at) : "",
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
            {data.practice && <span className="mt-1 block font-semibold">{t("practice")}</span>}
          </div>
        )}
      </header>

      {problem && (
        <div role="alert" className={cn(PROBLEM, "space-y-2")}>
          <p>{t(`problem.${problem}`)}</p>
          {(problem === "offline" || problem === "failed") && (
            <button type="button" onClick={() => void load()} className={cn(BUTTON, LINE, "w-full")}>
              {tv("tryAgain")}
            </button>
          )}
        </div>
      )}
      {(!data || isLoading) && !problem && <LoadingBox className="h-56 rounded-xl bg-secondary" />}

      <div aria-live="polite" className="space-y-4">
        {state === "OVER" && <p className={NOTHING_BOX}>{t("over")}</p>}
        {state === "TAKEN" && <p className={NOTHING_BOX}>{t("taken")}</p>}

        {state === "FREE" && !isLoading && !profile && (
          <section className="space-y-3">
            <p className="text-[17px]">{t("signIn")}</p>
            <a href={signInHref("google", welcomePath(here, locale), locale)} onClick={keep} className={cn(BUTTON, MAIN, "w-full gap-3")}>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white">
                <GoogleMark className="h-5 w-5" />
              </span>
              {tv("google")}
            </a>
            <a
              href={signInHref("email", welcomePath(here, locale), locale)}
              onClick={keep}
              className="flex min-h-12 items-center justify-center rounded-lg font-semibold underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {tv("email")}
            </a>
          </section>
        )}

        {/* One match at a time: change the request, or finish the match first. */}
        {state === "FREE" && profile && other && problem !== "declined" && (
          <section className="space-y-3 rounded-[14px] border-2 border-foreground bg-card p-4">
            <h2 className="font-heading text-xl font-bold leading-7">{t(other.scores ? "youScore" : "youAsked")}</h2>
            {other.item && (
              <p className="break-words rounded-lg bg-secondary p-3">
                <strong className="block text-[17px] leading-6">{nameOf(other.item)}</strong>
                <span className="text-muted-foreground">
                  {[
                    other.item.side_a || other.item.side_b ? pickField(locale, other.item, "game") : "",
                    other.item.side_a || other.item.side_b ? pickField(locale, other.item, "group") : "",
                    other.item.planned_at ? timeInWords(locale, other.item.planned_at) : "",
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </p>
            )}
            <p>{t(other.scores ? "finishFirst" : "oneAtATime")}</p>
            {other.scores ? (
              <Link href={`/score/${other.id}`} className={cn(BUTTON, MAIN, "w-full")}>
                {tv("scoring.open")}
              </Link>
            ) : (
              <>
                <button type="button" disabled={busy} onClick={() => void ask(true)} className={cn(BUTTON, MAIN, "w-full")}>
                  {t("instead")}
                </button>
                <Link href={`/score/${other.id}`} className={cn(BUTTON, LINE, "w-full")}>
                  {t("keepOther")}
                </Link>
              </>
            )}
          </section>
        )}

        {state === "FREE" && profile && !other && problem !== "declined" && (
          <section className="space-y-3">
            <button type="button" disabled={busy} onClick={want} className={cn(BUTTON, MAIN, "min-h-15 w-full text-lg")}>
              <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
              {t("want")}
            </button>
            <p className="text-muted-foreground">{t("then")}</p>
          </section>
        )}

        {state === "ASKED" && (
          <section className="space-y-3 rounded-[14px] border-2 border-foreground bg-card p-4">
            <h2 className="font-heading text-xl font-bold leading-7">{t("waiting")}</h2>
            <p>{t("showAdmin")}</p>
            <p className="break-words rounded-lg bg-secondary p-3 text-xl font-bold">
              {profile ? pickField(locale, profile, "full_name") : ""}
            </p>
            <p className="text-muted-foreground">{t("keepOpen")}</p>
            <button type="button" disabled={busy} onClick={() => void takeBack()} className={cn(BUTTON, LINE, "w-full")}>
              {t("notAfterAll")}
            </button>
          </section>
        )}

        {yours && data && (
          <section className="space-y-3 rounded-[14px] border-2 border-emerald-700 bg-card p-4">
            <h2 className="flex items-center gap-2 font-heading text-xl font-bold leading-7">
              <Check className="h-6 w-6 shrink-0 text-emerald-700 dark:text-emerald-300" strokeWidth={3} aria-hidden="true" />
              {t("yours")}
            </h2>
            <p>{t(points ? "opening" : data.is_match ? "opensAlone" : data.is_stage ? "stage" : "race")}</p>
            <Link
              href={points ? `/work/score/${itemId}` : data.is_stage ? stageHref(data.event, itemId) : `/work/events/${data.event}/control`}
              className={cn(BUTTON, MAIN, "w-full")}
            >
              {tv("scoring.open")}
            </Link>
          </section>
        )}
        {yours && data && !points && <AlertsCard slug={data.event} purpose={t("alerts")} />}
      </div>
    </div>
  );
}
