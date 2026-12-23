"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { cn } from "@/lib/utils";

/** After this long without an answer the page says so. Slow mobile internet still gets its time. */
const LATE_MS = 10_000;

/**
 * The grey box shown while something loads. It never stays silent for good: when nothing comes, it
 * says so and offers to load the page again.
 */
export function LoadingBox({ className }: { className: string }) {
  const t = useTranslations("loading");
  const [late, setLate] = React.useState(false);
  React.useEffect(() => {
    const timer = setTimeout(() => setLate(true), LATE_MS);
    return () => clearTimeout(timer);
  }, []);
  if (!late) return <div aria-busy="true" className={cn("animate-pulse", className)} />;
  return (
    <div role="status" className="space-y-3 rounded-xl bg-secondary p-5 text-base">
      <p>{t("late")}</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="inline-flex min-h-12 items-center rounded-lg border border-border bg-background px-4 font-semibold hover:border-primary"
      >
        {t("again")}
      </button>
    </div>
  );
}
