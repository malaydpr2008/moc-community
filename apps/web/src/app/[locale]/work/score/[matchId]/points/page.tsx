"use client";

import { ArrowLeft, Check, CheckCircle2, CloudOff, Lock, RotateCcw, ShieldAlert } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { ScoredByMe } from "@/components/domain/scored-by-me";
import { useScoreNeeds } from "@/components/domain/score-needs";
import { useSync } from "@/components/domain/sync-provider";
import { useBackOnline } from "@/hooks/use-back-online";
import { Link } from "@/i18n/routing";
import { ballId, ballsLeftOut } from "@/lib/balls";
import { sideName } from "@/lib/draw";
import { leadsEvent } from "@/lib/leads";
import { fetchMatchDetail, releaseMatchScoring, takeMatchScoring } from "@/lib/events/api";
import { NOT_REACHED, SIGN_IN_AGAIN } from "@/lib/direct-save";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { dismissRejectedMutation, enqueueMatchBallsMutation, pullBriefly } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { rallyFrom, replayRally, rulesFrom, type RallyPoint, type RallySetup, type Side } from "@/lib/rally";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const other = (s: Side): Side => (s === "A" ? "B" : "A");
const SIDES: Side[] = ["A", "B"];
/** Two points are never this close together: a second tap this soon is a slip of the finger. */
const DOUBLE_TAP_MS = 600;
/** The server frees a hold after 30 minutes; a match can be longer. */
const HOLD_AGAIN_MS = 10 * 60_000;

type Hold = { state: "checking" | "mine" | "offline" } | { state: "other"; holder: string };
type Status = "IN_PROGRESS" | "COMPLETED" | "WALKOVER";
type Change = {
  score_payload: Record<string, unknown>;
  status: Status;
  winner_side: Side | "";
  is_draw: boolean;
};

const small =
  "inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary disabled:opacity-40";
const primary =
  "inline-flex min-h-14 w-full items-center justify-center gap-2 rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground disabled:opacity-40";

/**
 * Spec 032 Release C: score a game played in sets point by point; phone first, works offline.
 * A tap is saved on the phone at once and sent in the background, so a slow network never
 * swallows the next point.
 */
export default function PointByPointPage() {
  const t = useTranslations("rally");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const tFinal = useTranslations("finalScore");
  const needs = useScoreNeeds();
  const locale = useLocale();
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const { session, isLoading } = useAuth();
  const { syncNow, refreshLocalState } = useSync();

  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [hold, setHold] = useState<Hold>({ state: "checking" });
  const [waiting, setWaiting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [askWalkover, setAskWalkover] = useState(false);
  const [refused, setRefused] = useState<Change | null>(null);
  // Points that did not reach the site: they stay here to be saved again, never by themselves.
  const [unsaved, setUnsaved] = useState<Change | null>(null);
  const [finishedAt, setFinishedAt] = useState<string | null>(null);

  // The match as it is after the last tap: the next tap builds on it, not on what was drawn.
  const latest = useRef<LocalMatchRecord | null>(null);
  const lastTap = useRef(0);
  const saves = useRef<Promise<void>>(Promise.resolve());
  const sending = useRef(false);
  const unsent = useRef(false);
  const override = useRef(false);

  const show = useCallback((m: LocalMatchRecord | null) => {
    latest.current = m;
    setMatch(m);
  }, []);

  const mySaves = useCallback(
    async (...statuses: string[]) =>
      (await localDb.sync_outbox.where("entity_id").equals(matchId).toArray()).filter(
        (i) => i.entity_type === "Match" && statuses.includes(i.status),
      ),
    [matchId],
  );

  const load = useCallback(async () => {
    const before = latest.current;
    let m = await localDb.matches.get(matchId);
    if (navigator.onLine) {
      if ((await mySaves("QUEUED", "RETRYING")).length === 0) {
        const res = await fetchMatchDetail(matchId).catch(() => null);
        if (res?.ok && res.data) m = res.data as unknown as LocalMatchRecord;
      }
      if (!m) {
        // The match itself comes first: a new phone may need long for everything else.
        await pullBriefly();
        m = await localDb.matches.get(matchId);
      }
    }
    // A point tapped while this was loading must stay on the screen.
    if (latest.current === before && !unsent.current && (m || !before)) {
      if (m && (await mySaves("QUEUED", "RETRYING")).length === 0) await localDb.matches.put(m).catch(() => {});
      if (latest.current === before) show(m ?? null);
    }
    setLoaded(true);
  }, [matchId, mySaves, show]);

  useEffect(() => {
    if (!isLoading && session.authenticated && matchId) void load();
  }, [isLoading, session.authenticated, matchId, load]);

  // One Scorer at a time: hold the match while this screen is open.
  const take = useCallback(
    async (takeOver: boolean) => {
      if (!navigator.onLine) return setHold({ state: "offline" });
      const res = await takeMatchScoring(matchId, takeOver).catch(() => null);
      if (!res?.ok || !res.data) return setHold({ state: "offline" });
      setHold(res.data.ok ? { state: "mine" } : { state: "other", holder: res.data.holder_name });
      if (takeOver && res.data.ok) await load();
    },
    [matchId, load],
  );
  const haveMatch = match !== null;
  useEffect(() => {
    if (!haveMatch) return;
    void take(false);
    const timer = window.setInterval(() => void take(false), HOLD_AGAIN_MS);
    return () => {
      window.clearInterval(timer);
      if (navigator.onLine) void releaseMatchScoring(matchId).catch(() => null);
    };
  }, [haveMatch, matchId, take]);

  /** What the server refused goes back on the screen as the server has it, with the reason. */
  const handleRefusals = async () => {
    const rejected = await mySaves("REJECTED");
    if (rejected.length === 0) return;
    const last = rejected[rejected.length - 1];
    const code = (last.error_message ?? "").trim();
    for (const item of rejected) await dismissRejectedMutation(item.mutation_id).catch(() => {});
    show((await localDb.matches.get(matchId)) ?? latest.current);
    await refreshLocalState();
    if (code === "activity_not_live_confirm_override") {
      setRefused(last.payload as unknown as Change);
      return;
    }
    if (code === NOT_REACHED || code === SIGN_IN_AGAIN) {
      setUnsaved(last.payload as unknown as Change);
      return;
    }
    if (code === "scoring_taken_over") await take(false);
    setProblem(
      code === "activity_not_live"
        ? tLive("activityNotLive")
        : /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
          ? tReq(`syncErrorCode.${code}`)
          : t("refused"),
    );
    await load();
  };

  /** Send what waits, one round at a time; a tap during a round starts another one. */
  const send = async () => {
    if (sending.current) return;
    sending.current = true;
    try {
      for (let round = 0; unsent.current || round < 2; round += 1) {
        unsent.current = false;
        await saves.current; // the last tap is on the phone before it is sent
        await syncNow().catch(() => null);
        if ((await mySaves("QUEUED")).length === 0) break;
      }
      await saves.current;
      setWaiting((await mySaves("QUEUED", "RETRYING")).length > 0);
      await handleRefusals();
    } finally {
      sending.current = false;
    }
    if (unsent.current) void send();
  };

  useBackOnline(async () => {
    if (!session.authenticated) return;
    await send();
    if (haveMatch) await take(false);
    await load();
  });

  if (isLoading || !session.authenticated) return null;
  if (!loaded) return <LoadingBox className="mx-auto h-96 max-w-xl rounded-xl bg-secondary" />;
  if (!match) return <p className="rounded-xl border border-border bg-card p-5 text-base">{t("notFound")}</p>;

  const payload = (match.score_payload ?? {}) as Record<string, unknown>;
  const { points, setup } = rallyFrom(payload);
  const rules = rulesFrom(match.module_template_config as Record<string, unknown> | null);
  const result = replayRally(points, setup ?? { ...rules, serves: [] });
  const live = result.live;
  const label = (s: Side) => sideName(s === "A" ? match.side_a_name : match.side_b_name, locale);
  const finished = match.status === "COMPLETED" || match.status === "WALKOVER";
  // Typed set scores without points: starting here would replace them.
  const typedSets = !setup && Array.isArray(payload.sets) && payload.sets.length > 0;
  const leftOut = ballsLeftOut(payload);
  const blocked = finished || leftOut || hold.state === "other" || unsaved !== null;
  const setStart = setup !== null && !live.match_over && live.a === 0 && live.b === 0;
  const deciding = setup !== null && setup.best_of > 1 && live.set === setup.best_of;

  const save = (change: Change) => {
    const now = latest.current;
    if (!now) return;
    show({ ...now, ...change } as LocalMatchRecord);
    setProblem(null);
    setWaiting(true);
    unsent.current = true;
    const body = override.current ? { ...change, override_not_live: true } : change;
    saves.current = saves.current
      .then(async () => {
        const stored = (await localDb.matches.get(matchId)) ?? now;
        await enqueueMatchBallsMutation({
          entityId: matchId,
          shown: now,
          payload: body,
          localRecord: { ...stored, ...change } as LocalMatchRecord,
          summary: `${now.module_name || "Match"}: ${now.side_a_name} vs ${now.side_b_name} (${t("title")})`,
        });
        await refreshLocalState();
      })
      .catch(() => setProblem(t("notSaved")));
    void saves.current.then(send);
  };

  const saveRally = (nextPoints: RallyPoint[], nextSetup: RallySetup, status: Status = "IN_PROGRESS", walkoverTo?: Side) => {
    const out = replayRally(nextPoints, nextSetup);
    save({
      score_payload: { points: nextPoints, rally_setup: nextSetup, ...out },
      status,
      winner_side: walkoverTo ?? out.live.winner,
      is_draw: !walkoverTo && out.live.match_over && !out.live.winner,
    });
  };

  /** The points after the last tap, even when the screen has not been drawn again yet. */
  const current = () => rallyFrom(latest.current?.score_payload as Record<string, unknown> | null);

  const point = (side: Side) => {
    const at = Date.now();
    const c = current();
    if (blocked || !c.setup || at - lastTap.current < DOUBLE_TAP_MS) return;
    if (replayRally(c.points, c.setup).live.match_over) return;
    lastTap.current = at;
    if ("vibrate" in navigator) navigator.vibrate?.(30);
    saveRally([...c.points, { id: ballId(), side }], c.setup);
  };

  const undo = () => {
    const c = current();
    if (blocked || !c.setup || c.points.length === 0) return;
    lastTap.current = 0;
    saveRally(c.points.slice(0, -1), c.setup);
  };

  const serveFirst = (side: Side) => {
    const c = current();
    if (blocked) return;
    const base = c.setup ?? { ...rules, serves: [] };
    const serves = Array.from({ length: live.set }, (_, i) => base.serves[i] ?? "");
    serves[live.set - 1] = side;
    saveRally(c.points, { ...base, serves });
  };

  const walkover = (side: Side) => {
    const c = current();
    setAskWalkover(false);
    setFinishedAt(new Date().toISOString());
    saveRally(c.points, c.setup ?? { ...rules, serves: [] }, "WALKOVER", side);
  };

  const doneSets = result.sets.slice(0, result.sets_won_a + result.sets_won_b);
  const lastDone = doneSets[doneSets.length - 1];

  return (
    <div className="mx-auto max-w-xl space-y-4 pb-10">
      <Link
        href={`/work/score/${match.id}`}
        className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("back")}
      </Link>
      <div>
        <p className="text-sm font-semibold text-primary">
          {pickField(locale, match, "module_name")} · {pickField(locale, match, "round_label")}
          {match.court_or_table ? ` · ${match.court_or_table}` : ""}
        </p>
        <h1 className="font-heading text-2xl font-bold">
          {label("A")} vs {label("B")}
        </h1>
      </div>

      {leftOut && (
        <p className="rounded-xl border border-amber-300 bg-amber-50/70 p-4 text-base font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          {t("pointsNotOnPhone")}
        </p>
      )}
      {hold.state === "other" && (
        <div role="alert" className="space-y-2 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base dark:bg-amber-950/40">
          <p className="flex items-center gap-2 font-semibold">
            <Lock className="h-5 w-5 shrink-0" />
            {t("heldBy", { name: hold.holder })}
          </p>
          <button type="button" className={small} onClick={() => void take(true)}>
            {t("takeOver")}
          </button>
        </div>
      )}
      {problem && (
        <p role="alert" className="flex items-start gap-2 rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
          {problem}
        </p>
      )}

      {unsaved && (
        <div role="alert" className="space-y-3 rounded-xl border-2 border-destructive bg-card p-4 text-base">
          <p className="font-semibold">{t("unsaved")}</p>
          <button
            type="button"
            className={primary}
            onClick={() => {
              const { score_payload, status, winner_side, is_draw } = unsaved;
              setUnsaved(null);
              save({ score_payload, status, winner_side, is_draw });
            }}
          >
            {t("saveAgain")}
          </button>
          <button type="button" className={cn(small, "w-full")} onClick={() => setUnsaved(null)}>
            {t("leaveOut")}
          </button>
        </div>
      )}

      {!setup && !finished && (
        <section className="space-y-3 rounded-xl border-2 border-primary/40 bg-card p-4">
          <h2 className="text-lg font-bold">{t("whoServes")}</h2>
          <p className="text-base text-muted-foreground">
            {t("rules", { sets: rules.best_of, points: rules.points, last: rules.last_points })}
          </p>
          {typedSets && <p className="text-base font-semibold">{t("typedSets", { summary: String(payload.summary ?? "") })}</p>}
          <div className="grid gap-2">
            {SIDES.map((s) => (
              <button key={s} type="button" className={small} disabled={blocked} onClick={() => serveFirst(s)}>
                {label(s)}
              </button>
            ))}
          </div>
        </section>
      )}

      {setup && (
        <>
          <section className="space-y-2" aria-live="polite">
            <p className="flex flex-wrap items-center justify-between gap-2 text-base font-semibold">
              <span>{t("setOf", { n: live.set, total: setup.best_of })}</span>
              <span className="text-muted-foreground">{t("playTo", { points: live.target })}</span>
            </p>
            <p className="text-center text-lg font-bold tabular-nums">
              {t("setsWon", { a: result.sets_won_a, b: result.sets_won_b })}
              {doneSets.length > 0 && (
                <span className="font-normal text-muted-foreground"> ({doneSets.map((s) => `${s.a}–${s.b}`).join(", ")})</span>
              )}
            </p>
            {live.set_point && !live.match_over && (
              <p className="rounded-lg bg-primary/10 px-3 py-2 text-center text-base font-bold text-primary">
                {live.match_point.length === 1
                  ? t("matchPoint", { side: label(live.match_point as Side) })
                  : live.set_point.length === 1
                    ? t("setPoint", { side: label(live.set_point as Side) })
                    : t("nextPointWins")}
              </p>
            )}
          </section>

          {setStart && !finished && (live.set > 1 || points.length === 0) && (
            <section className="space-y-2 rounded-xl border-2 border-primary/40 bg-primary/5 p-4 text-base">
              {lastDone && (
                <p className="font-bold">
                  {t("setDone", { n: live.set - 1, side: label(lastDone.a > lastDone.b ? "A" : "B"), a: lastDone.a, b: lastDone.b })}
                </p>
              )}
              <p>
                {deciding ? `${t("newToss")} ` : ""}
                {live.serving && t("servesFirst", { side: label(live.serving) })}
              </p>
              {live.serving && (
                <button type="button" className={small} disabled={blocked} onClick={() => serveFirst(other(live.serving as Side))}>
                  {t("servesInstead", { side: label(other(live.serving)) })}
                </button>
              )}
            </section>
          )}

          <div className="grid grid-cols-2 gap-3">
            {SIDES.map((s) => (
              <button
                key={s}
                type="button"
                disabled={blocked || live.match_over}
                aria-label={t("pointTo", { side: label(s), score: s === "A" ? live.a : live.b })}
                onClick={() => point(s)}
                className={cn(
                  "flex min-h-52 touch-manipulation select-none flex-col items-center justify-between gap-2 rounded-2xl border-4 bg-card p-3 text-center active:bg-primary/10 disabled:opacity-60",
                  live.serving === s ? "border-primary" : "border-border",
                )}
              >
                <span className="line-clamp-2 w-full break-words text-lg font-bold">{label(s)}</span>
                <span className="font-heading text-7xl font-extrabold tabular-nums">{s === "A" ? live.a : live.b}</span>
                <span className={cn("min-h-7 rounded-full px-3 text-base font-bold", live.serving === s && "bg-primary text-primary-foreground")}>
                  {live.serving === s ? t("serving") : ""}
                </span>
              </button>
            ))}
          </div>
          {!finished && !live.match_over && <p className="text-center text-base text-muted-foreground">{t("tapHint")}</p>}

          {live.match_over && !finished && (
            <p className="text-center text-xl font-bold">
              {live.winner ? t("won", { side: label(live.winner), summary: result.summary }) : t("drawn", { summary: result.summary })}
            </p>
          )}
          {!finished && (
            <div className="space-y-2">
              <button
                type="button"
                className={cn(primary, !live.match_over && "bg-secondary text-muted-foreground disabled:opacity-100")}
                disabled={blocked || !live.match_over}
                aria-describedby={live.match_over ? undefined : "finish-needs"}
                onClick={() => {
                  setFinishedAt(new Date().toISOString());
                  saveRally(points, setup, "COMPLETED");
                }}
              >
                <Check className="h-5 w-5" strokeWidth={3} aria-hidden="true" />
                {t("finish")}
              </button>
              {!live.match_over && (
                <p id="finish-needs" className="rounded-xl bg-secondary p-3 text-base">
                  {tFinal("whenWon")} {needs(setup)}
                </p>
              )}
            </div>
          )}
          {!finished && (
            <button type="button" className={cn(small, "w-full")} disabled={blocked || points.length === 0} onClick={undo}>
              <RotateCcw className="h-5 w-5" />
              {t("undo")}
            </button>
          )}
        </>
      )}

      {finished && (
        <p className="rounded-xl bg-muted p-4 text-base font-semibold">
          {match.status === "WALKOVER" && match.winner_side
            ? t("walkoverWon", { side: label(match.winner_side as Side) })
            : t("finished", { summary: String(payload.summary ?? "") })}
        </p>
      )}
      {finished && <ScoredByMe at={finishedAt} match={match} />}

      {(setup || waiting) && (
        <p role="status" className="flex items-center gap-2 text-base text-muted-foreground">
          {waiting ? <CloudOff className="h-5 w-5 shrink-0" /> : <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />}
          {waiting ? t("waiting") : t("sent")}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-border pt-4">
        {!finished && (
          <button
            type="button"
            className="min-h-12 text-left text-base font-semibold text-primary underline underline-offset-4 disabled:opacity-40"
            disabled={blocked}
            onClick={() => setAskWalkover(true)}
          >
            {t("walkover")}
          </button>
        )}
        {(!finished || leadsEvent(session, match.festival_id)) && (
          <Link href={`/work/score/${match.id}`} className={small}>
            {t("typeSets")}
          </Link>
        )}
      </div>

      {(askWalkover || refused) && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center" role="dialog" aria-modal="true" aria-label={askWalkover ? t("walkover") : tLive("overrideConfirmTitle")}>
          <div className="w-full max-w-md space-y-3 rounded-xl bg-background p-5 shadow-xl">
            {askWalkover ? (
              <>
                <p className="text-lg font-bold">{t("walkoverAsk")}</p>
                {SIDES.map((s) => (
                  <button key={s} type="button" className={cn(small, "w-full")} onClick={() => walkover(s)}>
                    {t("walkoverTo", { side: label(s) })}
                  </button>
                ))}
              </>
            ) : (
              <>
                <p className="text-base font-semibold">{tLive("overrideConfirmBody")}</p>
                <button
                  type="button"
                  className={primary}
                  onClick={() => {
                    const change = refused;
                    setRefused(null);
                    override.current = true;
                    if (change) {
                      const { score_payload, status, winner_side, is_draw } = change;
                      save({ score_payload, status, winner_side, is_draw });
                    }
                  }}
                >
                  {tLive("overrideConfirmAction")}
                </button>
              </>
            )}
            <button
              type="button"
              className={cn(small, "w-full")}
              onClick={() => {
                setAskWalkover(false);
                setRefused(null);
              }}
            >
              {t("cancel")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
