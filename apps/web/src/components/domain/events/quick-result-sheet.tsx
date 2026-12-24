"use client";

import type { AuthSession } from "@moc-community/api-client";
import { CheckCircle2, Clock, Flag, Lock, MapPin, RotateCcw, ShieldAlert, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { useSync } from "@/components/domain/sync-provider";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { sideName } from "@/lib/draw";
import { toLocalInput } from "@/lib/entries";
import { fetchFestivalDetail } from "@/lib/events/api";
import { NOT_REACHED } from "@/lib/direct-save";
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { applyLocalKnockoutAdvance } from "@/lib/knockout-local";
import {
  dismissRejectedMutation,
  enqueueMatchMutation,
  matchAfterRefusal,
} from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";
import { usesRally } from "@/lib/rally";
import { CHANGED_MEANWHILE } from "@/lib/seen";

type QuickOutcome = "A" | "B" | "DRAW" | "WALKOVER_A" | "WALKOVER_B" | "SCHEDULED";

function canOverrideNotLive(session: AuthSession, festivalId?: string | null): boolean {
  if (session.is_global_admin) return true;
  const roles = session.profile?.roles ?? [];
  return roles.some(
    (r) =>
      r.role === "ADMIN" ||
      (r.role === "ORGANIZER" &&
        (!r.scope_festival_id || !festivalId || String(r.scope_festival_id) === String(festivalId))),
  );
}

/**
 * Spec 022 US3 / FR-005: offline-first inline Win / Lose / Draw quick-result sheet
 * for all non-innings games. Writes locally to IndexedDB + sync_outbox first, then syncs.
 */
export function QuickResultSheet({
  match: given,
  allowDraw,
  canClear = true,
  onOpenChange,
  onSaved,
}: {
  match: LocalMatchRecord | null;
  allowDraw: boolean;
  canClear?: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void | Promise<void>;
}) {
  const t = useTranslations("quickResult");
  const tRally = useTranslations("rally");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const locale = useLocale();
  const { session } = useAuth();
  const { syncNow, refreshLocalState } = useSync();

  // Somebody else changed this match while the sheet was open: then their copy is shown.
  const [newer, setNewer] = useState<LocalMatchRecord | null>(null);
  const match = newer && given && newer.id === given.id && (newer.version ?? 0) > (given.version ?? 0) ? newer : given;
  const keepError = useRef(false);

  const [outcome, setOutcome] = useState<QuickOutcome>("SCHEDULED");
  const [note, setNote] = useState("");
  const [court, setCourt] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [moduleLiveStatus, setModuleLiveStatus] = useState<string | null>(null);
  const [isCasual, setIsCasual] = useState(false);
  const [lockNotice, setLockNotice] = useState<string | null>(null);
  const [pendingOverride, setPendingOverride] = useState<{
    chosen: QuickOutcome;
    prevMatch: LocalMatchRecord;
    rejectedMutationId: string;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (!match) return;
    if (keepError.current) keepError.current = false;
    else setError(null);
    setToast(null);
    setLockNotice(null);
    setPendingOverride(null);
    setModuleLiveStatus(null);
    setIsCasual(Boolean(match.is_casual));
    if (match.status === "WALKOVER" && match.winner_side === "A") setOutcome("WALKOVER_A");
    else if (match.status === "WALKOVER" && match.winner_side === "B") setOutcome("WALKOVER_B");
    else if (match.status === "COMPLETED" && match.is_draw) setOutcome("DRAW");
    else if (match.status === "COMPLETED" && match.winner_side === "A") setOutcome("A");
    else if (match.status === "COMPLETED" && match.winner_side === "B") setOutcome("B");
    else setOutcome("SCHEDULED");

    const summary = String(match.score_payload?.summary ?? "");
    setNote(summary);
    setCourt(match.court_or_table ?? "");
    setScheduledAt(toLocalInput(match.scheduled_at));

    let active = true;
    async function loadModuleState(m: LocalMatchRecord) {
      if (m.is_casual) {
        if (active) setModuleLiveStatus("LIVE");
        return;
      }
      if (m.festival_id) {
        const fest = await localDb.festivals.get(m.festival_id).catch(() => undefined);
        if (fest?.is_casual_bucket && active) {
          setIsCasual(true);
          setModuleLiveStatus("LIVE");
          return;
        }
      }
      if (m.module_id) {
        const mod = await localDb.modules.get(m.module_id).catch(() => undefined);
        if (mod?.live_status && active) setModuleLiveStatus(mod.live_status);
      }
      if ((typeof navigator === "undefined" || navigator.onLine) && m.festival_slug && m.module_id) {
        const festRes = await fetchFestivalDetail(m.festival_slug).catch(() => null);
        if (active && festRes?.ok && festRes.data) {
          setIsCasual(Boolean(festRes.data.is_casual_bucket));
          const found = (festRes.data.modules ?? []).find((x) => x.id === m.module_id);
          if (found) setModuleLiveStatus(found.live_status ?? null);
        }
      }
    }
    void loadModuleState(match);
    return () => {
      active = false;
    };
  }, [match]);

  if (!match) return null;

  const sideA = sideName(match.side_a_name, locale);
  const sideB = sideName(match.side_b_name, locale);
  const isAlreadyDecided = match.status === "COMPLETED" || match.status === "WALKOVER";
  const canOverride = canOverrideNotLive(session, match.festival_id);
  const nonLive = !isCasual && Boolean(moduleLiveStatus && moduleLiveStatus !== "LIVE");
  const lockedForUser = nonLive && !canOverride;
  const nonLiveMessage =
    moduleLiveStatus === "COMPLETED" ? tLive("activityEnded") : tLive("activityNotLive");

  const persist = async (chosen: QuickOutcome, overrideNotLive = false) => {
    if (lockedForUser) {
      setLockNotice(nonLiveMessage);
      return;
    }
    const prevMatch = match;
    setBusy(true);
    setError(null);
    setToast(null);
    setLockNotice(null);
    try {
      const cleanNote = note.trim().slice(0, 120);
      const isoTime = scheduledAt ? new Date(scheduledAt).toISOString() : null;

      let status: LocalMatchRecord["status"] = "SCHEDULED";
      let winner_side: "" | "A" | "B" = "";
      let is_draw = false;
      let summary = cleanNote;

      if (chosen === "A" || chosen === "B") {
        status = "COMPLETED";
        winner_side = chosen;
        if (!summary) summary = `${chosen === "A" ? sideA : sideB} won`;
      } else if (chosen === "DRAW") {
        status = "COMPLETED";
        is_draw = true;
        if (!summary) summary = "Draw";
      } else if (chosen === "WALKOVER_A" || chosen === "WALKOVER_B") {
        status = "WALKOVER";
        winner_side = chosen === "WALKOVER_A" ? "A" : "B";
        if (!summary) summary = `Walkover — ${winner_side === "A" ? sideA : sideB}`;
      } else {
        status = "SCHEDULED";
        summary = "";
      }

      const score_payload: Record<string, unknown> =
        status === "SCHEDULED"
          ? { quick: true }
          : { quick: true, ...(summary ? { summary } : {}) };

      const payload: Record<string, unknown> = {
        status,
        winner_side,
        is_draw,
        score_payload,
        court_or_table: court.trim(),
        scheduled_at: isoTime,
        ...(overrideNotLive ? { override_not_live: true } : {}),
      };

      const localRecord: LocalMatchRecord = {
        ...match,
        status,
        winner_side,
        is_draw,
        score_payload,
        court_or_table: court.trim(),
        scheduled_at: isoTime,
      };

      const outboxItem = await enqueueMatchMutation({
        entityId: match.id,
        shown: match,
        baseVersion: match.version ?? 1,
        payload,
        localRecord,
        summary: `${sideA} vs ${sideB} (${status})`,
      });
      await refreshLocalState();
      await syncNow().catch(() => null);
      const afterOutbox = await localDb.sync_outbox.get(outboxItem.mutation_id);
      if (afterOutbox) {
        const code = afterOutbox.status === "REJECTED" ? (afterOutbox.error_message ?? "").trim() : NOT_REACHED;
        if (code === "activity_not_live_confirm_override") {
          setPendingOverride({
            chosen,
            prevMatch,
            rejectedMutationId: outboxItem.mutation_id,
          });
          return;
        }
        await dismissRejectedMutation(outboxItem.mutation_id).catch(() => {});
        const now = await matchAfterRefusal(prevMatch, code);
        if (code === CHANGED_MEANWHILE && now !== prevMatch) {
          keepError.current = true;
          setNewer(now);
        }
        if (code === "activity_not_live") {
          setLockNotice(nonLiveMessage);
        } else {
          const msg =
            /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
              ? tReq(`syncErrorCode.${code}`)
              : tReq("syncErrorCode.generic");
          setError(msg);
        }
        await refreshLocalState();
        return;
      }
      setToast(t("savedSynced"));
      if (match.next_match_id && match.next_match_slot) {
        const nextRow = await localDb.matches.get(match.next_match_id).catch(() => undefined);
        const updatedNext = applyLocalKnockoutAdvance(localRecord, nextRow);
        if (updatedNext) {
          await localDb.matches.put(updatedNext).catch(() => {});
        }
      }
      await onSaved();
      onOpenChange(false);
    } catch {
      setError(t("saveError"));
    } finally {
      setBusy(false);
    }
  };

  const confirmOverride = async () => {
    const p = pendingOverride;
    if (!p) return;
    setPendingOverride(null);
    await dismissRejectedMutation(p.rejectedMutationId).catch(() => {});
    await refreshLocalState();
    await persist(p.chosen, true);
  };

  const cancelOverride = async () => {
    const p = pendingOverride;
    if (!p) return;
    setPendingOverride(null);
    await dismissRejectedMutation(p.rejectedMutationId).catch(() => {});
    await localDb.matches.put(p.prevMatch).catch(() => {});
    await refreshLocalState();
  };

  return (
    <Sheet open={Boolean(match)} onOpenChange={onOpenChange}>
      <SheetContent className="overflow-y-auto">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2">
            <Trophy className="h-5 w-5 text-primary" />
            {t("title")}
          </SheetTitle>
          <SheetDescription>
            {match.round_label} · {sideA} vs {sideB}
          </SheetDescription>
        </SheetHeader>

        <div className="mt-4 space-y-4">
          {/* Spec 032: point by point, for games that chose it. */}
          {usesRally(match) && match.status !== "COMPLETED" && match.status !== "WALKOVER" && (
            <Link
              href={`/work/score/${match.id}/points`}
              className="flex min-h-14 items-center justify-center rounded-xl bg-primary px-4 text-lg font-bold text-primary-foreground"
            >
              {tRally("open")}
            </Link>
          )}
          {Array.isArray(match.score_payload?.points) && match.score_payload.points.length > 0 && (
            <p className="rounded-lg bg-amber-50 p-3 text-base font-semibold dark:bg-amber-950/40">{tRally("typingReplaces")}</p>
          )}
          {(lockedForUser || lockNotice) && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border-2 border-amber-400 bg-amber-50 p-3.5 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
            >
              <Lock className="mt-0.5 h-5 w-5 shrink-0" />
              <span>{lockNotice || nonLiveMessage}</span>
            </div>
          )}

          {nonLive && canOverride && !lockNotice && !pendingOverride && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50/70 p-3.5 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-bold">{tLive("overrideBadge")}</p>
                <p>{nonLiveMessage}</p>
              </div>
            </div>
          )}

          {pendingOverride && (
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="override-quick-title"
              className="space-y-3 rounded-xl border-2 border-primary bg-primary/5 p-4"
            >
              <p id="override-quick-title" className="text-base font-extrabold text-foreground">
                {tLive("overrideConfirmTitle")}
              </p>
              <p className="text-base text-muted-foreground">{tLive("overrideConfirmBody")}</p>
              <div className="flex flex-col gap-2 sm:flex-row-reverse">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void confirmOverride()}
                  className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
                >
                  {tLive("overrideConfirmAction")}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void cancelOverride()}
                  className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border bg-background px-4 text-base font-semibold disabled:opacity-50"
                >
                  {tLive("overrideCancel")}
                </button>
              </div>
            </div>
          )}

          {/* Primary winner buttons */}
          <div className="space-y-2">
            <p className="text-sm font-semibold">{t("whoWon")}</p>
            <div className="grid gap-2">
              <button
                type="button"
                aria-pressed={outcome === "A"}
                onClick={() => setOutcome("A")}
                className={cn(
                  "flex min-h-14 items-center justify-between gap-2 rounded-xl border px-4 text-left text-base font-bold transition-colors",
                  outcome === "A"
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card hover:border-primary",
                )}
              >
                <span className="truncate">{t("sideWon", { name: sideA })}</span>
                <CheckCircle2 className="h-5 w-5 shrink-0" />
              </button>

              <button
                type="button"
                aria-pressed={outcome === "B"}
                onClick={() => setOutcome("B")}
                className={cn(
                  "flex min-h-14 items-center justify-between gap-2 rounded-xl border px-4 text-left text-base font-bold transition-colors",
                  outcome === "B"
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card hover:border-primary",
                )}
              >
                <span className="truncate">{t("sideWon", { name: sideB })}</span>
                <CheckCircle2 className="h-5 w-5 shrink-0" />
              </button>

              {allowDraw && (
                <button
                  type="button"
                  aria-pressed={outcome === "DRAW"}
                  onClick={() => setOutcome("DRAW")}
                  className={cn(
                    "flex min-h-12 items-center justify-center rounded-xl border px-4 text-base font-semibold transition-colors",
                    outcome === "DRAW"
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-card hover:border-primary",
                  )}
                >
                  {t("draw")}
                </button>
              )}
            </div>
          </div>

          {/* Walkover buttons */}
          <div className="space-y-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              <Flag className="h-3.5 w-3.5" />
              {t("walkoverTitle")}
            </p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                aria-pressed={outcome === "WALKOVER_A"}
                onClick={() => setOutcome("WALKOVER_A")}
                className={cn(
                  "min-h-12 truncate rounded-lg border px-3 text-sm font-semibold",
                  outcome === "WALKOVER_A"
                    ? "border-amber-600 bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
                    : "border-border bg-background",
                )}
              >
                {t("walkoverTo", { name: sideA })}
              </button>
              <button
                type="button"
                aria-pressed={outcome === "WALKOVER_B"}
                onClick={() => setOutcome("WALKOVER_B")}
                className={cn(
                  "min-h-12 truncate rounded-lg border px-3 text-sm font-semibold",
                  outcome === "WALKOVER_B"
                    ? "border-amber-600 bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
                    : "border-border bg-background",
                )}
              >
                {t("walkoverTo", { name: sideB })}
              </button>
            </div>
          </div>

          {/* Optional score note & match info (time / court) */}
          <label className="block space-y-1">
            <span className="text-sm font-semibold">{t("scoreNote")}</span>
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={t("scoreNoteHint")}
              maxLength={120}
              className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
            />
          </label>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="flex items-center gap-1.5 text-sm font-semibold">
                <MapPin className="h-4 w-4 text-muted-foreground" />
                {t("court")}
              </span>
              <input
                value={court}
                onChange={(e) => setCourt(e.target.value)}
                placeholder={t("courtHint")}
                maxLength={64}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>

            <label className="block space-y-1">
              <span className="flex items-center gap-1.5 text-sm font-semibold">
                <Clock className="h-4 w-4 text-muted-foreground" />
                {t("time")}
              </span>
              <input
                type="datetime-local"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
          </div>

          {error && (
            <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-sm font-semibold text-destructive">
              {error}
            </p>
          )}
          {toast && (
            <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-sm font-semibold text-emerald-900">
              {toast}
            </p>
          )}

          <div className="flex flex-col gap-2 pt-2">
            <button
              type="button"
              disabled={busy || lockedForUser || Boolean(pendingOverride)}
              onClick={() => void persist(outcome, false)}
              className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50"
            >
              {outcome === "SCHEDULED" ? t("saveInfoOnly") : t("saveResult")}
            </button>

            {isAlreadyDecided && (
              <button
                type="button"
                disabled={busy || !canClear || lockedForUser || Boolean(pendingOverride)}
                onClick={() => void persist("SCHEDULED", false)}
                className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-sm font-semibold text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-50"
              >
                <RotateCcw className="h-4 w-4" />
                {canClear ? t("clearResult") : t("clearBlocked")}
              </button>
            )}
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
