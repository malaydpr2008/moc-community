"use client";

import { RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";

import { BUTTON, LINE } from "@/components/domain/news/bits";
import { useSync } from "@/components/domain/sync-provider";
import { cn } from "@/lib/utils";

/** News that is still on this phone: it waits for the internet, or the site did not take it. */
export function WaitingNewsList() {
  const t = useTranslations("news");
  const { newsItems, isOnline, retryNews, removeNews } = useSync();
  return newsItems.map((n) => (
    <div key={n.id} className="space-y-2 rounded-xl border border-border bg-card p-3 text-base">
      <p className="break-words font-semibold">{n.title}</p>
      {n.status === "QUEUED" ? (
        <p className="text-muted-foreground">{t("onPhone")}</p>
      ) : (
        <>
          <p className="font-semibold text-destructive">
            {t(t.has(`refused.${n.error}`) ? `refused.${n.error}` : "refused.failed")}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!isOnline}
              onClick={() => void retryNews(n.id)}
              className={cn(BUTTON, LINE, "min-h-12 text-base")}
            >
              <RefreshCw className="h-5 w-5" aria-hidden="true" />
              {t("sendAgain")}
            </button>
            <button
              type="button"
              onClick={() => {
                if (window.confirm(t("confirmDelete"))) void removeNews(n.id);
              }}
              className={cn(BUTTON, LINE, "min-h-12 text-base")}
            >
              {t("delete")}
            </button>
          </div>
        </>
      )}
    </div>
  ));
}
