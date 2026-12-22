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
  type PaperworkParticipant,
} from "./paperwork-types";

export interface MassStartHeatSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category: PaperworkCategory;
  lang: PaperworkLang;
  generatedAt: string;
  /** Number of extra blank participant/heat rows to include. */
  blankCount?: number;
  className?: string;
}

function HeatParticipantTable({
  rows,
  blankRows,
  lang,
  showHeatColumn,
}: {
  rows: PaperworkParticipant[];
  blankRows: number;
  lang: PaperworkLang;
  showHeatColumn: boolean;
}) {
  return (
    <div className="overflow-x-auto print:overflow-visible">
      <table className="w-full min-w-[540px] border-collapse border border-stone-800 text-xs print:min-w-0">
        <thead>
          <tr className="bg-stone-100">
            <th className="w-10 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
              {pl(lang, "In", "उप.")}
            </th>
            <th className="w-10 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
              {pl(lang, "#", "क्र.")}
            </th>
            <th className="w-[30%] border border-stone-700 px-2 py-1.5 text-left font-bold">
              {pl(lang, "Participant / Team", "प्रतिभागी / टीम")}
            </th>
            <th className="w-[18%] border border-stone-700 px-2 py-1.5 text-left font-bold">
              {pl(lang, "Village / Unit", "गाँव / इकाई")}
            </th>
            {showHeatColumn ? (
              <th className="w-14 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
                {pl(lang, "Heat #", "हीट क्र.")}
              </th>
            ) : null}
            <th className="w-24 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
              {pl(lang, "Time / Score", "समय / अंक")}
            </th>
            <th className="w-14 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
              {pl(lang, "Qual.", "चयनित")}
            </th>
            <th className="w-14 border border-stone-700 px-1.5 py-1.5 text-center font-bold">
              {pl(lang, "Rank", "स्थान")}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p, idx) => (
            <tr key={`${p.registration_id}-${idx}`} className="h-9 break-inside-avoid">
              <td className="border border-stone-600 text-center">
                <span className="inline-block h-4 w-4 border-2 border-stone-800 align-middle" />
              </td>
              <td className="border border-stone-600 px-1.5 py-1 text-center font-bold tabular-nums">
                {idx + 1}
              </td>
              <td className="border border-stone-600 px-2 py-1 break-words font-semibold">
                {paperworkText(lang, p.display_name, p.display_name_hi)}
                <PersonNumber of={p} />
                {p.team_member_names && p.team_member_names.length > 0 ? (
                  <div className="text-[10px] font-normal text-stone-600">
                    {p.team_member_names.join(", ")}
                  </div>
                ) : null}
              </td>
              <td className="border border-stone-600 px-2 py-1 break-words text-stone-800">
                {paperworkText(lang, p.village_unit, p.village_unit_hi) || "—"}
              </td>
              {showHeatColumn ? <td className="border border-stone-600" /> : null}
              <td className="border border-stone-600" />
              <td className="border border-stone-600 text-center">
                <span className="inline-block h-4 w-4 border-2 border-stone-800 align-middle" />
              </td>
              <td className="border border-stone-600" />
            </tr>
          ))}

          {Array.from({ length: blankRows }).map((_, idx) => (
            <tr key={`heat-blank-${idx}`} className="h-9 break-inside-avoid">
              <td className="border border-stone-600 text-center">
                <span className="inline-block h-4 w-4 border-2 border-stone-800 align-middle" />
              </td>
              <td className="border border-stone-600 px-1.5 py-1 text-center text-stone-400 tabular-nums">
                {rows.length + idx + 1}
              </td>
              <td className="border border-stone-600" />
              <td className="border border-stone-600" />
              {showHeatColumn ? <td className="border border-stone-600" /> : null}
              <td className="border border-stone-600" />
              <td className="border border-stone-600 text-center">
                <span className="inline-block h-4 w-4 border-2 border-stone-800 align-middle" />
              </td>
              <td className="border border-stone-600" />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Printable A4 Mass-Start / Multi-Heat & Direct Podium Sheet.
 * Never prints staff notes or private personal data. Includes check-in list,
 * numbered heats (when configured), qualifier checkboxes, 1st–2nd–3rd finish
 * block with extra space for ties, and referee signature block.
 */
export function MassStartHeatSheet({
  festival,
  module,
  category,
  lang,
  generatedAt,
  blankCount = 0,
  className = "",
}: MassStartHeatSheetProps) {
  const dateRange = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);
  const venue = paperworkText(lang, festival.venue, festival.venue_hi);
  const generatedText = formatPaperworkDateTime(lang, generatedAt);
  const moduleName = paperworkText(lang, module.name, module.name_hi);
  const categoryName = paperworkText(lang, category.name, category.name_hi);

  const byRegId = new Map<string, PaperworkParticipant>();
  for (const p of category.participants) {
    byRegId.set(p.registration_id, p);
  }

  const sortedHeats = [...category.heats].sort((a, b) => {
    if (a.round_number !== b.round_number) return a.round_number - b.round_number;
    return a.heat_number - b.heat_number;
  });

  const extraBlanks = Math.min(30, Math.max(0, Math.floor(blankCount)));

  const podiumByRank: Record<1 | 2 | 3, typeof category.podium> = {
    1: category.podium.filter((p) => p.rank === 1),
    2: category.podium.filter((p) => p.rank === 2),
    3: category.podium.filter((p) => p.rank === 3),
  };

  return (
    <section
      style={PAPERWORK_PRINT_EXACT_STYLE}
      className={`mx-auto w-full max-w-[210mm] rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto ${className}`}
    >
      {/* Header */}
      <header className="mb-4 border-b-2 border-stone-900 pb-2.5 print:mb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
            <p className="text-xs font-bold uppercase tracking-wider text-stone-600">
              {pl(
                lang,
                "Mass-Start Heats & Direct Podium Sheet",
                "हीट्स एवं सीधा पोडियम प्रपत्र",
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
          <div className="shrink-0 rounded border border-stone-800 bg-stone-100 px-2.5 py-1 text-right text-xs">
            <div className="font-bold">
              {pl(lang, "Entries", "प्रविष्टियाँ")}: {category.participants.length}
            </div>
            {sortedHeats.length > 0 ? (
              <div className="text-stone-700">
                {pl(lang, "Heats", "हीट्स")}: {sortedHeats.length}
              </div>
            ) : null}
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
      </header>

      {/* Numbered Heats (if configured) */}
      {sortedHeats.length > 0 ? (
        <div className="space-y-4 print:space-y-3">
          {sortedHeats.map((heat, idx) => {
            const ids = heat.participant_registration_ids ?? [];
            const members: PaperworkParticipant[] = ids.map((id, pos) => {
              const found = byRegId.get(id);
              if (found) return found;
              return {
                serial_no: pos + 1,
                registration_id: id,
                display_name: `Entry #${pos + 1}`,
              };
            });
            const heading =
              (heat.label ?? "").trim() ||
              `${pl(lang, "Round", "राउंड")} ${heat.round_number} — ${pl(lang, "Heat", "हीट")} ${heat.heat_number}`;

            return (
              <div
                key={heat.id ?? `heat-${heat.round_number}-${heat.heat_number}-${idx}`}
                className="break-inside-avoid print:break-inside-avoid"
              >
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <h3 className="text-sm font-extrabold text-stone-950">
                    {heading}
                    {heat.is_final ? (
                      <span className="ml-2 rounded border border-stone-900 bg-stone-900 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">
                        {pl(lang, "Final", "फाइनल")}
                      </span>
                    ) : null}
                  </h3>
                  <span className="text-[11px] text-stone-600">
                    {pl(lang, "Round", "राउंड")} {heat.round_number} •{" "}
                    {pl(lang, "Heat", "हीट")} #{heat.heat_number}
                  </span>
                </div>
                <HeatParticipantTable
                  rows={members}
                  blankRows={members.length === 0 ? Math.max(6, extraBlanks) : 1}
                  lang={lang}
                  showHeatColumn={false}
                />
              </div>
            );
          })}
        </div>
      ) : (
        /* Single Check-in & Heat Assignment List */
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-stone-700">
            <span className="font-bold text-stone-900">
              {pl(
                lang,
                "Participant Check-in & Heat / Finish Record",
                "प्रतिभागी उपस्थिति एवं हीट / परिणाम सूची",
              )}
            </span>
            <span>
              {pl(lang, "Total Heats Run", "कुल हीट्स")}: _______
            </span>
          </div>
          <HeatParticipantTable
            rows={category.participants}
            blankRows={
              category.participants.length === 0
                ? Math.max(10, extraBlanks)
                : Math.max(2, extraBlanks)
            }
            lang={lang}
            showHeatColumn={true}
          />
        </div>
      )}

      {/* 1st / 2nd / 3rd Finish Block (with Tie Space) */}
      <footer className="mt-5 break-inside-avoid space-y-4 border-t-2 border-stone-900 pt-3 print:mt-4 print:break-inside-avoid">
        <div>
          <h3 className="mb-2 text-sm font-extrabold uppercase tracking-wide text-stone-950">
            {pl(
              lang,
              "Final Podium Record (Extra lines provided for joint / tied winners)",
              "अंतिम पोडियम परिणाम (संयुक्त / बराबर विजेताओं हेतु अतिरिक्त स्थान)",
            )}
          </h3>
          <div className="overflow-x-auto print:overflow-visible">
            <table className="w-full min-w-[480px] border-collapse border border-stone-800 text-xs print:min-w-0">
              <thead>
                <tr className="bg-stone-100">
                  <th className="w-24 border border-stone-700 px-2 py-1.5 text-left font-bold">
                    {pl(lang, "Place", "स्थान")}
                  </th>
                  <th className="border border-stone-700 px-2 py-1.5 text-left font-bold">
                    {pl(lang, "Winner Name", "विजेता का नाम")}
                  </th>
                  <th className="w-[24%] border border-stone-700 px-2 py-1.5 text-left font-bold">
                    {pl(lang, "Village / Unit", "गाँव / इकाई")}
                  </th>
                  <th className="w-[22%] border border-stone-700 px-2 py-1.5 text-left font-bold">
                    {pl(lang, "Time / Remark", "समय / टिप्पणी")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {([1, 2, 3] as const).map((rank) => {
                  const existing = podiumByRank[rank];
                  const label =
                    rank === 1
                      ? pl(lang, "1st Place", "प्रथम स्थान")
                      : rank === 2
                        ? pl(lang, "2nd Place", "द्वितीय स्थान")
                        : pl(lang, "3rd Place", "तृतीय स्थान");
                  const lineCount = Math.max(2, existing.length + (existing.length > 0 ? 1 : 0));

                  return Array.from({ length: lineCount }).map((_, lineIdx) => {
                    const entry = existing[lineIdx];
                    return (
                      <tr key={`pod-${rank}-${lineIdx}`} className="h-9">
                        {lineIdx === 0 ? (
                          <td
                            rowSpan={lineCount}
                            className="border border-stone-700 bg-stone-50 px-2 py-1.5 align-top font-extrabold"
                          >
                            {label}
                            <div className="mt-1 text-[10px] font-normal text-stone-600">
                              {pl(lang, "(tie allowed)", "(बराबरी मान्य)")}
                            </div>
                          </td>
                        ) : null}
                        <td className="border border-stone-600 px-2 py-1.5 font-semibold">
                          {entry
                            ? paperworkText(lang, entry.display_name, entry.display_name_hi)
                            : ""}
                        </td>
                        <td className="border border-stone-600 px-2 py-1.5 text-stone-800">
                          {entry
                            ? paperworkText(lang, entry.village_unit, entry.village_unit_hi)
                            : ""}
                        </td>
                        <td className="border border-stone-600 px-2 py-1.5 text-stone-800">
                          {entry?.result_note ?? ""}
                        </td>
                      </tr>
                    );
                  });
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Signatures */}
        <div className="grid grid-cols-2 gap-6 pt-3 text-xs sm:grid-cols-3 print:grid-cols-3">
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Referee / Starter", "रेफरी / स्टार्टर")}
            </div>
          </div>
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Timekeeper / Scorer", "टाइमकीपर / स्कोरर")}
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
