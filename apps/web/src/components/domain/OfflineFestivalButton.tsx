"use client";

import { CheckCircle2, CloudDownload, Loader2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import {
  downloadFestivalOffline,
  isFestivalAvailableOffline,
  type OfflineFestivalMeta,
} from "@/lib/events/offline-bundle";

interface OfflineFestivalButtonProps {
  slug: string;
}

export function OfflineFestivalButton({ slug }: OfflineFestivalButtonProps) {
  const t = useTranslations("events");
  const [meta, setMeta] = useState<OfflineFestivalMeta | null>(null);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    void isFestivalAvailableOffline(slug).then(setMeta);
  }, [slug]);

  const handleDownload = async () => {
    setDownloading(true);
    try {
      const saved = await downloadFestivalOffline(slug);
      if (saved) setMeta(saved);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <button
      type="button"
      onClick={handleDownload}
      disabled={downloading}
      className={`inline-flex min-h-12 items-center gap-2 rounded-lg border px-4 py-2 text-base font-semibold transition-colors ${
        meta
          ? "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
          : "border-border bg-card text-foreground hover:border-orange-300 hover:bg-orange-50/50 dark:hover:bg-orange-950/30"
      }`}
    >
      {downloading ? (
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : meta ? (
        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
      ) : (
        <CloudDownload className="h-4 w-4 text-primary" />
      )}
      <span>
        {downloading
          ? t("downloadingOffline")
          : meta
            ? t("availableOffline")
            : t("makeAvailableOffline")}
      </span>
    </button>
  );
}
