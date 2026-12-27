"use client";

import type { MatchScorecard } from "@moc-community/api-client";
import { ChevronDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchScorerButton, StaffMatchButton } from "@/components/domain/control/staff-bar";
import { EventGoesOn, useBelow } from "@/components/domain/coverage/event-goes-on";
import { InningsCard } from "@/components/domain/events/innings-card";
import { LiveBalls, OldScore, useLiveScore } from "@/components/domain/events/live-score";
import { NotHere, useFresh } from "@/components/domain/fresh";
import { MatchAlertButton } from "@/components/domain/live/match-bell";
import { WriteNews } from "@/components/domain/news/write-news";
import { ScoreBoard, SetTable } from "@/components/domain/score-board";
import { ShareButton } from "@/components/domain/ShareButton";
import { BackLink } from "@/components/domain/way-back";
import { Link } from "@/i18n/routing";
import { tossFrom } from "@/lib/balls";
import { fetchMatchScorecard } from "@/lib/events/api";
import type { BelowAnswer } from "@/lib/events/event-below";
import { dayAndTime } from "@/lib/events/event-home";
import { keepPolling } from "@/lib/events/live-score";
import { resultLine, sideOf, wordsOf } from "@/lib/events/match-words";
import { hasStory } from "@/lib/events/news";
import { scoreTitle, versusOf } from "@/lib/events/share-card";
import { inningsFrom, type Innings } from "@/lib/innings";
import { pick, pickField } from "@/lib/pick";
import { liveView, scoreView } from "@/lib/score-view";

const UUID = /^[0-9a-f-]{36}$/;

/** Everything of a scorecard that is more than the score. */
function FullCard({ innings, names, nameOf }: { innings: Innings[]; names: readonly [string, string]; nameOf: (id: string) => string }) {
  return innings.map((inn) => <InningsCard key={inn.side} inn={inn} side={names[inn.side === "B" ? 1 : 0]} nameOf={nameOf} />);
}

/** The match itself: who, where, the score, and the ways to share it and to work on it. */
function MatchOnTop({
  slug,
  data,
  reload,
  goesOn,
  over,
  shares,
}: {
  slug: string;
  data: MatchScorecard;
  reload: () => Promise<boolean>;
  /** The event goes on below, so the full scorecard opens with a tap. */
  goesOn: boolean;
  /** The event is over: nothing is on any more, also when somebody forgot to end this match. */
  over: boolean;
  /** False for a test event: its link opens for nobody. */
  shares: boolean;
}) {
  const t = useTranslations("scorecardPublic");
  const tLive = useTranslations("scorecardPublic.livePanel");
  const tCoverage = useTranslations("coverage");
  const tRally = useTranslations("rally");
  const say = useTranslations();
  const locale = useLocale();
  const [open, setOpen] = React.useState(false);
  const { match: m, players } = data;
  const { live, old } = useLiveScore(m, reload, open || !goesOn);

  const p = (m.score_payload ?? {}) as Record<string, unknown>;
  const names = [sideOf(data, "A", locale, say), sideOf(data, "B", locale, say)] as const;
  const title = versusOf(names, say);
  const on = m.status === "IN_PROGRESS" && !over;
  const score = keepPolling(m.status) ? liveView(p, live) : scoreView(p);
  const sets = score?.kind === "sets" ? score : null;
  const rally = on ? live?.rally : null;
  const point = rally ? (rally.match_point || rally.set_point) : "";
  const line = resultLine(data, locale, say);
  const words = wordsOf(data, say);

  const nameOf = (id: string) => players[id] ?? t("unknown");
  const potmId = String(p.player_of_the_match_member_id ?? "");
  const potm = players[potmId] ?? (UUID.test(potmId) ? "" : potmId);
  // A quick score fills the toss in by itself; ball by ball a scorer recorded it.
  const toss = p.ball_setup ? tossFrom(p) : null;
  const innings = (Array.isArray(p.innings) ? (p.innings as Record<string, unknown>[]) : []).map((raw) =>
    inningsFrom(raw, raw.side === "B" ? "B" : "A", []),
  );
  const lined = innings.some((i) => i.batting.length > 0 || i.bowling.length > 0);
  const setsOver = on && sets !== null && sets.won[0] + sets.won[1] > 0;
  const full = (lined || setsOver) && (
    <div className="space-y-5">
      {setsOver && <SetTable score={sets} names={names} live />}
      {lined && <FullCard innings={innings} names={names} nameOf={nameOf} />}
    </div>
  );
  // While the card is closed only the score above is kept new, so the card can be as old as the page.
  const openCard = (now: boolean) => {
    setOpen(now);
    if (now && on) void reload();
  };
  const when = on
    ? say("eventHome.onNow")
    : m.status === "SCHEDULED"
      ? m.scheduled_at && dayAndTime(locale, m.scheduled_at)
      : m.status === "CANCELLED"
        ? say("events.matchStatus.CANCELLED")
        : !keepPolling(m.status) && tCoverage("over");

  return (
    <article className="space-y-4">
      {/* On a phone the arrow at the top does the same. */}
      <BackLink
        href={`/events/${slug}/schedule`}
        className="hidden min-h-12 items-center gap-2 rounded-[10px] border border-input bg-background px-4 font-bold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:inline-flex"
      >
        ← {t("back")}
      </BackLink>
      <header>
        <Link
          href={`/events/${slug}/activities/${m.module_slug ?? ""}`}
          className="-my-3 flex min-h-12 items-center rounded-md hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="min-w-0 break-words leading-[22px]">
            <strong className="text-primary">{pickField(locale, m, "module_name")}</strong>{" "}
            <span className="text-muted-foreground">
              {[pickField(locale, m, "category_name"), pickField(locale, m, "round_label")].filter(Boolean).join(", ")}
            </span>
          </span>
        </Link>
        <h1 className="break-words font-heading text-[26px] font-extrabold leading-8 tracking-tight lg:text-[34px] lg:leading-10">{title}</h1>
        <p className="text-muted-foreground">{[when, m.court_or_table].filter(Boolean).join(", ")}</p>
        {line && <p className="mt-1.5 break-words text-[18px] font-bold leading-6">{line}</p>}
        {words && <p className="mt-0.5 whitespace-pre-line break-words">{words}</p>}
      </header>

      {score ? (
        <div className="space-y-2.5">
          {on && live?.super_over && <p className="font-bold text-primary">{tLive("superOver")}</p>}
          {sets && !on ? <SetTable score={sets} names={names} /> : <ScoreBoard score={score} names={names} serving={rally?.serving} />}
          {(point === "A" || point === "B") && (
            <p className="font-bold text-primary">{tRally(rally?.match_point ? "matchPoint" : "setPoint", { side: names[point === "B" ? 1 : 0] })}</p>
          )}
          {on && live?.has_balls && <LiveBalls live={live} />}
        </div>
      ) : (
        !words && keepPolling(m.status) && <p>{t(on ? "liveNoPoints" : "notStarted")}</p>
      )}
      {on && old !== null && <OldScore minutes={old} />}
      {toss && <p className="text-muted-foreground">{t(`toss.${toss.decision}`, { side: names[toss.winner === "B" ? 1 : 0] })}</p>}
      {potm && <p>{t("potm", { name: potm })}</p>}

      <div className="space-y-2.5 empty:hidden print:hidden">
        {m.status === "SCHEDULED" && !over && <MatchAlertButton slug={slug} matchId={m.id} />}
        {shares && (
          <ShareButton
            title={on ? scoreTitle(names, score, say) : title}
            text={[line, pickField(locale, m, "module_name"), pick(locale, data.festival_title, data.festival_title_hi)].filter(Boolean).join(" · ")}
            path={`/events/${slug}/matches/${m.id}`}
            className="max-sm:flex max-sm:[&>button]:flex-1"
          />
        )}
        <StaffMatchButton slug={slug} matchId={m.id} status={m.status ?? ""} festivalId={m.festival_id} />
        {hasStory(m) && <WriteNews slug={slug} festivalId={m.festival_id} about={{ match: m.id }} />}
        {(m.side_a_registration_id || m.side_b_registration_id) && (
          // Where points come in, somebody scores already.
          <MatchScorerButton matchId={m.id} status={m.status ?? ""} festivalId={m.festival_id} offers={!score && !over} />
        )}
      </div>

      {full &&
        (goesOn ? (
          <details className="group border-t border-border" onToggle={(e) => openCard(e.currentTarget.open)}>
            <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 font-bold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
              {t("full")}
              <ChevronDown className="h-5 w-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" aria-hidden="true" />
            </summary>
            {full}
          </details>
        ) : (
          full
        ))}
    </article>
  );
}

/** One match, as it opens from a WhatsApp message: the score at once, and below it the event goes on (spec 075, step 2). */
export function MatchRead({ slug, matchId, first, below: answer }: { slug: string; matchId: string; first: MatchScorecard | null; below: BelowAnswer }) {
  const t = useTranslations("scorecardPublic");
  const ask = React.useCallback(() => fetchMatchScorecard(matchId), [matchId]);
  const { data, state, load } = useFresh(ask, first);
  const below = useBelow(slug, answer);
  const top = React.useMemo(() => new Set([matchId]), [matchId]);
  const here = state === "here" ? data : null;
  return (
    <EventGoesOn
      slug={slug}
      below={below}
      page={`match-${matchId}`}
      top={top}
      topRuns={here?.match.status === "IN_PROGRESS"}
      festivalId={here?.match.festival_id}
      onChanged={() => void load()}
    >
      {here ? (
        <MatchOnTop
          slug={slug}
          data={here}
          reload={load}
          goesOn={below !== null}
          over={below?.plan.phase === "after"}
          shares={below?.event.is_published !== false}
        />
      ) : (
        <NotHere state={state} gone={t("notFound")} again={() => void load()} />
      )}
    </EventGoesOn>
  );
}
