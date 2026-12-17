"use client";

import * as React from "react";
import { useTranslations } from "next-intl";

import { cn } from "@/lib/utils";
import type { ConnectionStatusState } from "@/hooks/use-connection-status";

interface SyncStatusPillProps {
  status: ConnectionStatusState;
  onClick: () => void;
}

export function SyncStatusPill({ status, onClick }: SyncStatusPillProps) {
  const t = useTranslations("sync");

  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={t("drawerTitle")}
      className={cn(
        "inline-flex h-11 min-h-11 items-center gap-2 rounded-full border px-3 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        status.is_online
          ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
          : "border-stone-300 bg-stone-100 text-stone-700 hover:bg-stone-200 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-200",
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "h-2 w-2 rounded-full",
          status.is_online ? "bg-emerald-500" : "bg-stone-500",
        )}
      />
      <span className="tabular-nums">{status.is_online ? t("synced") : t("offline")}</span>
    </button>
  );
}
