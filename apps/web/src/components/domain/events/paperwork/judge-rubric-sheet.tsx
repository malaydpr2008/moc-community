import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  PAPERWORK_PRINT_EXACT_STYLE,
  extractRubricCriteria,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  paperworkText,
  pl,
  type PaperworkCategory,
  type PaperworkFestivalInfo,
  type PaperworkLang,
  type PaperworkModule,
} from "./paperwork-types";

export interface JudgeRubricSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category: PaperworkCategory;
  lang: PaperworkLang;
  generatedAt: string;
  /** Number of identical judge copies (Judge 1..N) with page breaks between judges. */
  judgeCopies?: number;
  /** Optional extra blank rows at the bottom for walk-in entries. */
  blankRows?: number;
  className?: string;
}

/**
 * Printable A4 Judge Rubric Sheet generating `judgeCopies` (1..10) identical
 * scoring sheets with page breaks between judges.
 * Displays rubric criteria & max marks from `module.template_config` and
 * strictly competition-safe participant data (zero PII).
 */
export function JudgeRubricSheet({
  festival,
  module,
  category,
  lang,
  generatedAt,
  judgeCopies = 1,
  blankRows = 2,
  className = "",
}: JudgeRubricSheetProps) {
  const copies = Math.min(10, Math.max(1, Math.floor(judgeCopies)));
  const extraBlanks = Math.min(20, Math.max(0, Math.floor(blankRows)));
  const criteria = extractRubricCriteria(module.template_config);
  const maxTotal = criteria.reduce((sum, c) => sum + c.max_score, 0);

  const dateRange = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);
  const venue = paperworkText(lang, festival.venue, festival.venue_hi);
  const generatedText = formatPaperworkDateTime(lang, generatedAt);
  const moduleName = paperworkText(lang, module.name, module.name_hi);
  const categoryName = paperworkText(lang, category.name, category.name_hi);

  // Order entries by performance order_number when available, else participant serial_no.
  const orderedRows =
    category.performances.length > 0
      ? [...category.performances]
          .sort((a, b) => a.order_number - b.order_number)
          .map((perf) => ({
            key: perf.id ?? `perf-${perf.order_number}`,
            slot: perf.order_number,
            displayName: perf.display_name,
            displayNameHi: perf.display_name_hi,
            village: perf.village_unit,
            villageHi: perf.village_unit_hi,
            title: perf.performance_title || perf.title_or_topic || "",
            teamMembers: perf.team_member_names ?? [],
          }))
      : [...category.participants]
          .sort((a, b) => a.serial_no - b.serial_no)
          .map((p) => ({
            key: p.registration_id,
            slot: p.serial_no,
            displayName: p.display_name,
            displayNameHi: p.display_name_hi,
            village: p.village_unit,
            villageHi: p.village_unit_hi,
            title: p.performance_title || "",
            teamMembers: p.team_member_names ?? [],
          }));

  const rowBlankCount = orderedRows.length === 0 ? Math.max(8, extraBlanks) : extraBlanks;

  return (
    <div className={`space-y-4 print:space-y-0 ${className}`}>
      {Array.from({ length: copies }).map((_, copyIdx) => {
        const judgeNum = copyIdx + 1;
        return (
          <section
            key={`judge-${category.id}-${judgeNum}`}
            style={PAPERWORK_PRINT_EXACT_STYLE}
            className="mx-auto w-full max-w-[210mm] rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto"
          >
            {/* Header */}
            <header className="mb-3 border-b-2 border-stone-900 pb-2.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
                  <p className="text-xs font-bold uppercase tracking-wider text-stone-600">
                    {pl(lang, "Judge Evaluation Sheet", "निर्णायक मूल्यांकन प्रपत्र")}
                  </p>
                  <h2 className="break-words text-xl font-extrabold leading-tight text-stone-950 print:text-lg">
                    {paperworkText(lang, festival.title, festival.title_hi)}
                  </h2>
                  {dateRange || venue ? (
                    <p className="mt-0.5 text-xs text-stone-700">
                      {[dateRange, venue].filter(Boolean).join(" • ")}
                    </p>
                  ) : null}
                </div>
                <div className="shrink-0 rounded border-2 border-stone-900 bg-stone-100 px-3 py-1.5 text-right">
                  <div className="text-sm font-black uppercase tracking-wide text-stone-950">
                    {pl(lang, `Judge ${judgeNum} of ${copies}`, `निर्णायक ${judgeNum} / ${copies}`)}
                  </div>
                  <div className="text-[11px] font-semibold text-stone-700 tabular-nums">
                    {pl(lang, "Max Total", "अधिकतम अंक")}: {maxTotal}
                  </div>
                </div>
              </div>

              <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-stone-300 pt-2 text-xs">
                <div>
                  <span className="font-semibold text-stone-600">
                    {pl(lang, "Activity", "गतिविधि")}:
                  </span>{" "}
                  <span className="font-bold">{moduleName}</span>
                  <span className="mx-2 text-stone-400">|</span>
                  <span className="font-semibold text-stone-600">
                    {pl(lang, "Group", "वर्ग")}:
                  </span>{" "}
                  <span className="font-bold">{categoryName}</span>
                </div>
                <div className="text-stone-600 tabular-nums">
                  {pl(lang, "Generated", "निर्मित")}: {generatedText || "—"}
                </div>
              </div>

              <div className="mt-2 rounded border border-stone-600 bg-stone-50 px-2.5 py-1.5 text-xs">
                <span className="font-bold">
                  {pl(lang, "Judge Name", "निर्णायक का नाम")}:
                </span>{" "}
                <span className="inline-block w-56 border-b border-dotted border-stone-700" />
              </div>
            </header>

            {/* Rubric Scoring Table */}
            <div className="overflow-x-auto print:overflow-visible">
              <table className="w-full min-w-[560px] border-collapse border border-stone-800 text-xs print:min-w-0">
                <thead>
                  <tr className="bg-stone-100">
                    <th className="w-10 border border-stone-700 px-1.5 py-2 text-center font-bold">
                      {pl(lang, "#", "क्र.")}
                    </th>
                    <th className="w-[26%] border border-stone-700 px-2 py-2 text-left font-bold">
                      {pl(lang, "Participant / Team", "प्रतिभागी / टीम")}
                    </th>
                    <th className="w-[16%] border border-stone-700 px-2 py-2 text-left font-bold">
                      {pl(lang, "Village / Unit", "गाँव / इकाई")}
                    </th>
                    {criteria.map((c) => (
                      <th
                        key={`crit-h-${c.key}`}
                        className="border border-stone-700 px-1.5 py-1.5 text-center font-bold"
                      >
                        <div className="break-words leading-tight">
                          {paperworkText(lang, c.label, c.label_hi)}
                        </div>
                        <div className="mt-0.5 text-[10px] font-semibold text-stone-600 tabular-nums">
                          (/{c.max_score})
                        </div>
                      </th>
                    ))}
                    <th className="w-14 border border-stone-700 px-1.5 py-2 text-center font-bold">
                      <div>{pl(lang, "Total", "कुल")}</div>
                      <div className="text-[10px] font-semibold text-stone-600 tabular-nums">
                        (/{maxTotal})
                      </div>
                    </th>
                    <th className="w-24 border border-stone-700 px-2 py-2 text-left font-bold">
                      {pl(lang, "Remarks", "टिप्पणी")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {orderedRows.map((row) => (
                    <tr
                      key={`jr-${judgeNum}-${row.key}`}
                      className="break-inside-avoid print:break-inside-avoid"
                    >
                      <td className="border border-stone-600 px-1.5 py-2 text-center font-bold tabular-nums">
                        {row.slot}
                      </td>
                      <td className="border border-stone-600 px-2 py-2 align-top">
                        <div className="break-words font-semibold text-stone-950">
                          {paperworkText(lang, row.displayName, row.displayNameHi)}
                        </div>
                        {row.title ? (
                          <div className="mt-0.5 break-words text-[11px] italic text-stone-700">
                            {row.title}
                          </div>
                        ) : null}
                        {row.teamMembers.length > 0 ? (
                          <div className="mt-0.5 break-words text-[10px] text-stone-600">
                            {row.teamMembers.join(", ")}
                          </div>
                        ) : null}
                      </td>
                      <td className="border border-stone-600 px-2 py-2 align-top break-words text-stone-800">
                        {paperworkText(lang, row.village, row.villageHi) || "—"}
                      </td>
                      {criteria.map((c) => (
                        <td
                          key={`jr-cell-${judgeNum}-${row.key}-${c.key}`}
                          className="h-10 border border-stone-600 bg-white"
                        />
                      ))}
                      <td className="border border-stone-600 bg-stone-50" />
                      <td className="border border-stone-600 bg-white" />
                    </tr>
                  ))}

                  {Array.from({ length: rowBlankCount }).map((_, idx) => (
                    <tr key={`jr-blank-${judgeNum}-${idx}`} className="h-10 break-inside-avoid">
                      <td className="border border-stone-600 px-1.5 py-2 text-center text-stone-400 tabular-nums">
                        {orderedRows.length + idx + 1}
                      </td>
                      <td className="border border-stone-600" />
                      <td className="border border-stone-600" />
                      {criteria.map((c) => (
                        <td key={`jr-bcell-${judgeNum}-${idx}-${c.key}`} className="border border-stone-600" />
                      ))}
                      <td className="border border-stone-600 bg-stone-50" />
                      <td className="border border-stone-600" />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Footer */}
            <footer className="mt-4 break-inside-avoid space-y-3 border-t-2 border-stone-800 pt-3 text-xs print:break-inside-avoid">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 print:grid-cols-3">
                <div className="rounded border border-stone-600 p-2">
                  <div className="font-bold">{pl(lang, "1st Recommendation", "प्रथम चयन")}</div>
                  <div className="mt-4 border-b border-dotted border-stone-700" />
                </div>
                <div className="rounded border border-stone-600 p-2">
                  <div className="font-bold">{pl(lang, "2nd Recommendation", "द्वितीय चयन")}</div>
                  <div className="mt-4 border-b border-dotted border-stone-700" />
                </div>
                <div className="rounded border border-stone-600 p-2">
                  <div className="font-bold">{pl(lang, "3rd Recommendation", "तृतीय चयन")}</div>
                  <div className="mt-4 border-b border-dotted border-stone-700" />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-6 pt-3">
                <div>
                  <div className="h-7 border-b border-stone-800" />
                  <div className="mt-1 font-semibold text-stone-700">
                    {pl(
                      lang,
                      `Judge ${judgeNum} Signature & Date`,
                      `निर्णायक ${judgeNum} हस्ताक्षर एवं दिनांक`,
                    )}
                  </div>
                </div>
                <div>
                  <div className="h-7 border-b border-stone-800" />
                  <div className="mt-1 font-semibold text-stone-700">
                    {pl(lang, "Coordinator Verification", "समन्वयक सत्यापन")}
                  </div>
                </div>
              </div>
            </footer>
            <DocumentFooter lang={lang} className="mt-2" />
          </section>
        );
      })}
    </div>
  );
}
