"use client";

import type { MyAlert } from "@moc-community/api-client";
import { ChevronRight } from "lucide-react";

import { useAlertWords } from "@/components/domain/alerts/alert-lines";
import { Link, usePathname } from "@/i18n/routing";
import { liveJob } from "@/lib/my-alerts";
import { cn } from "@/lib/utils";

/** On every page, while the match this person scores is live: one tap to the points (spec 056). */
export function LiveStrip({ items, width }: { items: readonly MyAlert[] | null; width: string }) {
  const pathname = usePathname();
  const { t, match } = useAlertWords();
  const job = liveJob(items ?? [], pathname);
  return (
    <div role="status">
      {job && (
        <Link
          href={job.url}
          className="block bg-stone-900 text-white hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
        >
          {/* As wide as the page: at the edges of a wide screen nobody sees it. */}
          <span className={cn("mx-auto flex min-h-14 items-center gap-3 px-4 py-2 sm:px-6", width)}>
          <span className="min-w-0 flex-1 leading-5">
            <span className="block text-base">
              {t("stripTitle")}
              {/* The made-up event is not in the schedule, so nobody should look for this match there. */}
              {job.practice && <span className="ml-2 rounded-md bg-white px-2 font-semibold text-stone-900">{t("practice")}</span>}
            </span>
            <strong className="block truncate text-[17px]">{match(job)}</strong>
          </span>
          <span className="inline-flex min-h-10 shrink-0 items-center gap-1 rounded-lg bg-primary px-3 text-base font-bold text-primary-foreground">
            {t("scoreNow")}
            <ChevronRight className="h-5 w-5" aria-hidden="true" />
          </span>
          </span>
        </Link>
      )}
    </div>
  );
}
