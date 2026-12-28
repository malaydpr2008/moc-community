"use client";

import { useTranslations } from "next-intl";
import * as React from "react";

import { SearchBox } from "@/components/domain/search-box";
import { byRank, RANKS, rankIsFull, type PlaceRow } from "@/lib/places";
import { cn } from "@/lib/utils";

export interface PlaceName {
  id: string;
  name: string;
  sub?: string;
}

/** From so many names on a search field helps. */
const MANY = 8;

/** The names of a game that nobody counts, each with 1, 2 and 3 beside it (spec 081). */
export function PlacesList({ names, rows, onTap }: { names: readonly PlaceName[]; rows: readonly PlaceRow[]; onTap: (id: string, rank: number) => void }) {
  const t = useTranslations("places");
  const [text, setText] = React.useState("");
  const wanted = text.trim().toLocaleLowerCase();
  const shown = names.filter((n) => !wanted || `${n.name} ${n.sub ?? ""}`.toLocaleLowerCase().includes(wanted));
  return (
    <div className="space-y-2">
      {names.length > MANY && <SearchBox label={t("find")} value={text} onChange={setText} />}
      <ul className="divide-y divide-border border-y border-border">
        {shown.map((n) => {
          const mine = rows.find((r) => r.id === n.id)?.rank;
          return (
            <li key={n.id} className="flex items-center gap-3 py-2">
              <div className="min-w-0 flex-1">
                <strong className="block break-words text-[17px] leading-6">{n.name}</strong>
                {n.sub && <span className="block break-words text-muted-foreground">{n.sub}</span>}
              </div>
              <div role="group" aria-label={n.name} className="flex shrink-0 gap-1.5">
                {RANKS.map((rank) => (
                  <button
                    key={rank}
                    type="button"
                    aria-pressed={mine === rank}
                    aria-label={t("give", { place: t(`rank.${rank}`), name: n.name })}
                    disabled={mine !== rank && rankIsFull(rows, rank)}
                    onClick={() => onTap(n.id, rank)}
                    className={cn(
                      "h-12 w-12 rounded-[10px] border text-lg font-bold tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-40",
                      mine === rank ? "border-foreground bg-foreground text-background" : "border-stone-400 bg-card dark:border-stone-600",
                    )}
                  >
                    {rank}
                  </button>
                ))}
              </div>
            </li>
          );
        })}
        {shown.length === 0 && <li className="py-3 text-muted-foreground">{t("notFound")}</li>}
      </ul>
    </div>
  );
}

/** "1 Asha, 2 Bela, 3 Chand": what is chosen, in one line. */
export function PlacesLine({ names, rows, className }: { names: readonly PlaceName[]; rows: readonly PlaceRow[]; className?: string }) {
  const t = useTranslations("places");
  const found = byRank(rows, (id) => names.find((n) => n.id === id)?.name ?? "");
  return (
    <ul className={cn("flex flex-wrap gap-x-4 gap-y-1", className)}>
      {found.map(({ rank, names: who }) => (
        <li key={rank} className="flex min-w-0 items-baseline gap-1.5">
          <span aria-hidden="true" className="font-bold tabular-nums">{rank}</span>
          <span className="sr-only">{t(`rank.${rank as 1 | 2 | 3}`)}: </span>
          <span className="min-w-0 break-words">{who.join(", ")}</span>
        </li>
      ))}
    </ul>
  );
}
