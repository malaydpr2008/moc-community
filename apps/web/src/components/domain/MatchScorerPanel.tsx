"use client";

import { Check, Crown, Plus, Save, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useScoreNeeds } from "@/components/domain/score-needs";
import { InningsTotals } from "@/components/domain/scoring/innings-totals";
import { Link } from "@/i18n/routing";
import { finalRules, inningsAreOver, setIsOver, setsProblem } from "@/lib/final-score";
import { computeClientScoreSummary, type SetScore } from "@/lib/events/templates";
import { deriveResult, inningsToSend, ownWords, typedScore, validOvers, type TypedScore } from "@/lib/innings";

import { TouchScoreStepper } from "./TouchScoreStepper";

export type SaveState = "" | "saving" | "saved" | "unsaved";

interface MatchScorerPanelProps {
  templateType: string;
  templateConfig: Record<string, unknown>;
  sideAName: string;
  sideBName: string;
  initialPayload: Record<string, unknown>;
  initialNotes?: string;
  isKnockout?: boolean;
  /** Between friends nobody checks whether the score is the end of the match (spec 057). */
  mustBeFinal?: boolean;
  /** Runs the event, so an innings may also end early. */
  leads?: boolean;
  /** Correcting a result: the match stays finished, and only Control opens it again. */
  finished?: boolean;
  /** Before the start there is no score to save, only a result (spec 081). */
  begun?: boolean;
  saving?: boolean;
  /** The match is live: every change is sent at once, so that everybody sees the score (spec 073). */
  savesItself?: boolean;
  saveState?: SaveState;
  /** Where the points of this game are set, for whoever may change them. */
  rulesHref?: string;
  onSave: (
    result: {
      score_payload: Record<string, unknown>;
      status: "IN_PROGRESS" | "COMPLETED" | "WALKOVER";
      winner_side: "" | "A" | "B";
      is_draw: boolean;
      notes: string;
    },
    /** Sent by the page itself, not by a tap on a button. */
    byItself?: boolean,
  ) => Promise<void> | void;
}

const CHESS_TERMINATIONS = ["Checkmate", "Resignation", "Timeout", "Stalemate", "Agreement"];

export function MatchScorerPanel({
  templateType,
  templateConfig,
  sideAName,
  sideBName,
  initialPayload,
  initialNotes = "",
  isKnockout = false,
  mustBeFinal = false,
  leads = false,
  finished = false,
  begun = true,
  saving = false,
  savesItself = false,
  saveState = "",
  rulesHref,
  onSave,
}: MatchScorerPanelProps) {
  const t = useTranslations("scorer");
  const tBalls = useTranslations("balls");
  const tResult = useTranslations("scorecard.result");
  const tFinal = useTranslations("finalScore");
  const needs = useScoreNeeds();
  const [askAgain, setAskAgain] = useState(false);
  const [askStopped, setAskStopped] = useState(false);
  const [askEarly, setAskEarly] = useState(false);

  // SETS_POINTS state
  const initSets: SetScore[] =
    Array.isArray(initialPayload.sets) && initialPayload.sets.length > 0
      ? (initialPayload.sets as SetScore[])
      : [{ a: 0, b: 0 }];
  const [sets, setSets] = useState<SetScore[]>(initSets);
  const [activeSetIdx, setActiveSetIdx] = useState(initSets.length - 1);

  // WIN_DRAW_LOSS state
  const [wdlResult, setWdlResult] = useState<string>(String(initialPayload.result ?? ""));
  const [wdlTermination, setWdlTermination] = useState<string>(
    String(initialPayload.termination ?? ""),
  );

  // CRICKET_INNINGS state. Spec 018: a full scorecard is changed on its own page, so keep it.
  const fullCard = String(initialPayload.mode ?? "") === "FULL";
  const [typed, setTyped] = useState<TypedScore>(() => typedScore(initialPayload));
  const innings = inningsToSend(typed);
  const [tossWinner, setTossWinner] = useState<string>(String(initialPayload.toss_winner ?? ""));
  // What the winner chose follows from who bats first.
  const tossDecision = typed.first ? (typed.first === tossWinner ? "BAT" : "BOWL") : String(initialPayload.toss_decision ?? "");
  const [resultText, setResultText] = useState<string>(ownWords(initialPayload.result_text));
  const [playerOfMatch, setPlayerOfMatch] = useState<string>(
    String(initialPayload.player_of_the_match_member_id ?? ""),
  );
  const [topPerformers, setTopPerformers] = useState<Array<{ name: string; note: string }>>(
    Array.isArray(initialPayload.top_performers)
      ? (initialPayload.top_performers as Array<{ name?: string; note?: string }>).map((tp) => ({
          name: String(tp.name ?? ""),
          note: String(tp.note ?? ""),
        }))
      : [],
  );

  // GENERIC_SCORE state
  const [scoreA, setScoreA] = useState<number>(Number(initialPayload.score_a ?? 0));
  const [scoreB, setScoreB] = useState<number>(Number(initialPayload.score_b ?? 0));

  const [notes, setNotes] = useState(initialNotes);
  const [error, setError] = useState<string | null>(null);

  const unitLabel = String(templateConfig.unit_label ?? "Set");
  const trackQueen = Boolean(templateConfig.track_queen);
  const scoreUnit = String(templateConfig.score_unit ?? "Points");
  const maxWickets = Math.max(1, Number(templateConfig.players_per_team ?? 11) - 1);

  const buildPayload = (goesOn = false): Record<string, unknown> => {
    if (templateType === "SETS_POINTS") {
      return { sets: mustBeFinal && !goesOn ? sets.filter((s, i) => i === 0 || s.a || s.b) : sets };
    }
    if (templateType === "WIN_DRAW_LOSS") {
      return {
        result: wdlResult,
        white_side: "A",
        time_control: String(templateConfig.default_time_control ?? "10+5"),
        termination: wdlTermination,
      };
    }
    if (templateType === "CRICKET_INNINGS") {
      return {
        ...(fullCard ? initialPayload : {}),
        toss_winner: tossWinner,
        toss_decision: tossWinner ? tossDecision : "",
        innings: fullCard ? initialPayload.innings : innings,
        result_text: resultText,
        player_of_the_match_member_id: playerOfMatch.trim() || null,
        top_performers: topPerformers
          .filter((tp) => tp.name.trim() || tp.note.trim())
          .map((tp) => ({ name: tp.name.trim(), note: tp.note.trim() })),
      };
    }
    return { score_a: scoreA, score_b: scoreB };
  };

  const liveOutcome = computeClientScoreSummary(
    templateType,
    templateConfig,
    buildPayload(),
    sideAName,
    sideBName,
  );
  // As everybody sees it now: the set that is being played belongs to nobody yet.
  const now = computeClientScoreSummary(templateType, templateConfig, buildPayload(!finished), sideAName, sideBName, !finished);
  const badOvers = templateType === "CRICKET_INNINGS" && !fullCard && [typed.rows.A, typed.rows.B].some((i) => !validOvers(i.overs));
  /** "X won by 12 runs" in the language of the reader; the server writes the same line. */
  const inningsLine = () => {
    const over = finished || inningsAreOver(innings, templateConfig);
    const result = deriveResult(innings, { allOut: { A: maxWickets, B: maxWickets }, completed: over });
    if (result.kind === "tie") return tResult("tie");
    if (result.kind !== "runs" && result.kind !== "wickets") return "";
    const side = result.winner === "A" ? sideAName : sideBName;
    return tResult(result.kind === "runs" ? "byRuns" : "byWickets", { side, count: result.by });
  };
  const line = templateType === "CRICKET_INNINGS" && !fullCard ? inningsLine() : "";

  const handleSubmit = async (
    targetStatus: "IN_PROGRESS" | "COMPLETED" | "WALKOVER",
    { walkoverSide, early = false, byItself = false }: { walkoverSide?: "A" | "B"; early?: boolean; byItself?: boolean } = {},
  ) => {
    setError(null);
    if (targetStatus === "WALKOVER" && walkoverSide) {
      const wName = walkoverSide === "A" ? sideAName : sideBName;
      await onSave({
        score_payload: { summary: `Walkover — ${wName}` },
        status: "WALKOVER",
        winner_side: walkoverSide,
        is_draw: false,
        notes,
      });
      return;
    }

    if (targetStatus === "COMPLETED") {
      if (templateType === "WIN_DRAW_LOSS" && !wdlResult) {
        setError(t("selectResultError"));
        return;
      }
      if (isKnockout && (liveOutcome.isDraw || !liveOutcome.winnerSide)) {
        setError(t("knockoutWinnerRequired"));
        return;
      }
    }

    const outcome = targetStatus === "IN_PROGRESS" ? now : liveOutcome;
    await onSave(
      {
        score_payload: { ...outcome.normalized, ...(early ? { end_early: true } : {}) },
        status: targetStatus,
        winner_side: outcome.winnerSide,
        is_draw: outcome.isDraw,
        notes,
      },
      byItself,
    );
  };

  // What was sent last. A tap on + or − goes at once, typed text when the person leaves the field.
  const words = JSON.stringify([buildPayload(true), notes]);
  const sent = useRef(words);
  const sendChange = () => {
    if (!savesItself || badOvers || sent.current === words) return;
    sent.current = words;
    void handleSubmit("IN_PROGRESS", { byItself: true });
  };
  const send = useRef(sendChange);
  useEffect(() => {
    send.current = sendChange;
  });
  useEffect(() => send.current(), [sets, scoreA, scoreB, typed.first, typed.rows.A.closed, typed.rows.B.closed]);

  // A set that was only opened is not part of the score.
  const played = sets.filter((s) => s.a || s.b);
  const rules = finalRules(templateConfig);
  const missing = !mustBeFinal
    ? ""
    : templateType === "SETS_POINTS" && setsProblem(played, rules)
      ? `${tFinal("whenWon")} ${needs(rules)}`
      : badOvers
        ? t("oversHelp")
        : templateType === "CRICKET_INNINGS" && !fullCard && (leads ? innings.length < 2 : !inningsAreOver(innings, templateConfig))
          ? tFinal("inningsNeeds")
          : "";
  // An event admin may end typed sets early, or when a game was played to other points (spec 073).
  const mayEndEarly =
    Boolean(missing) && leads && templateType === "SETS_POINTS" && played.length > 0 && (!isKnockout || Boolean(liveOutcome.winnerSide));
  const lastSet = rules.best_of > 1 && activeSetIdx === rules.best_of - 1;
  const target = lastSet ? rules.last_points : rules.points;
  // No rule can tell that the time is up, so the screen asks once.
  const byTheClock = mustBeFinal && templateType === "GENERIC_SCORE";

  const currentSet = sets[activeSetIdx] ?? { a: 0, b: 0 };

  const updateCurrentSet = (patch: Partial<SetScore>) => {
    setSets((prev) => prev.map((s, idx) => (idx === activeSetIdx ? { ...s, ...patch } : s)));
  };

  /** A set that was added by mistake. One with points in it asks first. */
  const removeSet = () => {
    const { a, b } = currentSet;
    if ((a || b) && !window.confirm(t("removeSure", { unit: unitLabel, n: activeSetIdx + 1, score: `${a}–${b}` }))) return;
    setSets((prev) => prev.filter((_, i) => i !== activeSetIdx));
    setActiveSetIdx(Math.max(0, Math.min(activeSetIdx, sets.length - 2)));
  };

  return (
    <div className="space-y-3 sm:space-y-5" onBlur={sendChange}>
      {/* The score as everybody sees it now. The two plus buttons stand right below it, on the first screen of a phone. */}
      {(now.summary || line || savesItself) && (
      <div className="rounded-xl border border-orange-200 bg-orange-50/60 px-4 py-2.5 dark:border-orange-900 dark:bg-orange-950/30">
        {now.summary && <p className="break-words font-heading text-lg font-bold tabular-nums">{now.summary}</p>}
        {line && <p className="text-base font-bold">{line}</p>}
        {/* Beside the score, so that nobody has to scroll to learn whether it is saved. */}
        {savesItself && (
          <div className="space-y-2">
            <p role="status" className={`text-base ${saveState === "unsaved" ? "font-bold text-destructive" : "text-muted-foreground"}`}>
              {t(`itself.${saveState || "ready"}`)}
            </p>
            {saveState === "unsaved" && (
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleSubmit("IN_PROGRESS")}
                className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-primary px-4 text-base font-bold text-primary-foreground"
              >
                <Save className="h-5 w-5" aria-hidden="true" />
                {t("saveAgain")}
              </button>
            )}
          </div>
        )}
      </div>
      )}

      {/* Template-specific scoring controls */}
      {templateType === "SETS_POINTS" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {sets.map((s, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setActiveSetIdx(idx)}
                className={`min-h-12 rounded-full px-4 py-1.5 text-base font-semibold tabular-nums ${
                  idx === activeSetIdx
                    ? "bg-primary text-primary-foreground"
                    : "border border-border bg-card text-muted-foreground"
                }`}
              >
                {unitLabel} {idx + 1} ({s.a}-{s.b})
              </button>
            ))}
            {sets.length < 9 && (
              <button
                type="button"
                onClick={() => {
                  setSets((prev) => [...prev, { a: 0, b: 0 }]);
                  setActiveSetIdx(sets.length);
                }}
                className={`inline-flex min-h-12 items-center gap-1 rounded-full border px-4 py-1.5 text-base font-semibold hover:border-primary hover:text-primary ${
                  mustBeFinal && missing && currentSet === sets.at(-1) && setIsOver(currentSet.a, currentSet.b, target, rules)
                    ? "border-2 border-primary text-primary"
                    : "border-dashed border-border text-muted-foreground"
                }`}
              >
                <Plus className="h-4 w-4" />
                {t("addUnit", { unit: unitLabel })}
              </button>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <TouchScoreStepper
              label={sideAName}
              value={currentSet.a}
              highlight={currentSet.a > currentSet.b}
              onChange={(next) => updateCurrentSet({ a: next })}
            />
            <TouchScoreStepper
              label={sideBName}
              value={currentSet.b}
              highlight={currentSet.b > currentSet.a}
              onChange={(next) => updateCurrentSet({ b: next })}
            />
          </div>

          {mustBeFinal && (
            <p className="text-base">
              {t(rules.win_by_two ? "playToTwo" : "playTo", { unit: unitLabel, n: activeSetIdx + 1, points: target })}
              {rulesHref && (
                <>
                  {" "}
                  <Link href={rulesHref} className="inline-flex min-h-12 items-center font-semibold text-primary underline underline-offset-4">
                    {t("changeRules")}
                  </Link>
                </>
              )}
            </p>
          )}

          {trackQueen && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-3">
              <Crown className="h-4 w-4 text-amber-500" />
              <span className="text-base font-semibold">{t("queen")}:</span>
              {(["", "A", "B"] as const).map((q) => (
                <button
                  key={q || "none"}
                  type="button"
                  onClick={() => updateCurrentSet({ queen: q })}
                  className={`min-h-12 rounded-full px-3 text-base font-semibold ${
                    (currentSet.queen ?? "") === q
                      ? "bg-amber-500 text-white"
                      : "bg-muted text-muted-foreground"
                  }`}
                >
                  {q === "" ? t("none") : q === "A" ? sideAName : sideBName}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {templateType === "WIN_DRAW_LOSS" && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              { code: "1-0", label: t("won", { name: sideAName }) },
              // In a knockout somebody has to go on.
              ...(templateConfig.allow_draw !== false && !isKnockout ? [{ code: "0.5-0.5", label: t("draw") }] : []),
              { code: "0-1", label: t("won", { name: sideBName }) },
            ].map((opt) => (
              <button
                key={opt.code}
                type="button"
                onClick={() => setWdlResult(opt.code)}
                className={`min-h-14 rounded-xl border px-4 py-3 text-base font-bold transition-colors ${
                  wdlResult === opt.code
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card text-foreground hover:border-orange-300"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <details className="rounded-xl border border-border bg-card px-4">
            <summary className="min-h-12 cursor-pointer content-center text-base font-semibold">{t("termination")}</summary>
            <div className="flex flex-wrap gap-2 pb-4">
              {CHESS_TERMINATIONS.map((term) => (
                <button
                  key={term}
                  type="button"
                  onClick={() => setWdlTermination(term)}
                  className={`min-h-12 rounded-full px-3.5 text-base font-semibold ${
                    wdlTermination === term
                      ? "bg-foreground text-background"
                      : "border border-border bg-card text-muted-foreground"
                  }`}
                >
                  {term}
                </button>
              ))}
            </div>
          </details>
        </div>
      )}

      {templateType === "CRICKET_INNINGS" && (
        <div className="space-y-4">
          {fullCard ? (
            <p className="rounded-xl border border-border bg-card p-4 text-base">{t("fullCardNote")}</p>
          ) : (
            <InningsTotals
              score={typed}
              names={{ A: sideAName, B: sideBName }}
              maxWickets={maxWickets}
              askOver={innings.length === 2 && !inningsAreOver(innings.map((i) => ({ ...i, closed: false })), templateConfig)}
              onChange={setTyped}
            />
          )}

          <details className="space-y-4 rounded-xl border border-border bg-card p-4">
            <summary className="min-h-12 cursor-pointer content-center text-base font-bold">{t("moreOnInnings")}</summary>
            <div className="pt-3">
              <div>
                <label htmlFor="toss-winner" className="text-base font-semibold text-muted-foreground">
                  {t("tossWinner")}
                </label>
                <select
                  id="toss-winner"
                  value={tossWinner}
                  onChange={(e) => setTossWinner(e.target.value)}
                  className="mt-1 min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                >
                  <option value="">{tBalls("toss.unknown")}</option>
                  <option value="A">{sideAName}</option>
                  <option value="B">{sideBName}</option>
                </select>
              </div>
            </div>

            <div>
              <label className="text-base font-semibold text-muted-foreground uppercase">
                {t("resultTextOptional")}
              </label>
              <input
                type="text"
                value={resultText}
                onChange={(e) => setResultText(e.target.value)}
                placeholder={line}
                className="mt-1 min-h-12 w-full rounded-lg border border-border bg-card px-3 text-base"
              />
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-base font-semibold text-muted-foreground uppercase">
                  {t("playerOfTheMatch")}
                </label>
                <input
                  type="text"
                  value={playerOfMatch}
                  onChange={(e) => setPlayerOfMatch(e.target.value)}
                  placeholder={t("playerOfTheMatchPlaceholder")}
                  className="mt-1 min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-base font-semibold text-muted-foreground uppercase">
                    {t("topPerformers")}
                  </span>
                  {topPerformers.length < 6 && (
                    <button
                      type="button"
                      onClick={() =>
                        setTopPerformers((prev) => [...prev, { name: "", note: "" }])
                      }
                      className="inline-flex items-center gap-1 text-base font-semibold text-primary"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      {t("addTopPerformer")}
                    </button>
                  )}
                </div>
                {topPerformers.map((tp, idx) => (
                  <div key={idx} className="flex items-center gap-2">
                    <input
                      type="text"
                      placeholder={t("performerNamePlaceholder")}
                      value={tp.name}
                      onChange={(e) =>
                        setTopPerformers((prev) =>
                          prev.map((row, i) => (i === idx ? { ...row, name: e.target.value } : row)),
                        )
                      }
                      className="min-h-12 flex-1 rounded-lg border border-border bg-background px-2.5 text-base"
                    />
                    <input
                      type="text"
                      placeholder={t("performerStatsPlaceholder")}
                      value={tp.note}
                      onChange={(e) =>
                        setTopPerformers((prev) =>
                          prev.map((row, i) => (i === idx ? { ...row, note: e.target.value } : row)),
                        )
                      }
                      className="min-h-12 flex-1 rounded-lg border border-border bg-background px-2.5 text-base"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setTopPerformers((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="p-2 text-muted-foreground hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </details>
        </div>
      )}

      {templateType === "GENERIC_SCORE" && (
        <div className="grid grid-cols-2 gap-3">
          <TouchScoreStepper
            label={`${sideAName} (${scoreUnit})`}
            value={scoreA}
            highlight={liveOutcome.winnerSide === "A"}
            onChange={setScoreA}
          />
          <TouchScoreStepper
            label={`${sideBName} (${scoreUnit})`}
            value={scoreB}
            highlight={liveOutcome.winnerSide === "B"}
            onChange={setScoreB}
          />
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-base font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* Finish first, large and with what is still missing */}
      <div className="space-y-3">
        {askAgain ? (
          <div role="alert" className="space-y-3 rounded-xl border-2 border-primary/40 bg-primary/5 p-4">
            <p className="text-lg font-bold">
              {tFinal("timeUp", { a: sideAName, b: sideBName, score: `${scoreA} – ${scoreB}` })}
            </p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={saving}
                onClick={() => {
                  setAskAgain(false);
                  void handleSubmit("COMPLETED");
                }}
                className="min-h-12 rounded-lg bg-primary px-3 text-base font-bold text-primary-foreground"
              >
                {t("completeMatch")}
              </button>
              <button type="button" onClick={() => setAskAgain(false)} className="min-h-12 rounded-lg border border-border bg-card px-3 text-base font-semibold">
                {tFinal("notYet")}
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            disabled={saving || Boolean(missing)}
            aria-describedby={missing ? "finish-needs" : undefined}
            onClick={() => (byTheClock ? setAskAgain(true) : void handleSubmit("COMPLETED"))}
            className={`inline-flex min-h-14 w-full items-center justify-center gap-2 rounded-xl px-4 text-lg font-bold ${
              missing ? "bg-secondary text-muted-foreground" : "bg-primary text-primary-foreground disabled:opacity-50"
            }`}
          >
            <Check className="h-5 w-5" strokeWidth={3} aria-hidden="true" />
            {t("completeMatch")}
          </button>
        )}
        {missing && (
          <p id="finish-needs" className="rounded-xl bg-secondary p-3 text-base">
            {missing}
          </p>
        )}
        {mayEndEarly &&
          (askEarly ? (
            <div role="alert" className="space-y-3 rounded-xl border-2 border-primary/40 bg-primary/5 p-4">
              <p className="text-lg font-bold">
                {liveOutcome.winnerSide
                  ? t("earlyAsk", { name: liveOutcome.winnerSide === "A" ? sideAName : sideBName, score: liveOutcome.summary })
                  : t("earlyAskLevel", { score: liveOutcome.summary })}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => {
                    setAskEarly(false);
                    void handleSubmit("COMPLETED", { early: true });
                  }}
                  className="min-h-12 rounded-lg bg-primary px-3 text-base font-bold text-primary-foreground"
                >
                  {t("completeMatch")}
                </button>
                <button type="button" onClick={() => setAskEarly(false)} className="min-h-12 rounded-lg border border-border bg-card px-3 text-base font-semibold">
                  {tFinal("notYet")}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              disabled={saving}
              onClick={() => setAskEarly(true)}
              className="min-h-12 w-full rounded-xl border-2 border-primary bg-card px-4 text-base font-bold text-primary"
            >
              {t("finishEarly")}
            </button>
          ))}
        {missing && !leads && templateType === "SETS_POINTS" && <p className="text-base text-muted-foreground">{t("askAdmin")}</p>}
        {!finished && !savesItself && begun && <button
          type="button"
          disabled={saving}
          onClick={() => handleSubmit("IN_PROGRESS")}
          className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold hover:bg-muted"
        >
          <Save className="h-5 w-5" aria-hidden="true" />
          {t("saveDraft")}
        </button>}
        <button
          type="button"
          aria-expanded={askStopped}
          onClick={() => setAskStopped(!askStopped)}
          className="min-h-12 text-left text-base font-semibold text-primary underline underline-offset-4"
        >
          {tFinal("stopped")}
        </button>
        {askStopped && (
          <div className="grid gap-2">
            {(["A", "B"] as const).map((side) => (
              <button
                key={side}
                type="button"
                disabled={saving}
                onClick={() => handleSubmit("WALKOVER", { walkoverSide: side })}
                className="min-h-12 rounded-lg border border-border bg-card px-3 text-base font-semibold hover:border-primary"
              >
                {t("walkoverSide", { name: side === "A" ? sideAName : sideBName })}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* What is seldom needed */}
      <div className="space-y-3 border-t border-border pt-3">
        {templateType === "SETS_POINTS" && sets.length > 1 && (
          <button
            type="button"
            onClick={removeSet}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-destructive hover:text-destructive"
          >
            <Trash2 className="h-5 w-5" aria-hidden="true" />
            {t("removeUnit", { unit: unitLabel, n: activeSetIdx + 1 })}
          </button>
        )}
        <label className="block text-base font-semibold text-muted-foreground">
          {t("notes")}
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-card p-3 font-normal text-foreground"
          />
        </label>
      </div>
    </div>
  );
}
