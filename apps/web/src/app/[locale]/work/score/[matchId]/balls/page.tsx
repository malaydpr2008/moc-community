"use client";

import { ArrowLeft, ArrowLeftRight, CloudOff, Lock, RotateCcw, ShieldAlert } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { ScoredByMe } from "@/components/domain/scored-by-me";
import { BallList } from "@/components/domain/scoring/ball-list";
import { ScoreHead } from "@/components/domain/scoring/score-head";
import { useSync } from "@/components/domain/sync-provider";
import { useBackOnline } from "@/hooks/use-back-online";
import { useUntilPicked } from "@/hooks/use-until-picked";
import { Link } from "@/i18n/routing";
import {
  asksWhoFaces,
  ballId,
  ballsLeftOut,
  ballsFrom,
  firstAfterToss,
  nextBatters,
  oversText,
  replay,
  stepBack,
  tossFrom,
  waysOut,
  type Ball,
  type BallHow,
  type BallSetup,
  type Card,
  type Extra,
  type Side,
  type Toss,
} from "@/lib/balls";
import { NOT_REACHED, SIGN_IN_AGAIN } from "@/lib/direct-save";
import { cannotEndLevel, sideName } from "@/lib/draw";
import { releaseMatchScoring, takeMatchScoring } from "@/lib/events/api";
import { decisionFrom, deriveResult, num } from "@/lib/innings";
import {
  localDb,
  type LocalLineupRecord,
  type LocalMatchRecord,
  type LocalRegistrationRecord,
} from "@/lib/offline/db";
import {
  dismissRejectedMutation,
  enqueueMatchBallsMutation,
  localRegistration,
  NEWEST_MS,
  newestMatch,
  pullBriefly,
} from "@/lib/offline/sync-client";
import { leadsEvent } from "@/lib/leads";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const other = (s: Side): Side => (s === "A" ? "B" : "A");
const RUNS = [0, 1, 2, 3, 4, 6, 5];
/** The server frees a hold after 30 minutes without a ball, and a break can be longer. */
const HOLD_AGAIN_MS = 10 * 60_000;
type Hold = { state: "checking" | "mine" | "offline" | "notLive" } | { state: "other"; holder: string };
type Crease = { striker?: string; non_striker?: string; bowler?: string };
type WicketDraft = { how: BallHow; out: string; fielder: string; runs: number };
type Change = { balls: Ball[]; setup: BallSetup; finish: boolean; override?: boolean };

const big =
  "inline-flex min-h-14 items-center justify-center rounded-xl border-2 text-xl font-bold tabular-nums disabled:opacity-40";
const pick =
  "flex min-h-12 w-full items-center justify-between gap-2 rounded-lg border border-border px-3 text-left text-base font-semibold hover:border-primary";
const small =
  "inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border border-border px-3 text-base font-semibold hover:border-primary disabled:opacity-40";

/**
 * Spec 031 Part B: score a "Cricket innings" match ball by ball, phone first. The score, who plays and
 * the buttons for the runs fit on the first screen of a small phone; what is rarely needed comes below.
 */
export default function BallByBallPage() {
  const t = useTranslations("balls");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const locale = useLocale();
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const { session, isLoading } = useAuth();
  const [finishedAt, setFinishedAt] = useState<string | null>(null);
  const { syncNow, sendSave, refreshLocalState, lastSyncedAt } = useSync();

  const [match, setMatch] = useState<LocalMatchRecord | null>(null);
  const [regs, setRegs] = useState<Record<Side, LocalRegistrationRecord | undefined>>({ A: undefined, B: undefined });
  const [lineups, setLineups] = useState<Record<Side, LocalLineupRecord | undefined>>({ A: undefined, B: undefined });
  const [loaded, setLoaded] = useState(false);
  const [hold, setHold] = useState<Hold>({ state: "checking" });
  const [first, setFirst] = useState<Side | null>(null);
  /** The toss is asked again, although a first ball was saved and taken back. */
  const [newToss, setNewToss] = useState(false);
  // The toss, asked before the first ball: its winner, then what they chose; or it isn't known.
  const [tossWinner, setTossWinner] = useState<Side | null>(null);
  const [tossUnknown, setTossUnknown] = useState(false);
  const [toss, setToss] = useState<Toss | null>(null);
  const [crease, setCrease] = useState<Crease>({});
  const [extra, setExtra] = useState<Extra>("");
  const [wicket, setWicket] = useState<WicketDraft | null>(null);
  const [retiring, setRetiring] = useState(false);
  const [confirm, setConfirm] = useState<"end" | "finish" | "superOver" | "override" | null>(null);
  const [overridePayload, setOverridePayload] = useState<Change | null>(null);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // What did not reach the site stays here to be saved again, never by itself.
  const [unsaved, setUnsaved] = useState<Change | null>(null);
  /** The run out after which the Scorer has said who faces the next ball. */
  const [faced, setFaced] = useState("");

  // What is on screen now, for a refresh that must not undo a ball saved while it was loading.
  const shown = useRef<LocalMatchRecord | null>(null);
  const busy = useRef(false);
  useEffect(() => {
    shown.current = match;
  }, [match]);

  const readPlayers = useCallback(async (m: LocalMatchRecord) => {
    const [a, b, rows] = await Promise.all([
      m.side_a_registration_id ? localRegistration(m.side_a_registration_id) : undefined,
      m.side_b_registration_id ? localRegistration(m.side_b_registration_id) : undefined,
      localDb.lineups.where("match_id").equals(m.id).toArray(),
    ]);
    setRegs({ A: a, B: b });
    setLineups({ A: rows.find((r) => r.side === "A"), B: rows.find((r) => r.side === "B") });
  }, []);
  // A substitute or a late player may come from another phone while the match goes on.
  useEffect(() => {
    if (lastSyncedAt && shown.current) void readPlayers(shown.current);
  }, [lastSyncedAt, readPlayers]);

  /** `players` false: only the match itself, at once. */
  const load = useCallback(async (players = true) => {
    const before = shown.current;
    let m = await localDb.matches.get(matchId);
    if (navigator.onLine) {
      // Who plays is often picked or changed on another phone, so the newest state comes first.
      if (players || !m) await pullBriefly(m ? NEWEST_MS : undefined);
      m = (await newestMatch(matchId)) ?? (await localDb.matches.get(matchId));
    }
    const meanwhile = () => before !== null && (busy.current || shown.current !== before);
    if (meanwhile() || (before && !m)) return;
    // The players first: a match without them looks as if they were missing.
    if (m) await readPlayers(m);
    if (meanwhile()) return;
    setMatch(m ?? null);
    setLoaded(true);
  }, [matchId, readPlayers]);

  useEffect(() => {
    if (!isLoading && session.authenticated && matchId) void load();
  }, [isLoading, session.authenticated, matchId, load]);

  // On a new phone the match can be here before its players.
  const noPlayers = match !== null && !regs.A && !regs.B;
  const noLineup = !lineups.A?.players.length || !lineups.B?.players.length;
  useUntilPicked(noPlayers || (match !== null && match.status !== "COMPLETED" && noLineup), () => void load());
  const playersOnTheWay = noPlayers && !lastSyncedAt && Boolean(match?.side_a_registration_id);

  // One Scorer at a time (spec 018 FR-006): hold the match while this screen is open.
  const take = useCallback(
    async (takeOver: boolean) => {
      if (!navigator.onLine) return setHold({ state: "offline" });
      const res = await takeMatchScoring(matchId, takeOver).catch(() => null);
      // An event admin is asked at the first save whether to go on although the game is not live.
      if (res?.status === 409) {
        return setHold({ state: res.errorBody?.code === "activity_not_live" ? "notLive" : "checking" });
      }
      if (!res?.ok || !res.data) return setHold({ state: "offline" });
      setHold(res.data.ok ? { state: "mine" } : { state: "other", holder: res.data.holder_name });
      if (takeOver && res.data.ok) await load(false); // The balls that the other Scorer saved.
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

  // The internet is back: send what waits, hold the match again, and show balls another Scorer
  // may have saved meanwhile. What the Scorer has picked for the next ball stays.
  useBackOnline(async () => {
    if (!session.authenticated) return;
    await syncNow().catch(() => null);
    if (haveMatch) await take(false);
    await load(false);
  });

  const names = useMemo(() => {
    const map = new Map<string, string>();
    for (const s of ["A", "B"] as Side[]) {
      for (const m of regs[s]?.team_members ?? []) if (m.member_id) map.set(m.member_id, m.display_name);
    }
    return map;
  }, [regs]);
  const nameOf = (id: string) => names.get(id) ?? t("unknownPlayer");

  if (isLoading || !session.authenticated) return null;
  if (!loaded) return <LoadingBox className="mx-auto h-96 max-w-xl rounded-xl bg-secondary" />;
  if (!match) return <p className="rounded-xl border border-border bg-card p-5 text-base">{t("notFound")}</p>;

  const config = (match.module_template_config ?? {}) as Record<string, unknown>;
  const payload = (match.score_payload ?? {}) as Record<string, unknown>;
  const { balls, setup: savedSetup } = ballsFrom(payload);
  const overLimit = num(payload.reduced_overs) || num(config.overs_per_side) || 10;
  const players = num(config.players_per_team) || 11;
  const xi = { A: lineups.A?.players ?? [], B: lineups.B?.players ?? [] };
  const allOut = {
    A: Math.max(1, (xi.A.length || players) - 1),
    B: Math.max(1, (xi.B.length || players) - 1),
  };
  // Before the first ball a wrong toss can still be put right, also after that ball was taken back.
  const tossOpen = balls.length === 0 && (!savedSetup || newToss);
  const setup: BallSetup = tossOpen ? { first: first ?? "A", closed: [] } : (savedSetup ?? { first: "A", closed: [] });
  const typedTarget = num(payload.target) || null;
  const out = replay(balls, setup, { overLimit, allOut, target: typedTarget });
  const live = out.live;
  const batting = live.batting_side;
  const fielding = other(batting);
  const inSuperOver = live.innings >= 3;
  const cards = inSuperOver ? out.super_over : out.innings;
  const card: Card | undefined = cards.find((c) => c.side === batting);
  const decision = decisionFrom(payload);
  const started = balls.some((b) => b.inn === live.innings && b.kind === "ball");
  const sideLabel = (s: Side) => sideName(s === "A" ? match.side_a_name : match.side_b_name, locale);
  const finished = match.status === "COMPLETED";
  const shownToss = toss ?? (savedSetup && !tossOpen ? tossFrom(payload) : null);
  const resetToss = () => {
    setNewToss(true);
    setFirst(null);
    setToss(null);
    setTossWinner(null);
    setTossUnknown(false);
    setCrease({});
  };

  const striker = crease.striker ?? (started ? live.striker : "");
  const nonStriker = crease.non_striker ?? (started ? live.non_striker : "");
  const bowler = crease.bowler ?? (started ? live.bowler : "");
  const atCrease = [striker, nonStriker].filter(Boolean);
  const canBatNext = nextBatters(xi[batting], card, atCrease);
  const lastOverBowler = (() => {
    const inn = balls.filter((b) => b.inn === live.innings && b.kind === "ball");
    if (!started || live.bowler || inn.length === 0) return "";
    return inn[inn.length - 1].bowler;
  })();

  const batLine = (id: string) => card?.batting.find((b) => b.member_id === id);
  const bowlLine = (id: string) => (card && cards.length ? card.bowling.find((b) => b.member_id === id) : undefined);

  const result = deriveResult(
    out.innings.map((c) => ({ side: c.side, runs: c.runs, wickets: c.wickets, overs: c.overs })),
    {
      allOut,
      target: typedTarget,
      noResult: false,
      completed: live.match_over || finished,
      superOver: out.super_over,
      decision,
    },
  );
  const resultText = () => {
    switch (result.kind) {
      case "tie":
        return out.super_over.length === 2 && live.match_over ? t("result.superOverTied") : t("result.tie");
      case "super_over":
        return t("result.superOver", { side: sideLabel(result.winner) });
      case "decided":
        return t(`result.decided.${result.by}`, { side: sideLabel(result.winner) });
      case "wickets":
        return t("result.byWickets", { side: sideLabel(result.winner), count: result.by });
      case "runs":
        return t("result.byRuns", { side: sideLabel(result.winner), count: result.by });
      default:
        return "";
    }
  };

  const persist = async (change: Change) => {
    if (busy.current) return; // A second tap before the first one is saved.
    busy.current = true;
    setSaving(true);
    setProblem(null);
    setUnsaved(null);
    const { balls: nextBalls, setup: nextSetup, finish } = change;
    const prev = match;
    try {
      const after = replay(nextBalls, nextSetup, { overLimit, allOut, target: typedTarget });
      const res = deriveResult(
        after.innings.map((c) => ({ side: c.side, runs: c.runs, wickets: c.wickets, overs: c.overs })),
        {
          allOut,
          target: typedTarget,
          noResult: false,
          completed: finish || after.live.match_over,
          superOver: after.super_over,
          decision,
        },
      );
      // Keeps an Organizer's decision (decided_by ...) as it is: only an Organizer changes it.
      const score_payload = {
        ...payload,
        mode: "FULL",
        balls: nextBalls,
        ball_setup: nextSetup,
        innings: after.innings,
        super_over: after.super_over,
        live: after.live,
        result_text: "",
        ...(toss ? { toss_winner: toss.winner, toss_decision: toss.decision } : {}),
        // An old quick score may hold a toss nobody chose: the Scorer says it isn't known.
        ...(tossUnknown ? { toss_winner: "", toss_decision: "" } : {}),
      };
      const fields: Record<string, unknown> = {
        score_payload,
        status: finish ? "COMPLETED" : "IN_PROGRESS",
        winner_side: "winner" in res ? res.winner : "",
        is_draw: res.kind === "tie",
        ...(change.override ? { override_not_live: true } : {}),
      };
      const updated = { ...prev, ...fields } as LocalMatchRecord;
      const item = await enqueueMatchBallsMutation({
        entityId: prev.id,
        shown: prev,
        payload: fields,
        localRecord: updated,
        summary: `${prev.module_name || "Match"}: ${prev.side_a_name} vs ${prev.side_b_name} (${t("title")})`,
      });
      setMatch(updated);
      setCrease({});
      setExtra("");
      await sendSave(item.mutation_id).catch(() => null);
      const after2 = await localDb.sync_outbox.get(item.mutation_id);
      if (after2) {
        const code = after2.status === "REJECTED" ? (after2.error_message ?? "").trim() : NOT_REACHED;
        await dismissRejectedMutation(item.mutation_id).catch(() => {});
        const back = (await localDb.matches.get(prev.id)) ?? prev;
        setMatch(back);
        setFinishedAt(null);
        await refreshLocalState();
        if (code === "activity_not_live_confirm_override") {
          setOverridePayload(change);
          setConfirm("override");
          return;
        }
        if (code === NOT_REACHED || code === SIGN_IN_AGAIN) {
          setUnsaved(change);
          return;
        }
        if (code === "scoring_taken_over") void take(false);
        setProblem(
          code === "activity_not_live"
            ? tLive("activityNotLive")
            : /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
              ? tReq(`syncErrorCode.${code}`)
              : t("refused"),
        );
        return;
      }
      const fresh = await localDb.matches.get(prev.id);
      if (fresh) setMatch(fresh);
    } finally {
      busy.current = false;
      setSaving(false);
    }
  };

  const leftOut = ballsLeftOut(payload);
  /** Nothing can be saved now, whatever it is. */
  const locked = saving || hold.state === "other" || leftOut || unsaved !== null;
  const runOut = asksWhoFaces(balls, live);
  const askFaces = Boolean(striker && nonStriker && runOut) && faced !== runOut;
  const ready = Boolean(striker && nonStriker && bowler) && striker !== nonStriker && !askFaces;
  const blocked = locked || finished || live.complete || !ready;
  const back = stepBack(balls, setup);
  const needsWinner = cannotEndLevel(match) && live.match_over && result.kind === "tie";

  const record = (runs: number, w?: WicketDraft) => {
    if (blocked) return;
    // A run out without a run is no bye, whatever was tapped before.
    const ext = runs === 0 && (extra === "bye" || extra === "leg_bye") ? "" : extra;
    const ball: Ball = {
      id: ballId(),
      inn: live.innings,
      kind: "ball",
      striker,
      non_striker: nonStriker,
      bowler,
      runs: ext === "wide" || ext === "bye" || ext === "leg_bye" ? 0 : runs,
      extra: ext,
      extra_runs: ext === "wide" || ext === "bye" || ext === "leg_bye" ? runs : 0,
      out: w?.out ?? "",
      how: w?.how ?? "",
      fielder: w?.fielder ?? "",
    };
    setWicket(null);
    void persist({ balls: [...balls, ball], setup, finish: false });
  };

  const retire = (who: string, how: "retired_hurt" | "retired_out") => {
    setRetiring(false);
    const ball: Ball = {
      id: ballId(),
      inn: live.innings,
      kind: "retire",
      striker,
      non_striker: nonStriker,
      bowler: "",
      runs: 0,
      extra: "",
      extra_runs: 0,
      out: who,
      how,
      fielder: "",
    };
    void persist({ balls: [...balls, ball], setup, finish: false });
  };

  const undo = () => {
    if (!back || locked || finished) return;
    setWicket(null);
    setRetiring(false);
    void persist({ balls: back.balls, setup: back.setup, finish: false });
  };

  const endInnings = () => {
    setConfirm(null);
    void persist({ balls, setup: { ...setup, closed: [...new Set([...setup.closed, live.innings])] }, finish: false });
  };

  const finishMatch = () => {
    setConfirm(null);
    setFinishedAt(new Date().toISOString());
    void persist({ balls, setup, finish: true });
  };

  const startSuperOver = () => {
    setConfirm(null);
    setCrease({});
    void persist({ balls, setup: { ...setup, super_over: true }, finish: false });
  };

  const confirmOverride = () => {
    const p = overridePayload;
    setConfirm(null);
    setOverridePayload(null);
    if (p) void persist({ ...p, override: true });
  };

  const playerPick = (title: string, ids: string[], onPick: (id: string) => void, disabled: string[] = []) => (
    <section className="space-y-2 rounded-xl border-2 border-primary/40 bg-card p-4">
      <h2 className="text-lg font-bold">{title}</h2>
      {ids.length === 0 && (
        <>
          <p className="text-base">{t("noOneLeft")}</p>
          <Link href={`/work/lineup/${match.id}`} className={small}>
            {t("openLineups")}
          </Link>
        </>
      )}
      <ul className="space-y-2">
        {ids.map((id) => (
          <li key={id}>
            <button type="button" className={pick} disabled={disabled.includes(id)} onClick={() => onPick(id)}>
              <span className="truncate">{nameOf(id)}</span>
              {disabled.includes(id) && <span className="text-base font-normal text-muted-foreground">{t("bowledLastOver")}</span>}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );

  // What the Scorer must choose before the next ball.
  let picker: ReactNode = null;
  if (!finished && !live.complete && !noLineup && hold.state !== "other") {
    if (tossOpen && first === null) {
      const sides = (onPick: (s: Side) => void) => (
        <div className="grid grid-cols-2 gap-2">
          {(["A", "B"] as Side[]).map((s) => (
            <button key={s} type="button" className={cn(big, "border-primary text-base")} onClick={() => onPick(s)}>
              {sideLabel(s)}
            </button>
          ))}
        </div>
      );
      picker = (
        <section className="space-y-2 rounded-xl border-2 border-primary/40 bg-card p-4">
          {tossUnknown ? (
            <>
              <h2 className="text-lg font-bold">{t("whoBatsFirst")}</h2>
              {sides(setFirst)}
              <button type="button" className={small} onClick={() => setTossUnknown(false)}>
                {t("toss.back")}
              </button>
            </>
          ) : tossWinner === null ? (
            <>
              <h2 className="text-lg font-bold">{t("toss.who")}</h2>
              {sides(setTossWinner)}
              <button type="button" className={small} onClick={() => setTossUnknown(true)}>
                {t("toss.unknown")}
              </button>
            </>
          ) : (
            <>
              <h2 className="text-lg font-bold">{t("toss.chose", { side: sideLabel(tossWinner) })}</h2>
              <div className="grid grid-cols-2 gap-2">
                {(["BAT", "BOWL"] as const).map((decision) => (
                  <button
                    key={decision}
                    type="button"
                    className={cn(big, "border-primary text-base")}
                    onClick={() => {
                      const chosen: Toss = { winner: tossWinner, decision };
                      setToss(chosen);
                      setFirst(firstAfterToss(chosen));
                    }}
                  >
                    {t(`toss.${decision}`)}
                  </button>
                ))}
              </div>
              <button type="button" className={small} onClick={() => setTossWinner(null)}>
                {t("toss.back")}
              </button>
            </>
          )}
        </section>
      );
    } else if (!striker) {
      picker = (
        playerPick(
          started ? t("newBatter") : t("pickStriker", { side: sideLabel(batting) }),
          canBatNext,
          (id) => setCrease((c) => ({ ...c, striker: id, non_striker: c.non_striker ?? nonStriker })),
        )
      );
    } else if (!nonStriker) {
      picker = (
        playerPick(started ? t("newBatter") : t("pickNonStriker"), canBatNext, (id) =>
          setCrease((c) => ({ ...c, striker, non_striker: id })),
        )
      );
    } else if (askFaces) {
      picker = playerPick(t("whoFaces"), [striker, nonStriker], (id) => {
        setFaced(runOut);
        setCrease((c) => ({ ...c, striker: id, non_striker: id === striker ? nonStriker : striker }));
      });
    } else if (!bowler) {
      picker = (
        playerPick(
          started ? t("nextBowler") : t("pickBowler", { side: sideLabel(fielding) }),
          xi[fielding],
          (id) => setCrease((c) => ({ ...c, striker, non_striker: nonStriker, bowler: id })),
          lastOverBowler ? [lastOverBowler] : [],
        )
      );
    }
  }

  const fig = (id: string) => {
    const b = batLine(id);
    return b ? `${b.runs} (${b.balls})` : "0 (0)";
  };
  const bowlFig = (id: string) => {
    const b = bowlLine(id);
    return b ? `${b.overs}-${b.maidens}-${b.runs}-${b.wickets}` : "0.0-0-0-0";
  };

  // Until the first ball it can still be put right, so it stands above the score; then below everything.
  const tossLine = (shownToss || (first !== null && tossOpen)) && (
    <div className="flex flex-wrap items-center gap-2">
      <p className="min-w-0 flex-1 text-base text-muted-foreground">
        {shownToss
          ? t(`toss.line.${shownToss.decision}`, { side: sideLabel(shownToss.winner) })
          : first && t("toss.batsFirst", { side: sideLabel(first) })}
      </p>
      {balls.length === 0 && !finished && !locked && (
        <button type="button" className={small} onClick={resetToss}>
          {t("toss.change")}
        </button>
      )}
    </div>
  );

  return (
    <div className={cn("mx-auto max-w-xl pb-10", finished ? "space-y-4" : "space-y-2")}>
      <ScoreHead
        match={match}
        names={`${sideLabel("A")} vs ${sideLabel("B")}`}
        tapping={!finished}
        back={
          <Link
            href={`/work/scorecard/${match.id}`}
            className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" />
            {t("back")}
          </Link>
        }
      />

      {ballsLeftOut(payload) && (
        <p className="rounded-xl border border-amber-300 bg-amber-50/70 p-4 text-base font-semibold text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          {t("ballsNotOnPhone")}
        </p>
      )}
      {hold.state === "other" && (
        <div role="alert" className="space-y-2 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base dark:bg-amber-950/40">
          <p className="flex items-center gap-2 font-semibold">
            <Lock className="h-5 w-5" />
            {t("heldBy", { name: hold.holder })}
          </p>
          <button type="button" className={small} onClick={() => void take(true)}>
            {t("takeOver")}
          </button>
        </div>
      )}
      {hold.state === "notLive" && (
        <p className="flex items-center gap-2 rounded-lg bg-muted px-3 py-2 text-base">
          <Lock className="h-4 w-4" />
          {tLive("activityNotLive")}
        </p>
      )}
      {hold.state === "offline" && (
        <p className="flex items-center gap-2 rounded-lg bg-muted px-3 py-2 text-base">
          <CloudOff className="h-4 w-4 shrink-0" />
          {t("offlineHold")}
        </p>
      )}
      {noLineup && playersOnTheWay && (
        <p role="status" className="rounded-lg bg-muted px-3 py-2 text-base">
          {t("playersComing")}
        </p>
      )}
      {noLineup && !playersOnTheWay && (
        <div className="space-y-2 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base dark:bg-amber-950/40">
          <p className="font-semibold">{t("needLineups")}</p>
          <Link href={`/work/lineup/${match.id}`} className={small}>
            {t("openLineups")}
          </Link>
        </div>
      )}
      {balls.length === 0 && tossLine}

      {/* The score */}
      {(balls.length > 0 || first !== null || savedSetup) && (
        <section className="rounded-xl border border-border bg-card px-4 py-2" aria-live="polite">
          {inSuperOver ? (
            <>
              {out.innings.map((c) => (
                <p key={c.side} className="text-base text-muted-foreground">
                  {sideLabel(c.side)} {c.runs}/{c.wickets} ({c.overs})
                </p>
              ))}
              <p className="mt-1 text-base font-bold uppercase text-primary">{t("superOver")}</p>
              {live.innings === 4 && out.super_over[0] ? (
                <p className="text-base text-muted-foreground">
                  {sideLabel(out.super_over[0].side)} {out.super_over[0].runs}/{out.super_over[0].wickets}
                </p>
              ) : null}
            </>
          ) : out.innings.length > 1 || live.innings === 2 ? (
            <p className="flex gap-1.5 text-base text-muted-foreground">
              <span className="truncate">{sideLabel(out.innings[0].side)}</span>
              <span className="shrink-0 tabular-nums">
                {out.innings[0].runs}/{out.innings[0].wickets} ({out.innings[0].overs})
              </span>
            </p>
          ) : null}
          {/* A long name takes a line of its own; one line is enough for it, the scorer knows who bats. */}
          <div className="flex flex-wrap items-baseline gap-x-2">
            <p className="max-w-full truncate text-lg font-bold">{sideLabel(batting)}</p>
            <p className="flex flex-1 items-baseline justify-between gap-2 whitespace-nowrap tabular-nums">
              <span className="text-3xl font-bold">
                {card?.runs ?? 0}/{card?.wickets ?? 0}
              </span>
              <span className="text-base text-muted-foreground">
                {t("oversOf", { overs: oversText(live.legal_balls), limit: inSuperOver ? 1 : overLimit })}
              </span>
            </p>
          </div>
          {xi[batting].length > 0 && xi[batting].length < players && !live.complete && (
            <p className="text-base font-semibold text-amber-800 dark:text-amber-300">
              {t("playersLeft", { count: canBatNext.length })}
            </p>
          )}
          {(live.innings === 2 || live.innings === 4) && live.target != null && !live.match_over && (
            <p className="text-base font-semibold">
              {t("need", { runs: live.need_runs ?? 0, balls: live.balls_left ?? 0, target: live.target })}
            </p>
          )}
          {(live.match_over || finished) && resultText() && (
            <p className="mt-1 text-lg font-bold text-primary">{resultText()}</p>
          )}
          {live.this_over.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-x-0.5 gap-y-1" aria-label={t("thisOver")}>
              {live.this_over.map((label, i) => (
                <span
                  key={i}
                  className={cn(
                    "inline-flex min-h-7 min-w-7 items-center justify-center rounded-full border px-1 text-sm font-bold tabular-nums",
                    label.endsWith("W") && "border-destructive bg-destructive/10 text-destructive",
                    (label === "4" || label === "6") && "border-primary bg-primary/10 text-primary",
                  )}
                >
                  {label}
                </span>
              ))}
            </div>
          )}
        </section>
      )}

      {/* At the crease */}
      {ready && !live.complete && !finished && (
        <section className="space-y-0.5 rounded-xl border border-border bg-card px-4 py-1.5">
          <div className="flex items-center justify-between gap-2 text-base">
            <span className="min-w-0 truncate font-bold">★ {nameOf(striker)}</span>
            <span className="tabular-nums">{fig(striker)}</span>
          </div>
          <div className="flex items-center justify-between gap-2 text-base">
            <span className="min-w-0 truncate">{nameOf(nonStriker)}</span>
            <span className="tabular-nums">{fig(nonStriker)}</span>
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-border pt-1 text-base">
            <span className="min-w-0 truncate">
              {t("bowling")}: {nameOf(bowler)}
            </span>
            <span className="tabular-nums">{bowlFig(bowler)}</span>
          </div>
        </section>
      )}

      {/* Beside the buttons that were just tapped: at the top of the page nobody would see it. */}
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
            className="inline-flex min-h-14 w-full items-center justify-center rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground"
            onClick={() => void persist(unsaved)}
          >
            {t("saveAgain")}
          </button>
          <button type="button" className={cn(small, "w-full")} onClick={() => setUnsaved(null)}>
            {t("leaveOut")}
          </button>
        </div>
      )}

      {!unsaved && picker}

      {/* The ball */}
      {ready && !unsaved && !live.complete && !finished && !wicket && !retiring && (
        <section className="space-y-2">
          <div className="grid grid-cols-4 gap-2" role="group" aria-label={t("extras")}>
            {(["wide", "no_ball", "bye", "leg_bye"] as Extra[]).map((e) => (
              <button
                key={e}
                type="button"
                aria-pressed={extra === e}
                className={cn(small, "px-1", extra === e && "border-primary bg-primary text-primary-foreground")}
                onClick={() => setExtra((cur) => (cur === e ? "" : e))}
              >
                {t(`extra.${e}`)}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-4 gap-2">
            {RUNS.map((r) => (
              <button
                key={r}
                type="button"
                disabled={blocked || ((extra === "bye" || extra === "leg_bye") && r === 0)}
                className={cn(big, r === 4 || r === 6 ? "border-primary text-primary" : "border-border")}
                onClick={() => record(r)}
              >
                {r}
              </button>
            ))}
            <button
              type="button"
              disabled={blocked}
              className={cn(big, "border-destructive text-destructive")}
              onClick={() => setWicket({ how: waysOut(extra)[0], out: striker, fielder: "", runs: 0 })}
            >
              {t("out")}
            </button>
          </div>
          {/* Below the runs: a line above them would move the buttons away under the finger. */}
          {extra && <p className="text-base text-muted-foreground">{t(`extraHint.${extra}`)}</p>}
        </section>
      )}

      {/* Wicket */}
      {wicket && (
        <section className="space-y-3 rounded-xl border-2 border-destructive/50 bg-card p-4">
          <h2 className="text-lg font-bold">
            {t("howOut")}
            {extra && <span className="font-normal text-muted-foreground"> ({t(`extra.${extra}`)})</span>}
          </h2>
          <div className="grid grid-cols-2 gap-2">
            {waysOut(extra).map((h) => (
              <button
                key={h}
                type="button"
                aria-pressed={wicket.how === h}
                className={cn(small, wicket.how === h && "border-destructive bg-destructive/10")}
                onClick={() => setWicket({ ...wicket, how: h, out: h === "run_out" ? wicket.out : striker })}
              >
                {t(`how.${h}`)}
              </button>
            ))}
          </div>
          {wicket.how === "run_out" && (
            <>
              <p className="text-base font-semibold">{t("whoIsOut")}</p>
              <div className="grid grid-cols-2 gap-2">
                {[striker, nonStriker].map((id) => (
                  <button
                    key={id}
                    type="button"
                    aria-pressed={wicket.out === id}
                    className={cn(small, wicket.out === id && "border-destructive bg-destructive/10")}
                    onClick={() => setWicket({ ...wicket, out: id })}
                  >
                    <span className="truncate">{nameOf(id)}</span>
                  </button>
                ))}
              </div>
              <p className="text-base font-semibold">{t("runsCompleted")}</p>
              <div className="grid grid-cols-4 gap-2">
                {[0, 1, 2, 3].map((r) => (
                  <button
                    key={r}
                    type="button"
                    aria-pressed={wicket.runs === r}
                    className={cn(small, wicket.runs === r && "border-primary bg-primary/10")}
                    onClick={() => setWicket({ ...wicket, runs: r })}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </>
          )}
          {(wicket.how === "caught" || wicket.how === "run_out" || wicket.how === "stumped") && (
            <label className="block space-y-1">
              <span className="text-base font-semibold">{t("fielder")}</span>
              <select
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                value={wicket.fielder}
                onChange={(e) => setWicket({ ...wicket, fielder: e.target.value })}
              >
                <option value="">{t("fielderUnknown")}</option>
                {xi[fielding].map((id) => (
                  <option key={id} value={id}>
                    {nameOf(id)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="grid grid-cols-2 gap-2">
            <button type="button" className={small} onClick={() => setWicket(null)}>
              {t("cancel")}
            </button>
            <button
              type="button"
              className={cn(small, "border-destructive bg-destructive text-destructive-foreground")}
              disabled={blocked || !wicket.out}
              onClick={() => record(wicket.how === "run_out" ? wicket.runs : 0, wicket)}
            >
              {t("recordWicket", { name: nameOf(wicket.out) })}
            </button>
          </div>
        </section>
      )}

      {/* Retire */}
      {retiring && (
        <section className="space-y-3 rounded-xl border border-border bg-card p-4">
          <h2 className="text-lg font-bold">{t("retireTitle")}</h2>
          {[striker, nonStriker].map((id) => (
            <div key={id} className="space-y-2">
              <p className="text-base font-semibold">{nameOf(id)}</p>
              <div className="grid grid-cols-2 gap-2">
                <button type="button" className={small} onClick={() => retire(id, "retired_hurt")}>
                  {t("how.retired_hurt")}
                </button>
                <button type="button" className={small} onClick={() => retire(id, "retired_out")}>
                  {t("how.retired_out")}
                </button>
              </div>
            </div>
          ))}
          <button type="button" className={small} onClick={() => setRetiring(false)}>
            {t("cancel")}
          </button>
        </section>
      )}

      {/* Always at hand while the match goes on, also while a batter or a bowler has to be picked. */}
      {!finished && !wicket && !retiring && (back || started || ready) && (
        <div className="flex flex-wrap gap-2 pt-1">
          {back && (
            <button type="button" className={small} disabled={locked} onClick={undo}>
              <RotateCcw className="h-4 w-4" />
              {t({ ball: "undo", innings: "undoInnings", super_over: "undoSuperOver" }[back.what])}
            </button>
          )}
          {ready && !live.complete && (
            <>
              <button
                type="button"
                className={small}
                disabled={blocked}
                onClick={() => setCrease((c) => ({ ...c, striker: nonStriker, non_striker: striker, bowler }))}
              >
                <ArrowLeftRight className="h-4 w-4" />
                {t("swapStrike")}
              </button>
              <button
                type="button"
                className={small}
                disabled={blocked}
                onClick={() => setCrease((c) => ({ ...c, striker, non_striker: nonStriker, bowler: "" }))}
              >
                {t("changeBowler")}
              </button>
              <button type="button" className={small} disabled={blocked} onClick={() => setRetiring(true)}>
                {t("retire")}
              </button>
            </>
          )}
          {started && !live.complete && (
            <button type="button" className={small} disabled={locked} onClick={() => setConfirm("end")}>
              {t("endInnings")}
            </button>
          )}
        </div>
      )}
      {!finished && (
        <BallList
          balls={balls}
          first={setup.first}
          sideLabel={sideLabel}
          disabled={locked}
          onSave={(next) => void persist({ balls: next, setup, finish: false })}
        />
      )}

      {/* Innings break and the end */}
      {(live.innings === 2 || live.innings === 4) && !started && balls.length > 0 && !finished && (
        <p className="rounded-xl border-2 border-primary/40 bg-primary/5 p-4 text-lg font-semibold">{t("inningsOver")}</p>
      )}
      {live.innings === 3 && !started && !finished && (
        <p className="rounded-xl border-2 border-primary/40 bg-primary/5 p-4 text-lg font-semibold">
          {t("superOverStart", { side: sideLabel(batting) })}
        </p>
      )}
      {needsWinner && !finished && <p className="rounded-xl bg-secondary p-3 text-base font-semibold">{t("needsWinner")}</p>}
      {!finished && (live.match_over || started || balls.length > 0) && (
        <div className="flex flex-wrap gap-2">
          {live.match_over && result.kind === "tie" && !setup.super_over && (
            <button
              type="button"
              className="inline-flex min-h-12 items-center rounded-lg border-2 border-primary px-4 text-base font-bold text-primary"
              disabled={locked}
              onClick={() => setConfirm("superOver")}
            >
              {t("startSuperOver")}
            </button>
          )}
          {live.match_over && !needsWinner && (
            <button
              type="button"
              className="inline-flex min-h-12 items-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-40"
              disabled={locked}
              onClick={() => setConfirm("finish")}
            >
              {t("finish")}
            </button>
          )}
          {/* Before somebody has won, only those who run the event end a match (spec 057). */}
          {!live.match_over && balls.length > 0 && leadsEvent(session, match.festival_id) && (
            <button type="button" className={small} disabled={locked} onClick={() => setConfirm("finish")}>
              {t("finishEarly")}
            </button>
          )}
        </div>
      )}
      {!finished && !live.match_over && balls.length > 0 && !leadsEvent(session, match.festival_id) && (
        <p className="rounded-xl bg-secondary p-3 text-base">{t("finishNeeds")}</p>
      )}
      {finished && (
        <>
          <p className="rounded-lg bg-muted px-3 py-2 text-base font-semibold">{t("finished")}</p>
          <ScoredByMe at={finishedAt} match={match} />
        </>
      )}
      {balls.length > 0 && tossLine}

      {confirm && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center" role="dialog" aria-modal="true">
          <div className="w-full max-w-md space-y-4 rounded-xl bg-background p-5 shadow-xl">
            <p className="text-base font-semibold">
              {confirm === "end"
                ? t("confirmEnd")
                : confirm === "finish"
                  ? t("confirmFinish")
                  : confirm === "superOver"
                    ? t("confirmSuperOver")
                    : tLive("overrideConfirmBody")}
            </p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                className={small}
                onClick={() => {
                  setConfirm(null);
                  setOverridePayload(null);
                }}
              >
                {t("cancel")}
              </button>
              <button
                type="button"
                className={cn(small, "border-primary bg-primary text-primary-foreground")}
                onClick={() =>
                  confirm === "end"
                    ? endInnings()
                    : confirm === "finish"
                      ? finishMatch()
                      : confirm === "superOver"
                        ? startSuperOver()
                        : confirmOverride()
                }
              >
                {t("yes")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
