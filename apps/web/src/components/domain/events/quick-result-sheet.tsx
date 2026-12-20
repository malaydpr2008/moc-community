"use client";

import { CheckCircle2, Clock, Flag, MapPin, RotateCcw, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";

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
import { localDb, type LocalMatchRecord } from "@/lib/offline/db";
import { applyLocalKnockoutAdvance } from "@/lib/knockout-local";
import { enqueueMatchMutation } from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";

type QuickOutcome = "A" | "B" | "DRAW" | "WALKOVER_A" | "WALKOVER_B" | "SCHEDULED";

/**
 * Spec 022 US3 / FR-005: offline-first inline Win / Lose / Draw quick-result sheet
 * for all non-innings games. Writes locally to IndexedDB + sync_outbox first, then syncs.
 */
export function QuickResultSheet({
  match,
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
  const locale = useLocale();
  const { isOnline, syncNow, refreshLocalState } = useSync();

  const [outcome, setOutcome] = useState<QuickOutcome>("SCHEDULED");
  const [note, setNote] = useState("");
  const [court, setCourt] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (!match) return;
    setError(null);
    setToast(null);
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
  }, [match]);

  if (!match) return null;

  const sideA = sideName(match.side_a_name, locale);
  const sideB = sideName(match.side_b_name, locale);
  const isAlreadyDecided = match.status === "COMPLETED" || match.status === "WALKOVER";

  const persist = async (chosen: QuickOutcome) => {
    setBusy(true);
    setError(null);
    setToast(null);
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

      await enqueueMatchMutation({
        entityId: match.id,
        baseVersion: match.version ?? 1,
        payload,
        localRecord,
        summary: `${sideA} vs ${sideB} (${status})`,
      });
      if (match.next_match_id && match.next_match_slot) {
        const nextRow = await localDb.matches.get(match.next_match_id).catch(() => undefined);
        const updatedNext = applyLocalKnockoutAdvance(localRecord, nextRow);
        if (updatedNext) {
          await localDb.matches.put(updatedNext).catch(() => {});
        }
      }
      await refreshLocalState();
      if (isOnline) {
        await syncNow();
        setToast(t("savedSynced"));
      } else {
        setToast(t("savedOffline"));
      }
      await onSaved();
      onOpenChange(false);
    } catch {
      setError(t("saveError"));
    } finally {
      setBusy(false);
    }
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
              disabled={busy}
              onClick={() => void persist(outcome)}
              className="inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50"
            >
              {outcome === "SCHEDULED" ? t("saveInfoOnly") : t("saveResult")}
            </button>

            {isAlreadyDecided && (
              <button
                type="button"
                disabled={busy || !canClear}
                onClick={() => void persist("SCHEDULED")}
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
