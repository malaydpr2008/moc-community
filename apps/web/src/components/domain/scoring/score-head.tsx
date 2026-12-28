"use client";

import { useLocale } from "next-intl";
import { Fragment, type ReactNode } from "react";

import type { LocalMatchRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/**
 * The head of a page on which a match is scored. While somebody taps, the score and the buttons belong
 * on the first screen of a small phone: what is played stands beside the way back, and the names, which
 * are on the buttons, are only read out there.
 */
export function ScoreHead({
  back,
  match,
  names,
  tapping,
}: {
  back: ReactNode;
  match: LocalMatchRecord;
  names: string;
  tapping: boolean;
}) {
  const locale = useLocale();
  const about = (["module_name", "category_name", "round_label"] as const).map((key) => pickField(locale, match, key));
  const court = match.court_or_table;
  return (
    <>
      <div className={cn("flex items-center justify-between gap-3", tapping && "-mt-3 sm:mt-0")}>
        {back}
        {tapping ? (
          <p className="min-w-0 break-words text-right text-base leading-5 text-muted-foreground">
            {/* A part breaks only when it is longer than a line, so that the number of a court stays with its word. */}
            {[...about, court].filter(Boolean).map((part, i, all) => (
              <Fragment key={i}>
                <span className="inline-block max-w-full">
                  {part}
                  {i < all.length - 1 && " ·"}
                </span>{" "}
              </Fragment>
            ))}
          </p>
        ) : (
          court && <span className="min-w-0 break-words rounded-full bg-muted px-3 py-1 text-base font-bold">{court}</span>
        )}
      </div>
      <div className={cn(tapping && "sr-only sm:not-sr-only")}>
        {!tapping && <p className="text-base font-semibold text-primary">{about.filter(Boolean).join(" · ")}</p>}
        <h1 className="break-words font-heading text-2xl font-extrabold text-foreground">{names}</h1>
      </div>
    </>
  );
}
