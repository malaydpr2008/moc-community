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

export interface StageCallingSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category: PaperworkCategory;
  lang: PaperworkLang;
  generatedAt: string;
  /** Optional extra blank rows for late/walk-in slots. */
  blankCount?: number;
  className?: string;
}

interface CallingRow {
  key: string;
  slot: number;
  displayName: string;
  displayNameHi?: string | null;
  person_number?: string;
  village?: string | null;
  villageHi?: string | null;
  teamMembers: string[];
  title: string;
  genre: string;
}

/**
 * Printable A4 Stage Anchor & Backstage Calling Cue Sheet.
 * Covers both `JUDGE_RUBRIC` and `PARTICIPATION` showcase modules.
 * Displays session start time and optional staff-only planning duration
 * (`calling_slot_duration_minutes`) WITHOUT auto-calculating per-slot clock times.
 * Strictly zero PII.
 */
export function StageCallingSheet({
  festival,
  module,
  category,
  lang,
  generatedAt,
  blankCount = 2,
  className = "",
}: StageCallingSheetProps) {
  const dateRange = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);
  const venue = paperworkText(lang, festival.venue, festival.venue_hi);
  const generatedText = formatPaperworkDateTime(lang, generatedAt);
  const moduleName = paperworkText(lang, module.name, module.name_hi);
  const categoryName = paperworkText(lang, category.name, category.name_hi);
  const stageLabel = paperworkText(
    lang,
    category.calling_stage_label,
    category.calling_stage_label_hi,
  );
  const sessionStartText = formatPaperworkDateTime(
    lang,
    category.calling_session_starts_at,
  );
  const planningMinutes =
    typeof category.calling_slot_duration_minutes === "number" &&
    category.calling_slot_duration_minutes > 0
      ? category.calling_slot_duration_minutes
      : null;

  const rows: CallingRow[] =
    category.performances.length > 0
      ? [...category.performances]
          .sort((a, b) => a.order_number - b.order_number)
          .map((perf) => ({
            key: perf.id ?? `call-${perf.order_number}`,
            slot: perf.order_number,
            displayName: perf.display_name,
            displayNameHi: perf.display_name_hi,
            person_number: category.participants.find((p) => p.registration_id === perf.registration_id)
              ?.person_number,
            village: perf.village_unit,
            villageHi: perf.village_unit_hi,
            teamMembers: perf.team_member_names ?? [],
            title: (perf.performance_title || perf.title_or_topic || "").trim(),
            genre: (perf.genre ?? "").trim(),
          }))
      : [...category.participants]
          .sort((a, b) => a.serial_no - b.serial_no)
          .map((p) => ({
            key: p.registration_id,
            slot: p.serial_no,
            displayName: p.display_name,
            displayNameHi: p.display_name_hi,
            person_number: p.person_number,
            village: p.village_unit,
            villageHi: p.village_unit_hi,
            teamMembers: p.team_member_names ?? [],
            title: (p.performance_title ?? "").trim(),
            genre: "",
          }));

  const extraBlanks =
    rows.length === 0
      ? Math.max(8, Math.min(20, Math.floor(blankCount)))
      : Math.min(20, Math.max(0, Math.floor(blankCount)));

  return (
    <section
      style={PAPERWORK_PRINT_EXACT_STYLE}
      className={`mx-auto w-full max-w-[210mm] rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto ${className}`}
    >
      {/* Header */}
      <header className="mb-3 border-b-2 border-stone-900 pb-2.5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
            <p className="text-xs font-bold uppercase tracking-wider text-stone-600">
              {pl(
                lang,
                "Stage Anchor & Backstage Calling Sheet",
                "मंच उद्घोषक एवं बैकस्टेज कॉलिंग सूची",
              )}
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

          <div className="shrink-0 space-y-1 text-right text-xs">
            <div className="rounded border-2 border-stone-900 bg-stone-100 px-2.5 py-1 font-bold">
              {category.calling_queue_locked
                ? pl(lang, "Locked Calling Order", "लॉक कॉलिंग क्रम")
                : pl(lang, "Draft Calling Order", "प्रारूप कॉलिंग क्रम")}
            </div>
            <div className="text-[11px] text-stone-600 tabular-nums">
              {pl(lang, "Slots", "क्रम")}: {rows.length}
            </div>
          </div>
        </div>

        {/* Metadata bar */}
        <div className="mt-2 grid grid-cols-1 gap-1.5 border-t border-stone-300 pt-2 text-xs sm:grid-cols-2 print:grid-cols-2">
          <div className="break-words">
            <span className="font-semibold text-stone-600">
              {pl(lang, "Activity", "गतिविधि")}:
            </span>{" "}
            <span className="font-bold">{moduleName}</span>
            <span className="mx-1.5 text-stone-400">|</span>
            <span className="font-semibold text-stone-600">
              {pl(lang, "Group", "वर्ग")}:
            </span>{" "}
            <span className="font-bold">{categoryName}</span>
          </div>
          <div className="sm:text-right print:text-right text-stone-600 tabular-nums">
            {pl(lang, "Generated", "निर्मित")}: {generatedText || "—"}
          </div>
        </div>

        {/* Session start time, stage label & optional staff-only planning duration */}
        <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 rounded border border-stone-700 bg-stone-50 px-2.5 py-1.5 text-xs">
          <span>
            <strong>{pl(lang, "Stage / Hall", "मंच / कक्ष")}:</strong>{" "}
            {stageLabel || "__________________"}
          </span>
          <span className="tabular-nums">
            <strong>{pl(lang, "Session Start", "सत्र प्रारंभ")}:</strong>{" "}
            {sessionStartText || "__________________"}
          </span>
          {planningMinutes ? (
            <span className="rounded border border-stone-600 bg-white px-2 py-0.5 font-semibold text-stone-900 tabular-nums">
              {pl(
                lang,
                `Staff planning guide: ~${planningMinutes} min/slot`,
                `योजना अवधि (केवल व्यवस्थापक): ~${planningMinutes} मिनट/क्रम`,
              )}
            </span>
          ) : null}
        </div>
      </header>

      {/* Calling Queue Table */}
      <div className="overflow-x-auto print:overflow-visible">
        <table className="w-full min-w-[580px] border-collapse border border-stone-800 text-xs print:min-w-0">
          <thead>
            <tr className="bg-stone-100">
              <th className="w-12 border border-stone-700 px-1.5 py-2 text-center font-bold">
                {pl(lang, "Slot #", "क्रम")}
              </th>
              <th className="w-[26%] border border-stone-700 px-2 py-2 text-left font-bold">
                {pl(lang, "Performer / Team", "कलाकार / टीम")}
              </th>
              <th className="w-[15%] border border-stone-700 px-2 py-2 text-left font-bold">
                {pl(lang, "Village / Unit", "गाँव / इकाई")}
              </th>
              <th className="w-[20%] border border-stone-700 px-2 py-2 text-left font-bold">
                {pl(lang, "Title / Genre", "शीर्षक / विधा")}
              </th>
              <th className="w-12 border border-stone-700 px-1 py-2 text-center font-bold">
                {pl(lang, "Reported", "उपस्थित")}
              </th>
              <th className="w-12 border border-stone-700 px-1 py-2 text-center font-bold">
                {pl(lang, "On Stage", "मंच पर")}
              </th>
              <th className="w-12 border border-stone-700 px-1 py-2 text-center font-bold">
                {pl(lang, "Done", "पूर्ण")}
              </th>
              <th className="border border-stone-700 px-2 py-2 text-left font-bold">
                {pl(lang, "Highlight / Remark", "विशेष / टिप्पणी")}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={`sc-${row.key}`}
                className="break-inside-avoid print:break-inside-avoid"
              >
                <td className="border border-stone-600 px-1.5 py-2 text-center text-sm font-black tabular-nums">
                  {row.slot}
                </td>
                <td className="border border-stone-600 px-2 py-2 align-top">
                  <div className="break-words font-bold text-stone-950">
                    {paperworkText(lang, row.displayName, row.displayNameHi)}
                    <PersonNumber of={row} />
                  </div>
                  {row.teamMembers.length > 0 ? (
                    <div className="mt-0.5 break-words text-[10px] text-stone-600">
                      {row.teamMembers.join(", ")}
                    </div>
                  ) : null}
                </td>
                <td className="border border-stone-600 px-2 py-2 align-top break-words text-stone-800">
                  {paperworkText(lang, row.village, row.villageHi) || "—"}
                </td>
                <td className="border border-stone-600 px-2 py-2 align-top break-words text-stone-800">
                  {row.title ? (
                    <div className="font-medium">{row.title}</div>
                  ) : (
                    <span className="text-stone-400">—</span>
                  )}
                  {row.genre ? (
                    <div className="mt-0.5 text-[10px] text-stone-600">{row.genre}</div>
                  ) : null}
                </td>
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="h-10 border border-stone-600 bg-white" />
              </tr>
            ))}

            {Array.from({ length: extraBlanks }).map((_, idx) => (
              <tr key={`sc-blank-${idx}`} className="h-10 break-inside-avoid">
                <td className="border border-stone-600 px-1.5 py-2 text-center text-stone-400 tabular-nums">
                  {rows.length + idx + 1}
                </td>
                <td className="border border-stone-600" />
                <td className="border border-stone-600" />
                <td className="border border-stone-600" />
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="border border-stone-600 text-center align-middle">
                  <span className="inline-block h-4 w-4 border-2 border-stone-800" />
                </td>
                <td className="border border-stone-600" />
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer */}
      <footer className="mt-4 break-inside-avoid space-y-3 border-t-2 border-stone-800 pt-3 text-xs print:break-inside-avoid">
        <p className="text-[11px] text-stone-700">
          {pl(
            lang,
            "Note: Use this sheet for backstage flow and announcements. Slot order stays confirmed; per-slot clock times are intentionally omitted to avoid inaccurate estimates.",
            "नोट: यह सूची मंच संचालन और उद्घोषणा हेतु है। क्रम संख्या सुनिश्चित है; गलत अनुमान से बचने हेतु अलग-अलग समय नहीं छापे गए हैं।",
          )}
        </p>
        <div className="grid grid-cols-2 gap-6 pt-2 sm:grid-cols-3 print:grid-cols-3">
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Stage Anchor", "मंच उद्घोषक")}
            </div>
          </div>
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Backstage Coordinator", "बैकस्टेज समन्वयक")}
            </div>
          </div>
          <div className="col-span-2 sm:col-span-1 print:col-span-1">
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Organizer Signature", "आयोजक हस्ताक्षर")}
            </div>
          </div>
        </div>
      </footer>
      <DocumentFooter lang={lang} className="mt-2" />
    </section>
  );
}
