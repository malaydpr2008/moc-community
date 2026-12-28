"use client";

import { ArrowLeft, Lock, Play, ShieldAlert } from "lucide-react";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { ScoredByMe } from "@/components/domain/scored-by-me";
import { MatchScorerPanel, type SaveState } from "@/components/domain/MatchScorerPanel";
import { ScoreHead } from "@/components/domain/scoring/score-head";
import { useSync } from "@/components/domain/sync-provider";
import { BackLink } from "@/components/domain/way-back";
import { Link } from "@/i18n/routing";
import { fetchFestivalDetail } from "@/lib/events/api";
import { startWaits } from "@/lib/control";
import { cannotEndLevel } from "@/lib/draw";
import { gameHref } from "@/lib/event-desk";
import { leadsEvent } from "@/lib/leads";
import { NOT_REACHED } from "@/lib/direct-save";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import {
  dismissRejectedMutation,
  enqueueControlAction,
  enqueueMatchMutation,
  generateUuidV4,
  matchAfterRefusal,
  newestMatch,
} from "@/lib/offline/sync-client";
import { usesRally } from "@/lib/rally";
import { CHANGED_MEANWHILE } from "@/lib/seen";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

type SavePayload = {
  score_payload: Record<string, unknown>;
  status: "IN_PROGRESS" | "COMPLETED" | "WALKOVER";
  winner_side: "" | "A" | "B";
  is_draw: boolean;
  notes: string;
};

type PendingOverride = {
  result: SavePayload;
  prevMatch: LocalMatchRecord;
  rejectedMutationId: string;
};

export default function MatchScorerPage() {
  const params = useParams<{ matchId: string }>();
  const matchId = String(params?.matchId ?? "");
  const t = useTranslations("scorer");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const tRefused = useTranslations("control.refused");
  const { session } = useAuth();
  const { sendSave, refreshLocalState, outboxItems } = useSync();

  const [match, showMatch] = useState<LocalMatchRecord | null>(null);
  // Changes go out one after the other, each from the match as the one before left it.
  const latest = useRef<LocalMatchRecord | null>(null);
  const setMatch = useCallback((m: LocalMatchRecord) => {
    latest.current = m;
    showMatch(m);
  }, []);
  const [saveState, setSaveState] = useState<SaveState>("");
  const next = useRef<SavePayload | null>(null);
  const sending = useRef(false);
  const byButton = useRef(false);
  const [moduleLiveStatus, setModuleLiveStatus] = useState<string | null>(null);
  const [isCasual, setIsCasual] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [finishedAt, setFinishedAt] = useState<string | null>(null);
  const [correcting, setCorrecting] = useState(false);
  const [starting, setStarting] = useState(false);
  const [overAlready, setOverAlready] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [lockNotice, setLockNotice] = useState<string | null>(null);
  const [pendingOverride, setPendingOverride] = useState<PendingOverride | null>(null);

  // The form is filled once. What it was filled from is what the person saw, also when a newer copy
  // of the match comes in later. As long as nothing was typed, the form takes the newer one.
  const [filledFrom, showFilledFrom] = useState<LocalMatchRecord | null>(null);
  const seen = useRef<LocalMatchRecord | null>(null);
  const setFilledFrom = useCallback((m: LocalMatchRecord) => {
    seen.current = m;
    showFilledFrom(m);
  }, []);
  const typed = useRef(false);
  const [formRound, setFormRound] = useState(0);
  const fill = useCallback(
    (m: LocalMatchRecord) => {
      setFilledFrom(m);
      typed.current = false;
      setFormRound((n) => n + 1);
    },
    [setFilledFrom],
  );

  const rejectedText = (code: string) =>
    /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
      ? tReq(`syncErrorCode.${code}`)
      : tReq("syncErrorCode.generic");

  // Started here without internet: the copy of the game on this phone does not know it yet.
  const waits = startWaits(outboxItems, matchId);

  useEffect(() => {
    let active = true;
    async function resolveModuleState(rec: LocalMatchRecord) {
      if (rec.is_casual) {
        if (active) {
          setIsCasual(true);
          setModuleLiveStatus("LIVE");
        }
        return;
      }
      if (rec.festival_id) {
        const fest = await localDb.festivals.get(rec.festival_id).catch(() => undefined);
        if (fest?.is_casual_bucket && active) {
          setIsCasual(true);
          setModuleLiveStatus("LIVE");
          return;
        }
      }
      if (rec.module_id) {
        const mod = await localDb.modules.get(rec.module_id).catch(() => undefined);
        if (mod?.live_status && active) {
          setModuleLiveStatus(mod.live_status);
        }
      }
      if ((typeof navigator === "undefined" || navigator.onLine) && rec.festival_slug && rec.module_id) {
        const festRes = await fetchFestivalDetail(rec.festival_slug).catch(() => null);
        if (active && festRes?.ok && festRes.data) {
          const casual = Boolean(festRes.data.is_casual_bucket);
          setIsCasual(casual);
          const found = (festRes.data.modules ?? []).find((m) => m.id === rec.module_id);
          if (found) {
            setModuleLiveStatus(found.live_status ?? null);
          }
        }
      }
    }

    async function load() {
      const cached = await localDb.matches.get(matchId);
      if (active && cached) {
        if (!typed.current) fill(cached);
        setMatch(cached);
        setLoading(false);
        void resolveModuleState(cached);
      }

      if (typeof navigator === "undefined" || navigator.onLine) {
        const rec = (await newestMatch(matchId)) ?? (cached ? undefined : await localDb.matches.get(matchId));
        if (active && rec) {
          if (!typed.current) fill(rec);
          setMatch(rec);
          void resolveModuleState(rec);
        }
      }
      if (active) setLoading(false);
    }
    if (matchId) void load();
    return () => {
      active = false;
    };
    // Once the start has gone out, the game is asked for again.
  }, [matchId, waits, fill, setMatch]);

  useEffect(() => {
    if (!pendingOverride) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        const pending = pendingOverride;
        setPendingOverride(null);
        void dismissRejectedMutation(pending.rejectedMutationId).catch(() => {});
        void localDb.matches.put(pending.prevMatch).catch(() => {});
        setMatch(pending.prevMatch);
        void refreshLocalState();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pendingOverride, refreshLocalState, setMatch]);

  if (loading && !match) {
    return <LoadingBox className="h-64 rounded-xl border border-border bg-card" />;
  }

  if (!match) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-base text-muted-foreground">{t("matchNotFound")}</p>
        <Link href="/work" className="mt-4 inline-flex min-h-12 items-center text-base font-semibold text-primary">
          {t("backToWork")}
        </Link>
      </div>
    );
  }

  const canOverride = leadsEvent(session, match.festival_id);
  const nonLive = !isCasual && !waits && Boolean(moduleLiveStatus && moduleLiveStatus !== "LIVE");
  const leads = leadsEvent(session, match.festival_id);
  const siteAdmin = Boolean(session.is_global_admin) || (session.profile?.roles ?? []).some((r) => r.role === "ADMIN");
  const finished = match.status === "COMPLETED" || match.status === "WALKOVER";
  const lockedForUser = nonLive && !canOverride;
  // Points or balls that were counted one by one are replaced only on purpose, by the button.
  const counted = Boolean(match.score_payload?.rally_setup) || match.score_payload?.mode === "FULL";
  // Who won a game without points is said once, at the end.
  const savesItself = match.status === "IN_PROGRESS" && !nonLive && !counted && match.module_template_type !== "WIN_DRAW_LOSS";
  // Points that are tapped before the start would reach nobody, so the page asks for the start first.
  const notBegun = !isCasual && match.status === "SCHEDULED" && (!waits || starting);
  const asksForStart = notBegun && !overAlready;
  const nonLiveMessage =
    moduleLiveStatus === "COMPLETED" ? tLive("activityEnded") : tLive("activityNotLive");

  /** The same tap as "Start" in Control. Once it has gone out, `load` asks for the match again. */
  const startMatch = async () => {
    setStarting(true);
    setLockNotice(null);
    try {
      const tap = await enqueueControlAction({
        entityId: generateUuidV4(),
        payload: { festival_id: match.festival_id, kind: "START", match_id: match.id, data: {}, made_at: new Date().toISOString() },
        summary: `${match.side_a_name} vs ${match.side_b_name}`,
      });
      await refreshLocalState();
      await sendSave(tap.mutation_id).catch(() => null);
      const left = await localDb.sync_outbox.get(tap.mutation_id);
      if (left) {
        const code = left.status === "REJECTED" ? (left.error_message ?? "").trim() : NOT_REACHED;
        await dismissRejectedMutation(tap.mutation_id).catch(() => {});
        await refreshLocalState();
        setLockNotice(/^[a-z_]+$/.test(code) && tRefused.has(code) ? tRefused(code) : rejectedText(code));
      }
      const now = await newestMatch(match.id);
      if (!now) return;
      fill(now);
      setMatch(now);
      if (!left) setModuleLiveStatus("LIVE");
    } finally {
      setStarting(false);
    }
  };

  const persistScore = async (
    result: SavePayload,
    overrideNotLive = false,
    explicitPrevMatch?: LocalMatchRecord,
    byItself = false,
  ): Promise<SaveState> => {
    if (lockedForUser) {
      setLockNotice(nonLiveMessage);
      return "";
    }
    const prevMatch = explicitPrevMatch ?? latest.current ?? match;
    const shown = seen.current ?? prevMatch;
    if (!byItself) setSaving(true);
    setToast(null);
    setLockNotice(null);
    try {
      const updatedLocal: LocalMatchRecord = {
        ...prevMatch,
        score_payload: result.score_payload,
        status: result.status,
        winner_side: result.winner_side,
        is_draw: result.is_draw,
        notes: result.notes,
      };
      const payload: Record<string, unknown> = {
        score_payload: result.score_payload,
        status: result.status,
        winner_side: result.winner_side,
        is_draw: result.is_draw,
        notes: result.notes,
        ...(overrideNotLive ? { override_not_live: true } : {}),
      };
      const outboxItem = await enqueueMatchMutation({
        entityId: prevMatch.id,
        shown,
        baseVersion: shown.version ?? 1,
        payload,
        localRecord: updatedLocal,
        summary: `${prevMatch.module_name || "Match"}: ${prevMatch.side_a_name} vs ${prevMatch.side_b_name} (${result.status})`,
      });
      // The form stays as it was typed until the server has the score.
      await refreshLocalState();

      await sendSave(outboxItem.mutation_id).catch(() => null);
      const afterOutbox = await localDb.sync_outbox.get(outboxItem.mutation_id);
      if (afterOutbox) {
        const code = afterOutbox.status === "REJECTED" ? (afterOutbox.error_message ?? "").trim() : NOT_REACHED;
        if (code === "activity_not_live_confirm_override") {
          setPendingOverride({
            result,
            prevMatch,
            rejectedMutationId: outboxItem.mutation_id,
          });
          return "";
        }
        await dismissRejectedMutation(outboxItem.mutation_id).catch(() => {});
        const now = await matchAfterRefusal(prevMatch, code);
        if (code === CHANGED_MEANWHILE) fill(now);
        setMatch(now);
        // Without an answer the line below the points says so, beside the button to save again.
        if (!byItself || code !== NOT_REACHED) setLockNotice(code === "activity_not_live" ? nonLiveMessage : rejectedText(code));
        await refreshLocalState();
        return code === CHANGED_MEANWHILE ? "" : "unsaved";
      }
      const refreshed = await localDb.matches.get(prevMatch.id);
      setFilledFrom(refreshed ?? updatedLocal);
      if (!next.current) typed.current = false;
      setMatch(refreshed ?? updatedLocal);
      if (!byItself) {
        setCorrecting(false);
        setToast(t("savedAndSynced"));
      }
      return "saved";
    } finally {
      if (!byItself) setSaving(false);
    }
  };

  /** While one change is on its way, only the newest of the next ones waits for it. */
  const sendChange = async (result: SavePayload) => {
    if (byButton.current) return; // After "Finish" nothing may set the match back to live.
    next.current = result;
    if (sending.current) return;
    sending.current = true;
    setSaveState("saving");
    let state: SaveState = "";
    try {
      while (next.current) {
        const change: SavePayload = next.current;
        next.current = null;
        state = await persistScore(change, false, undefined, true);
        if (state !== "saved") next.current = null;
      }
    } catch {
      state = "unsaved";
    } finally {
      sending.current = false;
      setSaveState(state);
    }
  };

  /** A tap on a button: after the change that is on its way, and instead of the ones that wait. */
  const saveByButton = async (result: SavePayload) => {
    if (byButton.current) return;
    byButton.current = true;
    next.current = null;
    setSaving(true);
    try {
      while (sending.current) await new Promise((go) => window.setTimeout(go, 50));
      const state = await persistScore(result);
      setSaveState(state);
      if (state === "saved" && result.status !== "IN_PROGRESS") setFinishedAt(new Date().toISOString());
    } finally {
      byButton.current = false;
      setSaving(false);
    }
  };

  const confirmOverrideSave = async () => {
    const pending = pendingOverride;
    if (!pending) return;
    setPendingOverride(null);
    await dismissRejectedMutation(pending.rejectedMutationId).catch(() => {});
    await localDb.matches.put(pending.prevMatch).catch(() => {});
    await refreshLocalState();
    await persistScore(pending.result, true, pending.prevMatch);
  };

  const cancelOverrideSave = async () => {
    const pending = pendingOverride;
    if (!pending) return;
    setPendingOverride(null);
    await dismissRejectedMutation(pending.rejectedMutationId).catch(() => {});
    await localDb.matches.put(pending.prevMatch).catch(() => {});
    setMatch(pending.prevMatch);
    await refreshLocalState();
  };

  const showsForm = !asksForStart && !(finished && !isCasual && !(leads && correcting));
  // Points are tapped here. The score and both plus buttons belong on the first screen of a small
  // phone, so the names stand only on their buttons, and what else there is comes below.
  const tapping = showsForm && ["SETS_POINTS", "GENERIC_SCORE"].includes(match.module_template_type || "SETS_POINTS");
  // Spec 017: team games pick each side's playing players first.
  const lineup = (
    <LineupLink
      matchId={match.id}
      registrationIds={[match.side_a_registration_id, match.side_b_registration_id].filter(Boolean).join(",")}
    />
  );

  return (
    <div className={cn("mx-auto max-w-2xl", tapping ? "space-y-3 sm:space-y-5" : "space-y-5")}>
      <ScoreHead
        match={match}
        names={`${match.side_a_name} vs ${match.side_b_name}`}
        tapping={tapping}
        back={
          <BackLink
            href={
              leads && match.festival_slug
                ? `/work/events/${match.festival_slug}/control#matches`
                : match.festival_slug && match.module_slug
                  ? `/events/${match.festival_slug}/activities/${match.module_slug}`
                  : "/work"
            }
            className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" />
            {t("back")}
          </BackLink>
        }
      />

      {((lockedForUser && !asksForStart) || lockNotice) && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <Lock className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{lockNotice || nonLiveMessage}</span>
        </div>
      )}

      {nonLive && canOverride && !lockNotice && !asksForStart && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-bold">{tLive("overrideBadge")}</p>
            <p>{nonLiveMessage}</p>
          </div>
        </div>
      )}

      {!tapping && lineup}

      {/* Spec 018: innings games can fill a full scorecard. */}
      {match.module_template_type === "CRICKET_INNINGS" && <ScorecardLink matchId={match.id} counts={!finished} />}

      {/* Spec 032: point by point, for games that chose it. */}
      {usesRally(match) && !finished && (
        <RallyLink matchId={match.id} replaces={Array.isArray(match.score_payload?.points) && match.score_payload.points.length > 0} />
      )}

      {toast && (
        <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-base font-semibold text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
          {toast}
        </div>
      )}

      {asksForStart && (
        <section className="space-y-3 rounded-xl border border-border bg-card p-4">
          <h2 className="text-lg font-bold">{t("notBegun")}</h2>
          {!usesRally(match) && (
            <>
              <button
                type="button"
                disabled={starting}
                onClick={() => void startMatch()}
                className={`flex min-h-14 w-full items-center justify-center gap-2 rounded-xl px-4 text-lg font-bold disabled:opacity-60 ${
                  match.module_template_type === "CRICKET_INNINGS" ? "border-2 border-primary bg-card text-primary" : "bg-primary text-primary-foreground"
                }`}
              >
                <Play className="h-5 w-5 shrink-0" aria-hidden="true" />
                {t(starting ? "itself.saving" : "start")}
              </button>
              <p className="text-base text-muted-foreground">{t("startThen")}</p>
            </>
          )}
          <button
            type="button"
            disabled={starting}
            onClick={() => setOverAlready(true)}
            className="min-h-12 w-full rounded-xl border border-border bg-card px-4 text-base font-semibold hover:bg-muted"
          >
            {t("overAlready")}
          </button>
        </section>
      )}

      {/* A finished match is opened again by an event admin, not changed by its scorer (spec 057). */}
      {asksForStart ? null : !showsForm ? (
        <div className="space-y-3">
          <p className="break-words rounded-xl bg-muted p-4 text-lg font-bold">
            {t("finishedNow", { summary: String(match.score_payload?.summary ?? "") })}
          </p>
          {leads ? (
            <div className="grid gap-2">
              {match.festival_slug && (
                <Link
                  href={`/work/events/${match.festival_slug}/control#matches`}
                  className="inline-flex min-h-14 items-center justify-center rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground"
                >
                  {t("toMatches")}
                </Link>
              )}
              <button
                type="button"
                onClick={() => setCorrecting(true)}
                className="min-h-12 rounded-xl border border-border bg-card px-4 text-base font-semibold hover:bg-muted"
              >
                {t("correctScore")}
              </button>
              {siteAdmin && match.festival_slug && (
                <Link
                  href={`/work/events/${match.festival_slug}/control#change/${match.id}`}
                  className="inline-flex min-h-12 items-center justify-center rounded-xl border border-border bg-card px-4 text-base font-semibold hover:bg-muted"
                >
                  {t("changeResult")}
                </Link>
              )}
            </div>
          ) : (
            <ScoredByMe at={finishedAt} />
          )}
        </div>
      ) : (
      <div
        className={lockedForUser ? "pointer-events-none opacity-60" : undefined}
        aria-disabled={lockedForUser}
        onClickCapture={() => (typed.current = true)}
        onInputCapture={() => (typed.current = true)}
      >
        <MatchScorerPanel
          key={formRound}
          templateType={match.module_template_type || "SETS_POINTS"}
          templateConfig={match.module_template_config || {}}
          sideAName={match.side_a_name}
          sideBName={match.side_b_name}
          initialPayload={(filledFrom ?? match).score_payload || {}}
          initialNotes={(filledFrom ?? match).notes || ""}
          isKnockout={cannotEndLevel(match)}
          saving={saving || lockedForUser}
          mustBeFinal={!isCasual}
          leads={leads}
          finished={finished}
          savesItself={savesItself}
          begun={!notBegun}
          saveState={saveState}
          rulesHref={siteAdmin && match.festival_slug && match.module_slug ? gameHref(match.festival_slug, match.module_slug, "settings") : undefined}
          onSave={(result, byItself) => (byItself ? sendChange(result) : saveByButton(result))}
        />
      </div>
      )}
      {tapping && lineup}

      {pendingOverride && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="override-score-title"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-border bg-card p-6 shadow-xl">
            <h2 id="override-score-title" className="text-xl font-extrabold text-foreground">
              {tLive("overrideConfirmTitle")}
            </h2>
            <p className="text-base text-muted-foreground">{tLive("overrideConfirmBody")}</p>
            <div className="flex flex-col gap-2 sm:flex-row-reverse">
              <button
                type="button"
                onClick={() => void confirmOverrideSave()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground hover:opacity-95"
              >
                {tLive("overrideConfirmAction")}
              </button>
              <button
                type="button"
                onClick={() => void cancelOverrideSave()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border bg-background px-4 text-base font-semibold hover:bg-muted"
              >
                {tLive("overrideCancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function LineupLink({ matchId, registrationIds }: { matchId: string; registrationIds: string }) {
  const tl = useTranslations("teams.lineup");
  const { lastSyncedAt } = useSync();
  const [isTeam, setIsTeam] = useState(false);
  // On a new phone the match can be here before its players.
  useEffect(() => {
    const ids = registrationIds.split(",").filter(Boolean);
    void localDb.registrations.bulkGet(ids).then((rows) => setIsTeam(rows.some((r) => (r?.team_members?.length ?? 0) > 0)));
  }, [registrationIds, lastSyncedAt]);
  if (!isTeam) return null;
  return (
    <Link
      href={`/work/lineup/${matchId}`}
      className="flex min-h-12 items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-base font-semibold text-primary hover:bg-primary/10"
    >
      {tl("open")}
    </Link>
  );
}

function RallyLink({ matchId, replaces }: { matchId: string; replaces: boolean }) {
  const t = useTranslations("rally");
  return (
    <div className="space-y-2">
      <Link
        href={`/work/score/${matchId}/points`}
        className="flex min-h-14 items-center justify-center rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground"
      >
        {t("open")}
      </Link>
      {replaces && <p className="rounded-lg bg-amber-50 p-3 text-base font-semibold dark:bg-amber-950/40">{t("typingReplaces")}</p>}
    </div>
  );
}

function ScorecardLink({ matchId, counts }: { matchId: string; counts: boolean }) {
  const ts = useTranslations("scorecard");
  const tb = useTranslations("balls");
  return (
    <>
      {counts && (
        <Link
          href={`/work/score/${matchId}/balls`}
          className="flex min-h-14 items-center justify-center rounded-xl bg-primary px-3 text-lg font-bold text-primary-foreground"
        >
          {tb("open")}
        </Link>
      )}
    <Link
      href={`/work/scorecard/${matchId}`}
      className="flex min-h-12 items-center justify-center gap-2 rounded-lg border border-primary/40 bg-primary/5 px-3 text-base font-semibold text-primary hover:bg-primary/10"
    >
      {ts("open")}
    </Link>
    </>
  );
}
