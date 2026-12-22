"use client";

import * as React from "react";
import { useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import { useSync } from "@/components/domain/sync-provider";

interface SyncStatusPillProps {
  onClick: () => void;
}

export function SyncStatusPill({ onClick }: SyncStatusPillProps) {
  const t = useTranslations("sync");
  const { isOnline, pendingCount, openConflictsCount, isSyncing } = useSync();

  let pillClass =
    "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300";
  let dotClass = "bg-emerald-500";
  let label = t("synced");

  if (!isOnline) {
    pillClass =
      "border-stone-300 bg-stone-100 text-stone-700 hover:bg-stone-200 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-200";
    dotClass = "bg-stone-500";
    label = pendingCount > 0 ? `${t("offline")} (${pendingCount})` : t("offline");
  } else if (pendingCount > 0 || isSyncing) {
    pillClass =
      "border-amber-200 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300";
    dotClass = "bg-amber-500 animate-pulse";
    label = isSyncing ? t("syncing") : `${t("pending")} (${pendingCount})`;
  }

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={onClick}
        aria-label={t("drawerTitle")}
        className={cn(
          "inline-flex h-12 min-w-12 items-center justify-center gap-2 rounded-full border px-3 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          pillClass,
        )}
      >
        <span aria-hidden="true" className={cn("h-2.5 w-2.5 rounded-full", dotClass)} />
        {/* On a phone the event's name needs the room: a dot, and the number that waits. */}
        <span className="hidden tabular-nums sm:inline">{label}</span>
        {pendingCount > 0 && <span className="tabular-nums sm:hidden">{pendingCount}</span>}
      </button>

      {openConflictsCount > 0 && (
        <Link
          href="/work/conflicts"
          aria-label={t("conflictsBadgeLabel")}
          className="inline-flex h-12 items-center rounded-full bg-rose-600 px-3 text-base font-bold text-white tabular-nums hover:bg-rose-700"
        >
          ▲ {openConflictsCount}
        </Link>
      )}
    </div>
  );
}
