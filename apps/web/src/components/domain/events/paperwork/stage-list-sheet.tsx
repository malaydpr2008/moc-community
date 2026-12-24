import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { PersonNumber } from "./paper-frame";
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

export interface StageListSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category: PaperworkCategory;
  lang: PaperworkLang;
  generatedAt: string;
  /** Empty rows for people who come on the day. */
  blankCount?: number;
  className?: string;
}

const CELL = "border border-stone-600 px-2 py-2 align-top break-words text-stone-800";
const HEAD = "border border-stone-700 px-2 py-2 text-left font-bold";
const TICK = <span className="inline-block h-4 w-4 border-2 border-stone-800" />;

/** Who is entered for a stage programme, to tick off by hand. There is no order (spec 062). */
export function StageListSheet({ festival, module, category, lang, generatedAt, blankCount = 2, className = "" }: StageListSheetProps) {
  const name = (p: PaperworkCategory["participants"][number]) => paperworkText(lang, p.display_name, p.display_name_hi);
  const people = [...category.participants].sort((a, b) => name(a).localeCompare(name(b), lang === "hi" ? "hi" : "en"));
  const blanks = Math.min(20, Math.max(people.length ? 0 : 8, Math.floor(blankCount)));
  const when = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);
  const venue = paperworkText(lang, festival.venue, festival.venue_hi);

  return (
    <section
      style={PAPERWORK_PRINT_EXACT_STYLE}
      className={`mx-auto w-full max-w-[210mm] rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto ${className}`}
    >
      <header className="mb-3 border-b-2 border-stone-900 pb-2.5">
        <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
        <p className="text-xs font-bold uppercase tracking-wider text-stone-600">{pl(lang, "Stage list", "मंच सूची")}</p>
        <h2 className="break-words text-xl font-extrabold leading-tight print:text-lg">
          {[paperworkText(lang, module.name, module.name_hi), paperworkText(lang, category.name, category.name_hi)]
            .filter(Boolean)
            .join(" · ")}
        </h2>
        <p className="mt-0.5 break-words text-xs text-stone-700">
          {[paperworkText(lang, festival.title, festival.title_hi), when, venue].filter(Boolean).join(" • ")}
        </p>
        <p className="mt-0.5 text-xs text-stone-600 tabular-nums">
          {pl(lang, "Entries", "प्रविष्टियाँ")}: {people.length} • {pl(lang, "Printed", "छापा गया")}:{" "}
          {formatPaperworkDateTime(lang, generatedAt) || "—"}
        </p>
      </header>

      <div className="overflow-x-auto print:overflow-visible">
        <table className="w-full min-w-[520px] border-collapse border border-stone-800 text-xs print:min-w-0">
          <thead>
            <tr className="bg-stone-100">
              <th className={HEAD}>{pl(lang, "Name / Team", "नाम / टीम")}</th>
              <th className={`w-[20%] ${HEAD}`}>{pl(lang, "Village / Unit", "गाँव / इकाई")}</th>
              <th className={`w-[28%] ${HEAD}`}>{pl(lang, "What", "प्रस्तुति")}</th>
              <th className="w-16 border border-stone-700 px-1 py-2 text-center font-bold">{pl(lang, "Here", "उपस्थित")}</th>
              <th className="w-16 border border-stone-700 px-1 py-2 text-center font-bold">{pl(lang, "Done", "हो गया")}</th>
            </tr>
          </thead>
          <tbody>
            {people.map((p) => (
              <tr key={p.registration_id} className="break-inside-avoid">
                <td className={CELL}>
                  <div className="font-bold text-stone-950">
                    {name(p)}
                    <PersonNumber of={p} />
                  </div>
                  {(p.team_member_names ?? []).length > 0 && (
                    <div className="mt-0.5 text-[10px] text-stone-600">{p.team_member_names?.join(", ")}</div>
                  )}
                </td>
                <td className={CELL}>{paperworkText(lang, p.village_unit, p.village_unit_hi) || "—"}</td>
                <td className={CELL}>{(p.performance_title ?? "").trim() || "—"}</td>
                <td className="border border-stone-600 text-center align-middle">{TICK}</td>
                <td className="border border-stone-600 text-center align-middle">{TICK}</td>
              </tr>
            ))}
            {Array.from({ length: blanks }, (_, i) => (
              <tr key={`blank-${i}`} className="h-10 break-inside-avoid">
                <td className={CELL} />
                <td className={CELL} />
                <td className={CELL} />
                <td className="border border-stone-600 text-center align-middle">{TICK}</td>
                <td className="border border-stone-600 text-center align-middle">{TICK}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <DocumentFooter lang={lang} className="mt-2" />
    </section>
  );
}
