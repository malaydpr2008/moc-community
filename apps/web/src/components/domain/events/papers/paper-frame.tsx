/** What all printed sheets share (spec 081): the page, one head for all, table cells, lines to write on and to sign. */
import * as React from "react";

import { DocumentFooter } from "@/components/domain/events/document-footer";
import { SheetHead } from "@/components/domain/events/document-header";
import type { DocumentLang } from "@/lib/events/document-lang";
import {
  nameOf,
  paperDates,
  paperWhen,
  roundText,
  words,
  type Named,
  type PaperEvent,
  type PaperMatchRow,
  type PaperPerson,
} from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

export interface PaperCommon {
  event: PaperEvent;
  lang: DocumentLang;
  /** When the rows came from the server. */
  printedAt: string;
}

export const TH = "border border-stone-800 bg-stone-100 px-1.5 py-1 text-left align-bottom text-[11px] font-bold leading-tight";
export const TD = "border border-stone-600 px-1.5 py-1 align-middle text-[13px] leading-snug";
export const TABLE = "w-full border-collapse";

const EXACT = { printColorAdjust: "exact", WebkitPrintColorAdjust: "exact" } as const;

/**
 * On the screen a sheet of A4 in its true size, with the edge that the printer leaves; on paper the page itself. The one
 * pixel keeps the outer lines of tables, and is there in both, so that every line breaks at the same word.
 */
export function PaperPage({ lang, className, children }: { lang: DocumentLang; className?: string; children: React.ReactNode }) {
  return (
    <section
      data-paper
      style={EXACT}
      className={cn(
        "mx-auto min-h-[297mm] w-[210mm] space-y-3 bg-white p-[calc(10mm+1px)] text-black shadow-md ring-1 ring-stone-300 print:min-h-0 print:w-full print:p-px print:shadow-none print:ring-0",
        className,
      )}
    >
      {children}
      {/* Never alone on a page of its own. */}
      <DocumentFooter lang={lang} className="break-before-avoid" />
    </section>
  );
}

/** The game is the largest line, for it is what somebody looks for in a heap of papers. Then what paper this is. */
export function PaperHead({
  event,
  lang,
  printedAt,
  game,
  group,
  title,
  sub,
  children,
}: PaperCommon & { game?: Named; group?: Named; title: string; sub?: string; children?: React.ReactNode }) {
  const say = words(lang);
  const large = game ? [nameOf(lang, game), nameOf(lang, group)].filter(Boolean).join(" · ") : title;
  const second = [game && title, sub].filter(Boolean).join(" · ");
  const small = [say(event.title, event.title_hi), paperDates(lang, event), `${say("Printed", "छपा")} ${paperWhen(lang, printedAt)}`];
  return (
    <header className="flex items-start gap-3 border-b-2 border-black pb-2">
      <SheetHead slug={event.slug} lang={lang}>
        <h2 className="break-words text-[22px] font-extrabold leading-7">{large}</h2>
        {second && <p className="break-words text-[15px] font-bold leading-5">{second}</p>}
        <p className="mt-0.5 break-words text-[11px] leading-4 text-stone-700">{small.filter(Boolean).join(" · ")}</p>
      </SheetHead>
      {children}
    </header>
  );
}

/** Which match, at the right of the head; without one the lines to write it. `flat`: for a card, where height is short. */
export function MatchBox({ lang, match, flat = false }: { lang: DocumentLang; match?: PaperMatchRow; flat?: boolean }) {
  const say = words(lang);
  const where = match && [match.court_or_table, match.scheduled_at ? paperWhen(lang, match.scheduled_at) : ""].filter(Boolean).join(" · ");
  const round = match && <span className="text-xs font-bold leading-4">{roundText(lang, match)}</span>;
  return (
    <div className={cn("min-w-[36mm] shrink-0 border-2 border-black px-2 py-1 text-right", flat ? "whitespace-nowrap" : "max-w-[66mm]")}>
      <p className="text-[17px] font-extrabold leading-6">
        {say("Match", "मैच")} {match ? match.match_number : "____"}
        {flat && round && <> · {round}</>}
      </p>
      {!flat && round && <p className="leading-4">{round}</p>}
      {/* Whoever plans by hand writes the place and the time here. */}
      <p className="text-xs leading-4">{where || `${say("Place, time", "जगह, समय")} __________`}</p>
    </div>
  );
}

export function Signatures({ lang, who, className }: { lang: DocumentLang; who: readonly [string, string][]; className?: string }) {
  const say = words(lang);
  return (
    <div className={cn("grid break-inside-avoid break-before-avoid gap-5 pt-9 text-xs", className)} style={{ gridTemplateColumns: `repeat(${who.length}, minmax(0, 1fr))` }}>
      {who.map(([english, hindi]) => (
        <p key={english} className="border-t border-black pt-1">
          {say(english, hindi)}
        </p>
      ))}
    </div>
  );
}

/** A label with a line to write on. */
export function WriteLine({ label, className }: { label: string; className?: string }) {
  return (
    <div className={cn("flex items-end gap-2 text-sm", className)}>
      <span className="shrink-0">{label}:</span>
      <span className="h-7 min-w-8 flex-1 border-b border-stone-700" />
    </div>
  );
}

export function Tick({ children, className }: { children?: React.ReactNode; className?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cn("inline-block h-4 w-4 shrink-0 border-2 border-black", className)} />
      {children && <span>{children}</span>}
    </span>
  );
}

/** A name with its village below. The number tells apart two people with the same name (spec 037). */
export function PersonLine({ lang, of, className }: { lang: DocumentLang; of: PaperPerson | undefined; className?: string }) {
  if (!of) return null;
  const say = words(lang);
  const village = say(of.village_unit, of.village_unit_hi);
  return (
    <span className="block min-w-0 break-words leading-tight">
      <span className={cn("font-bold", className)}>{say(of.display_name, of.display_name_hi)}</span>
      {of.person_number && <span className="whitespace-nowrap font-mono text-[10px]"> {of.person_number}</span>}
      {village && <span className="block text-[11px] text-stone-700">{village}</span>}
    </span>
  );
}

/** Stands in the head of a long list, and so again on each of its pages: whose list it is. */
export function RunningName({ lang, columns, of }: { lang: DocumentLang; columns: number; of: readonly (Named | undefined)[] }) {
  return (
    <tr>
      <th colSpan={columns} className="pb-0.5 text-right text-[10px] font-semibold leading-3 text-stone-600">
        {of
          .map((x) => nameOf(lang, x))
          .filter(Boolean)
          .join(" · ")}
      </th>
    </tr>
  );
}

/** Rows to write in by hand. */
export function EmptyRows({ rows, cells, className = "h-9" }: { rows: number; cells: number; className?: string }) {
  return Array.from({ length: Math.max(0, rows) }, (_, i) => (
    <tr key={`empty-${i}`} className="break-inside-avoid">
      {Array.from({ length: cells }, (_, j) => (
        <td key={j} className={cn(TD, className)} />
      ))}
    </tr>
  ));
}
