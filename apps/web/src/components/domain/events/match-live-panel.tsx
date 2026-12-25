"use client";

import type { MatchLive } from "@moc-community/api-client";
import { Radio, WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useRouter } from "@/i18n/routing";
import { RallyLiveCard } from "@/components/domain/events/rally-live-card";
import { ScoreBoard, SetTable } from "@/components/domain/score-board";
import { fetchMatchDetail, fetchMatchLive } from "@/lib/events/api";
import { LIVE_POLL_MS, keepPolling, minutesSince } from "@/lib/events/live-score";
import { scoreView } from "@/lib/score-view";

/**
 * Spec 031 Part D (T018): the live score on the public match page. Asks every 12 s while the
 * match is live and the page is visible; when the server can't be reached it keeps the last
 * score and says how old it is; when the match ends it reloads the page for the full card.
 */
export function MatchLivePanel({
  matchId,
  status,
  sideLabel,
  payload,
}: {
  matchId: string;
  status: string;
  sideLabel: { A: string; B: string };
  /** The score as the page was made with it; newer ones are asked for here. */
  payload: unknown;
}) {
  const t = useTranslations("scorecardPublic.livePanel");
  const tPage = useTranslations("scorecardPublic");
  const router = useRouter();
  const [live, setLive] = useState<MatchLive | null>(null);
  const [lastOk, setLastOk] = useState<number | null>(null);
  const [typed, setTyped] = useState<unknown>(payload);
  const [failed, setFailed] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const versionRef = useRef<string | undefined>(undefined);
  const inningsRef = useRef<number | undefined>(undefined);
  const doneRef = useRef(!keepPolling(status, false));

  useEffect(() => {
    if (doneRef.current) return;
    let active = true;

    async function poll() {
      if (doneRef.current) return;
      if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
      const res = await fetchMatchLive(matchId, versionRef.current).catch(() => null);
      if (!active) return;
      setNow(Date.now());
      if (!res || !res.ok || !res.data) {
        setFailed(true);
        return;
      }
      if (!res.data.unchanged && !res.data.rally && !res.data.has_balls) {
        // Typed sets and points stand only in the match itself.
        const match = await fetchMatchDetail(matchId).catch(() => null);
        if (!active) return;
        if (!match?.ok || !match.data) {
          setFailed(true);
          return;
        }
        setTyped(match.data.score_payload);
      }
      setFailed(false);
      setLastOk(Date.now());
      if (res.data.unchanged) return;
      versionRef.current = res.data.version;
      setLive(res.data);
      const innings = res.data.rally?.set ?? res.data.innings ?? 0;
      const ended = !keepPolling(res.data.status, res.data.match_over);
      // A new innings or the end: reload the server-made scorecard below.
      if (ended || (inningsRef.current !== undefined && innings !== inningsRef.current)) router.refresh();
      inningsRef.current = innings;
      if (ended) doneRef.current = true;
    }

    void poll();
    const id = window.setInterval(() => void poll(), LIVE_POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void poll();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      window.clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [matchId, router]);

  const old = lastOk === null ? 0 : minutesSince(lastOk, now);
  const late = failed && (
    <p className="flex items-center gap-2 text-base text-amber-700 dark:text-amber-300">
      <WifiOff className="h-4 w-4 shrink-0" aria-hidden />
      {old > 0 ? t("lastUpdated", { minutes: old }) : t("cannotReach")}
    </p>
  );
  const box = "space-y-3 rounded-xl border-2 border-red-500/70 bg-card p-4";

  if (live?.rally && !doneRef.current) {
    return (
      <section aria-label={t("title")} className={box}>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-base font-bold text-white">
          <Radio className="h-4 w-4 animate-pulse" aria-hidden />
          {t("live")}
        </span>
        <RallyLiveCard rally={live.rally} sideLabel={sideLabel} />
        {late}
      </section>
    );
  }

  const score = live?.has_balls || live?.rally ? null : scoreView(typed);
  if (score && !doneRef.current) {
    const names = [sideLabel.A, sideLabel.B] as const;
    return (
      <section aria-label={t("title")} className={box}>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-base font-bold text-white">
          <Radio className="h-4 w-4 animate-pulse" aria-hidden />
          {t("live")}
        </span>
        {score.kind === "sets" ? <SetTable score={score} names={names} live /> : <ScoreBoard score={score} names={names} />}
        {late}
      </section>
    );
  }

  if (!live || !live.has_balls || !live.innings) {
    if (!failed && status === "IN_PROGRESS" && !live?.rally) return <p className="rounded-xl bg-secondary p-5 text-base">{tPage("liveNoPoints")}</p>;
    return failed ? (
      <p className="flex items-center gap-2 rounded-xl border border-amber-500/60 bg-amber-50 p-3 text-base dark:bg-amber-950/30">
        <WifiOff className="h-5 w-5 shrink-0" aria-hidden />
        {t("cannotReach")}
      </p>
    ) : null;
  }

  const side = live.batting_side === "B" ? "B" : "A";
  return (
    <section aria-label={t("title")} className={box}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-base font-bold text-white">
          <Radio className="h-4 w-4 animate-pulse" aria-hidden />
          {live.super_over ? t("superOver") : t("live")}
        </span>
        {live.run_rate != null && (
          <span className="text-base text-muted-foreground tabular-nums">{t("runRate", { rate: live.run_rate.toFixed(2) })}</span>
        )}
      </div>
      <p className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-lg font-bold">{sideLabel[side]}</span>
        <span className="font-heading text-3xl font-extrabold tabular-nums">
          {live.runs}/{live.wickets} <span className="text-base font-semibold">({t("overs", { overs: live.overs ?? "0.0" })})</span>
        </span>
      </p>
      {live.target != null && live.need_runs != null && live.need_runs > 0 && live.balls_left != null && (
        <p className="text-base font-semibold text-red-700 dark:text-red-300">
          {t("need", { runs: live.need_runs, balls: live.balls_left, target: live.target })}
        </p>
      )}
      <ul className="space-y-1 text-base">
        {[live.striker, live.non_striker].map((b, i) =>
          b ? (
            <li key={i} className="flex justify-between gap-3">
              <span className="min-w-0 truncate font-semibold">
                {b.name || t("player")}
                {i === 0 ? " *" : ""}
              </span>
              <span className="shrink-0 tabular-nums">
                {b.runs} ({b.balls})
              </span>
            </li>
          ) : null,
        )}
        {live.bowler && (
          <li className="flex justify-between gap-3 border-t border-border pt-1">
            <span className="min-w-0 truncate">{t("bowler", { name: live.bowler.name || t("player") })}</span>
            <span className="shrink-0 tabular-nums">
              {live.bowler.wickets}/{live.bowler.runs} ({live.bowler.overs})
            </span>
          </li>
        )}
      </ul>
      {(live.this_over?.length ?? 0) > 0 && (
        <div className="space-y-1">
          <p className="text-base font-semibold text-muted-foreground">{t("thisOver")}</p>
          <ol className="flex flex-wrap gap-1.5">
            {live.this_over!.map((ball, i) => (
              <li
                key={i}
                className="inline-flex h-9 min-w-12 items-center justify-center rounded-full border border-border px-2 text-base font-bold tabular-nums"
              >
                {ball}
              </li>
            ))}
          </ol>
        </div>
      )}
      {late}
    </section>
  );
}
