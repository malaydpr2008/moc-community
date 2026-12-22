/** The page, heading, table cells and signature line shared by the printed A4 sheets. */
import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";

import {
  PAPERWORK_PRINT_EXACT_STYLE,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  paperworkText,
  pl,
  type PaperworkCategory,
  type PaperworkFestivalInfo,
  type PaperworkLang,
  type PaperworkModule,
} from "./paperwork-types";

export interface PaperCommon {
  festival: PaperworkFestivalInfo;
  lang: PaperworkLang;
  generatedAt: string;
}

export const PAGE =
  "mx-auto w-full max-w-[210mm] space-y-3 rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:space-y-2 print:rounded-none print:border-0 print:p-0 print:shadow-none";
export const TH = "border border-stone-800 px-1 py-0.5 text-left text-[10px] font-bold uppercase";
export const TD = "border border-stone-700 px-1 py-1 text-xs";
export const BOX = "h-6 border border-stone-700";

export function PaperHeader({
  festival,
  module,
  category,
  title,
  sub,
  lang,
  generatedAt,
}: PaperCommon & {
  module?: PaperworkModule;
  category?: PaperworkCategory;
  title: string;
  sub?: string;
}) {
  const about = [
    category && paperworkText(lang, category.name, category.name_hi),
    sub,
    formatPaperworkDateRange(lang, festival.start_date, festival.end_date),
  ].filter(Boolean);
  return (
    <div className="border-b-2 border-stone-900 pb-1.5">
      <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
      <div className="text-[11px] font-bold uppercase tracking-wider text-stone-600">{title}</div>
      <div className="text-base font-extrabold">{paperworkText(lang, festival.title, festival.title_hi)}</div>
      <div className="text-xs text-stone-700">
        {module && <span className="font-bold">{paperworkText(lang, module.name, module.name_hi)}</span>}
        {module && about.length > 0 ? " · " : ""}
        {about.join(" · ")}
      </div>
      <div className="text-[10px] text-stone-500">
        {pl(lang, "Printed", "छपा")}: {formatPaperworkDateTime(lang, generatedAt)}
      </div>
    </div>
  );
}

export function PaperPage({ lang, children }: { lang: PaperworkLang; children: React.ReactNode }) {
  return (
    <section style={PAPERWORK_PRINT_EXACT_STYLE} className={PAGE}>
      {children}
      <DocumentFooter lang={lang} />
    </section>
  );
}

export function Signatures({ lang, who }: { lang: PaperworkLang; who: Array<[string, string]> }) {
  return (
    <div className="grid break-inside-avoid grid-cols-2 gap-4 pt-5 text-xs sm:grid-cols-3 print:grid-cols-3">
      {who.map(([en, hi]) => (
        <div key={en} className="border-t border-stone-800 pt-1">
          {pl(lang, en, hi)}
        </div>
      ))}
    </div>
  );
}

/** A label with a line to write on. */
export function WriteLine({ label, className = "" }: { label: string; className?: string }) {
  return (
    <div className={`flex items-end gap-2 text-sm ${className}`}>
      <span className="shrink-0">{label}:</span>
      <span className="h-7 min-w-8 flex-1 border-b border-stone-700" />
    </div>
  );
}

export function Tick({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="inline-block h-4 w-4 shrink-0 border-2 border-stone-800" />
      <span>{children}</span>
    </span>
  );
}

/** Spec 037 (FR-006): the number tells apart two people with the same name. */
export function PersonNumber({ of }: { of: { person_number?: string } }) {
  if (!of.person_number) return null;
  return <span className="whitespace-nowrap font-mono text-[10px] font-normal"> {of.person_number}</span>;
}
