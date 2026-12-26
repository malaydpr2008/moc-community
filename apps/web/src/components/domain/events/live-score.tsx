"use client";

import type { MatchLive, MatchPublic } from "@moc-community/api-client";
import { WifiOff } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { orOffline } from "@/lib/connection";
import { fetchMatchLive } from "@/lib/events/api";
import { LIVE_POLL_MS, isCounted, keepPolling, minutesSince, needsMatch } from "@/lib/events/live-score";

/**
 * The live score of a match (spec 031, Part D). While the match is not over and somebody looks, it asks every 12 s.
 * `reload` brings the whole match when it begins or ends, after an innings, and for every typed score; `whole`: the
 * full scorecard is on the screen and needs it each time. Without an answer the last score stays, `old` says for how
 * many minutes, and the next round tries again.
 */
export function useLiveScore(match: MatchPublic, reload: () => Promise<boolean>, whole: boolean) {
  const [live, setLive] = React.useState<MatchLive | null>(null);
  const [old, setOld] = React.useState<number | null>(null);
  const last = React.useRef<MatchLive | null>(null);
  const known = React.useRef({ match, whole });
  React.useEffect(() => {
    known.current = { match, whole };
  }, [match, whole]);
  const { id } = match;
  const runs = keepPolling(match.status);

  React.useEffect(() => {
    if (!runs) return;
    let active = true;
    let answeredAt = Date.now();
    const poll = async () => {
      if (document.visibilityState === "hidden") return;
      const { match: shown, whole: wanted } = known.current;
      const counted = isCounted(shown.score_payload);
      const res = await orOffline(fetchMatchLive(id, counted ? last.current?.version : String(shown.version)));
      if (!active) return;
      const answer = res.ok ? res.data : null;
      const asks = answer && !answer.unchanged && (!counted || wanted || needsMatch(shown.status, last.current, answer));
      const done = Boolean(answer) && (!asks || (await reload()));
      if (!active) return;
      if (done) answeredAt = Date.now();
      setOld(done ? null : minutesSince(answeredAt, Date.now()));
      if (!done || !answer || answer.unchanged) return;
      last.current = answer;
      setLive(answer);
    };
    void poll();
    const timer = setInterval(() => void poll(), LIVE_POLL_MS);
    const again = () => void poll();
    document.addEventListener("visibilitychange", again);
    window.addEventListener("online", again);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", again);
      window.removeEventListener("online", again);
    };
  }, [id, runs, reload]);

  return { live, old };
}

export function OldScore({ minutes }: { minutes: number }) {
  const t = useTranslations("scorecardPublic.livePanel");
  return (
    <p className="flex items-start gap-2 text-amber-700 dark:text-amber-300">
      <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
      {minutes > 0 ? t("lastUpdated", { minutes }) : t("cannotReach")}
    </p>
  );
}

/** Who bats and who bowls, and the over that is being bowled. */
export function LiveBalls({ live }: { live: MatchLive }) {
  const t = useTranslations("scorecardPublic.livePanel");
  const { bowler, run_rate: rate, need_runs: need, balls_left: left, target } = live;
  const over = live.this_over ?? [];
  return (
    <div className="space-y-2.5">
      {target != null && need != null && need > 0 && left != null && (
        <p className="text-[17px] font-bold">{t("need", { runs: need, balls: left, target })}</p>
      )}
      <ul className="space-y-1">
        {[live.striker, live.non_striker].map((b, i) =>
          b ? (
            <li key={i} className="flex justify-between gap-3">
              <span className="min-w-0 break-words font-semibold">
                {b.name || t("player")}
                {i === 0 ? " *" : ""}
              </span>
              <span className="shrink-0 tabular-nums">
                {b.runs} ({b.balls})
              </span>
            </li>
          ) : null,
        )}
        {bowler && (
          <li className="flex justify-between gap-3 border-t border-border pt-1">
            <span className="min-w-0 break-words">{t("bowler", { name: bowler.name || t("player") })}</span>
            <span className="shrink-0 tabular-nums">
              {bowler.wickets}/{bowler.runs} ({bowler.overs})
            </span>
          </li>
        )}
      </ul>
      {over.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-muted-foreground">{t("thisOver")}</span>
          <ol className="contents">
            {over.map((ball, i) => (
              <li key={i} className="inline-flex h-8 min-w-8 items-center justify-center rounded-full border border-border px-2 font-bold tabular-nums">
                {ball}
              </li>
            ))}
          </ol>
        </div>
      )}
      {rate != null && <p className="text-muted-foreground tabular-nums">{t("runRate", { rate: rate.toFixed(2) })}</p>}
    </div>
  );
}
