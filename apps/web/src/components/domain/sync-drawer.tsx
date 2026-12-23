"use client";

import * as React from "react";
import { RefreshCw, Wifi, WifiOff, HardDrive, Clock, Trash2, AlertTriangle, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { HealthStatusResponse } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { WaitingNewsList } from "@/components/domain/news/waiting-news-list";
import { useSync } from "@/components/domain/sync-provider";
import {
  downloadFestivalOffline,
  listOfflineFestivals,
  removeOfflineFestival,
  type OfflineFestivalMeta,
} from "@/lib/events/offline-bundle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { ENTRY_PLAYER } from "@/lib/entry-players";
import { pickField } from "@/lib/pick";

interface SyncDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  lastApiHealth?: HealthStatusResponse | null;
}

export function SyncDrawer({ open, onOpenChange }: SyncDrawerProps) {
  const t = useTranslations("sync");
  const tReply = useTranslations("replyErrorCode");
  const tLineup = useTranslations("teams.lineup");
  const locale = useLocale();
  const {
    isOnline,
    shellCached,
    isSyncing,
    authExpired,
    outboxItems,
    newsItems,
    pendingCount,
    lastSyncedAt,
    syncNow,
    refreshOfflineCache,
    clearLocalCache,
    dismissRejected,
    retryRejected,
  } = useSync();

  const [clearNotice, setClearNotice] = React.useState<string | null>(null);
  const [offlineFestivals, setOfflineFestivals] = React.useState<OfflineFestivalMeta[]>([]);
  const [refreshingSlug, setRefreshingSlug] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (open) {
      void listOfflineFestivals().then(setOfflineFestivals);
    }
  }, [open]);

  const handleRefreshFestival = async (slug: string) => {
    setRefreshingSlug(slug);
    await downloadFestivalOffline(slug);
    setOfflineFestivals(await listOfflineFestivals());
    setRefreshingSlug(null);
  };

  const handleRemoveFestival = async (slug: string) => {
    await removeOfflineFestival(slug);
    setOfflineFestivals(await listOfflineFestivals());
  };

  const handleClearCache = async () => {
    setClearNotice(null);
    const res = await clearLocalCache();
    if (!res.cleared) {
      setClearNotice(t("clearBlockedPending"));
    } else {
      setClearNotice(t("cacheCleared"));
    }
  };

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="overflow-y-auto">
        <SheetHeader>
          <SheetTitle>{t("drawerTitle")}</SheetTitle>
          <SheetDescription>{t("drawerDescription")}</SheetDescription>
        </SheetHeader>

        <Separator />

        {authExpired && (
          <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100 space-y-2">
            <div className="flex items-center gap-2 font-bold">
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{t("authExpiredTitle")}</span>
            </div>
            <p>{t("authExpiredBody")}</p>
            <Button asChild size="sm" onClick={() => onOpenChange(false)}>
              <Link href="/auth/login">{t("signInToSync")}</Link>
            </Button>
          </div>
        )}

        <div className="space-y-3 text-base">
          <div className="flex items-center justify-between rounded-xl border border-border bg-background p-3">
            <div className="flex items-center gap-2">
              {isOnline ? (
                <Wifi className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <WifiOff className="h-4 w-4 text-stone-500" />
              )}
              <span className="text-base font-medium text-muted-foreground">
                {t("connectionLabel")}
              </span>
            </div>
            <span className="text-base font-semibold">
              {isOnline ? t("onlineValue") : t("offlineValue")}
            </span>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-border bg-background p-3">
            <div className="flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-primary" />
              <span className="text-base font-medium text-muted-foreground">
                {t("shellCacheLabel")}
              </span>
            </div>
            <span className="text-base font-semibold tabular-nums">
              {shellCached ? t("shellCached") : t("shellPending")}
            </span>
          </div>

          {lastSyncedAt && (
            <div className="flex items-center gap-2 text-base text-muted-foreground">
              <Clock className="h-5 w-5" />
              <span>
                {t("lastChecked")}:{" "}
                <span className="tabular-nums">
                  {new Date(lastSyncedAt).toLocaleTimeString()}
                </span>
              </span>
            </div>
          )}

          {/* Outbox Queue */}
          <div className="rounded-xl border border-border bg-background p-3 space-y-2">
            <div className="flex items-center justify-between text-base">
              <span className="font-bold">{t("pendingQueueLabel")}</span>
              <span className="font-mono font-bold tabular-nums">{pendingCount}</span>
            </div>

            {outboxItems.length + newsItems.length === 0 ? (
              <p className="text-base text-muted-foreground">{t("pendingEmpty")}</p>
            ) : (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                <WaitingNewsList />
                {outboxItems.map((item) => (
                  <div
                    key={item.mutation_id}
                    className="flex items-start justify-between gap-2 rounded-lg border border-border bg-card p-2.5 text-base"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex items-center gap-1.5">
                        <Badge
                          variant={item.status === "REJECTED" ? "default" : "preview"}
                          className={
                            item.status === "REJECTED"
                              ? "bg-rose-600 text-white"
                              : ""
                          }
                        >
                          {item.status}
                        </Badge>
                        <span className="truncate font-semibold">{item.summary}</span>
                      </div>
                      {item.error_message && (
                        <p className="text-base text-rose-600 dark:text-rose-400">
                          {item.entity_type === ENTRY_PLAYER && tLineup.has(`addProblem.${item.error_message}`)
                            ? tLineup(`addProblem.${item.error_message}`)
                            : item.error_message === "lists_locked"
                              ? tReply("lists_locked")
                              : item.error_message}
                        </p>
                      )}
                    </div>
                    {item.status === "REJECTED" && (
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          disabled={!isOnline || isSyncing}
                          onClick={() => void retryRejected(item.mutation_id)}
                          aria-label={t("retryItem")}
                          title={t("retryItem")}
                          className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-primary hover:bg-secondary disabled:opacity-40"
                        >
                          <RefreshCw className="h-5 w-5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void dismissRejected(item.mutation_id)}
                          aria-label={t("dismissItem")}
                          title={t("dismissItem")}
                          className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground"
                        >
                          <X className="h-5 w-5" />
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {clearNotice && (
            <p className="rounded-lg border border-border bg-secondary px-3 py-2 text-base">
              {clearNotice}
            </p>
          )}

          {/* Offline Festivals */}
          <div className="rounded-xl border border-border bg-background p-3 space-y-2">
            <div className="flex items-center justify-between text-base">
              <span className="font-bold">{t("offlineFestivalsLabel")}</span>
              <span className="font-mono font-bold tabular-nums">{offlineFestivals.length}</span>
            </div>
            {offlineFestivals.length === 0 ? (
              <p className="text-base text-muted-foreground">{t("offlineFestivalsEmpty")}</p>
            ) : (
              <div className="space-y-2">
                {offlineFestivals.map((fest) => (
                  <div
                    key={fest.slug}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border bg-card p-2 text-base"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-semibold">{pickField(locale, fest, "title")}</div>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={!isOnline || refreshingSlug === fest.slug}
                        onClick={() => void handleRefreshFestival(fest.slug)}
                        aria-label={t("refreshCacheButton")}
                        className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground disabled:opacity-40"
                      >
                        <RefreshCw
                          className={`h-5 w-5 ${refreshingSlug === fest.slug ? "animate-spin" : ""}`}
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleRemoveFestival(fest.slug)}
                        aria-label={t("clearCacheButton")}
                        className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-rose-600"
                      >
                        <Trash2 className="h-5 w-5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="mt-auto space-y-2 pt-4">
          <Button
            type="button"
            onClick={() => void syncNow()}
            disabled={!isOnline || isSyncing}
            className="w-full"
          >
            <RefreshCw className={`h-4 w-4 ${isSyncing ? "animate-spin" : ""}`} />
            {isSyncing ? t("syncing") : t("syncNowButton")}
          </Button>
          <div className="grid grid-cols-2 gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void refreshOfflineCache()}
              disabled={!isOnline || isSyncing}
            >
              {t("refreshCacheButton")}
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={handleClearCache}>
              <Trash2 className="h-5 w-5" />
              {t("clearCacheButton")}
            </Button>
          </div>
        </div>
      </SheetContent>
    </Sheet>
  );
}
