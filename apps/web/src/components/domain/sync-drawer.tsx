"use client";

import * as React from "react";
import { RefreshCw, Wifi, WifiOff, HardDrive, Clock } from "lucide-react";
import { useTranslations } from "next-intl";
import type { HealthStatusResponse } from "@moc-community/api-client";

import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import type { ConnectionStatusState } from "@/hooks/use-connection-status";

interface SyncDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  status: ConnectionStatusState;
  onRefresh: () => void;
  lastApiHealth?: HealthStatusResponse | null;
}

export function SyncDrawer({ open, onOpenChange, status, onRefresh }: SyncDrawerProps) {
  const t = useTranslations("sync");

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent>
        <SheetHeader>
          <SheetTitle>{t("drawerTitle")}</SheetTitle>
          <SheetDescription>{t("drawerDescription")}</SheetDescription>
        </SheetHeader>

        <Separator />

        <div className="space-y-4 text-sm">
          <div className="flex items-center justify-between rounded-xl border border-border bg-background p-3.5">
            <div className="flex items-center gap-2.5">
              {status.is_online ? (
                <Wifi className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <WifiOff className="h-4 w-4 text-stone-500" />
              )}
              <span className="font-medium text-muted-foreground">{t("connectionLabel")}</span>
            </div>
            <span className="font-semibold">
              {status.is_online ? t("onlineValue") : t("offlineValue")}
            </span>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-border bg-background p-3.5">
            <div className="flex items-center gap-2.5">
              <HardDrive className="h-4 w-4 text-primary" />
              <span className="font-medium text-muted-foreground">{t("shellCacheLabel")}</span>
            </div>
            <span className="font-semibold">
              {status.shell_cached ? t("shellCached") : t("shellPending")}
            </span>
          </div>

          <div className="rounded-xl border border-border bg-background p-3.5 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-medium text-muted-foreground">{t("pendingQueueLabel")}</span>
              <span className="font-mono text-xs font-bold tabular-nums">
                {status.pending_count}
              </span>
            </div>
            <p className="text-xs text-muted-foreground">{t("pendingZero")}</p>
          </div>

          {status.last_checked_at && (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Clock className="h-3.5 w-3.5" />
              <span>
                {t("lastChecked")}:{" "}
                <span className="tabular-nums">
                  {new Date(status.last_checked_at).toLocaleTimeString()}
                </span>
              </span>
            </div>
          )}
        </div>

        <div className="mt-auto pt-4">
          <Button type="button" onClick={onRefresh} className="w-full">
            <RefreshCw className="h-4 w-4" />
            {t("refreshButton")}
          </Button>
        </div>
      </SheetContent>
    </Sheet>
  );
}
