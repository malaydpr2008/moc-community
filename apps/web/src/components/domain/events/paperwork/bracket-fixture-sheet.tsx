import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import { PersonNumber } from "./paper-frame";
import {
  PAPERWORK_PRINT_EXACT_STYLE,
  categoryFormatLabel,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  paperworkText,
  pl,
  type PaperworkCategory,
  type PaperworkFestivalInfo,
  type PaperworkLang,
  type PaperworkMatch,
  type PaperworkModule,
} from "./paperwork-types";

export interface BracketFixtureSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category: PaperworkCategory;
  lang: PaperworkLang;
  generatedAt: string;
  /** Used when the category is undrawn (no matches) to generate blank bracket slots. */
  blankCount?: number;
  className?: string;
}

function renderSide(
  name: string | null | undefined,
  nameHi: string | null | undefined,
  village: string | null | undefined,
  villageHi: string | null | undefined,
  seed: number | null | undefined,
  lang: PaperworkLang,
  tbdLabel: string,
) {
  const fullName = paperworkText(lang, name, nameHi);
  const fullVillage = paperworkText(lang, village, villageHi);
  if (!fullName) {
    return (
      <span className="text-stone-500 italic">{tbdLabel}</span>
    );
  }
  return (
    <div className="min-w-0 leading-snug">
      <div className="break-words font-semibold text-stone-950">
        {seed ? (
          <span className="mr-1 inline-block rounded border border-stone-500 px-1 text-[11px] font-bold tabular-nums">
            #{seed}
          </span>
        ) : null}
        <span>{fullName}</span>
      </div>
      {fullVillage ? (
        <div className="break-words text-xs text-stone-700">{fullVillage}</div>
      ) : null}
    </div>
  );
}

function groupByRound(matches: PaperworkMatch[]): Array<{
  roundNumber: number;
  roundLabel: string;
  matches: PaperworkMatch[];
}> {
  const map = new Map<
    number,
    { roundNumber: number; roundLabelEn: string; roundLabelHi: string; matches: PaperworkMatch[] }
  >();
  for (const m of matches) {
    let bucket = map.get(m.round_number);
    if (!bucket) {
      bucket = {
        roundNumber: m.round_number,
        roundLabelEn: (m.round_label ?? "").trim(),
        roundLabelHi: (m.round_label_hi ?? "").trim(),
        matches: [],
      };
      map.set(m.round_number, bucket);
    }
    bucket.matches.push(m);
  }
  return [...map.values()]
    .sort((a, b) => a.roundNumber - b.roundNumber)
    .map((b) => ({
      roundNumber: b.roundNumber,
      roundLabel:
        b.roundLabelEn || b.roundLabelHi
          ? `${b.roundLabelEn}|||${b.roundLabelHi}`
          : "",
      matches: [...b.matches].sort(
        (x, y) =>
          (x.bracket_position ?? x.match_number) -
          (y.bracket_position ?? y.match_number),
      ),
    }));
}

function roundHeading(roundNumber: number, encoded: string, lang: PaperworkLang): string {
  if (encoded) {
    const [en = "", hi = ""] = encoded.split("|||");
    return paperworkText(lang, en, hi);
  }
  return `${pl(lang, "Round", "राउंड")} ${roundNumber}`;
}

function MatchCardTable({
  matches,
  lang,
  showGroup = false,
}: {
  matches: PaperworkMatch[];
  lang: PaperworkLang;
  showGroup?: boolean;
}) {
  const tbd = pl(lang, "TBD / Winner", "निर्धारित होना शेष");
  const byeLabel = pl(lang, "BYE", "बाई");

  return (
    <div className="overflow-x-auto print:overflow-visible">
      <table className="w-full min-w-[540px] border-collapse border border-stone-800 text-sm text-stone-950 print:min-w-0 print:text-xs">
        <thead>
          <tr className="bg-stone-100 text-left print:bg-stone-100">
            <th className="w-14 border border-stone-700 px-2 py-1.5 font-bold">
              {pl(lang, "M#", "क्र.")}
            </th>
            {showGroup ? (
              <th className="w-16 border border-stone-700 px-2 py-1.5 font-bold">
                {pl(lang, "Group", "ग्रुप")}
              </th>
            ) : null}
            <th className="w-[26%] border border-stone-700 px-2 py-1.5 font-bold">
              {pl(lang, "Side A", "पक्ष A")}
            </th>
            <th className="w-14 border border-stone-700 px-2 py-1.5 text-center font-bold">
              {pl(lang, "Score", "अंक")}
            </th>
            <th className="w-[26%] border border-stone-700 px-2 py-1.5 font-bold">
              {pl(lang, "Side B", "पक्ष B")}
            </th>
            <th className="w-14 border border-stone-700 px-2 py-1.5 text-center font-bold">
              {pl(lang, "Score", "अंक")}
            </th>
            <th className="w-[18%] border border-stone-700 px-2 py-1.5 font-bold">
              {pl(lang, "Winner", "विजेता")}
            </th>
          </tr>
        </thead>
        <tbody>
          {matches.map((m) => (
            <tr
              key={`${m.match_number}-${m.round_number}-${m.bracket_position ?? 0}`}
              className="break-inside-avoid print:break-inside-avoid"
            >
              <td className="border border-stone-600 px-2 py-2 align-middle font-bold tabular-nums">
                <div>#{m.match_number}</div>
                {m.court_or_table ? (
                  <div className="text-[11px] font-normal text-stone-700">
                    {m.court_or_table}
                  </div>
                ) : null}
              </td>
              {showGroup ? (
                <td className="border border-stone-600 px-2 py-2 align-middle font-semibold">
                  {m.group_label || "—"}
                </td>
              ) : null}
              <td className="border border-stone-600 px-2 py-2 align-middle">
                {renderSide(
                  m.side_a_name,
                  m.side_a_name_hi,
                  m.side_a_village,
                  m.side_a_village_hi,
                  m.side_a_seed,
                  lang,
                  tbd,
                )}
              </td>
              <td className="h-10 border border-stone-600 px-2 py-2 text-center align-middle">
                <div className="mx-auto h-7 w-10 rounded-sm border border-stone-500 bg-white" />
              </td>
              <td className="border border-stone-600 px-2 py-2 align-middle">
                {m.is_bye ? (
                  <span className="inline-block rounded border border-stone-700 bg-stone-100 px-2 py-0.5 text-xs font-bold uppercase tracking-wider text-stone-800">
                    {byeLabel}
                  </span>
                ) : (
                  renderSide(
                    m.side_b_name,
                    m.side_b_name_hi,
                    m.side_b_village,
                    m.side_b_village_hi,
                    m.side_b_seed,
                    lang,
                    tbd,
                  )
                )}
              </td>
              <td className="h-10 border border-stone-600 px-2 py-2 text-center align-middle">
                {m.is_bye ? (
                  <span className="text-xs text-stone-400">—</span>
                ) : (
                  <div className="mx-auto h-7 w-10 rounded-sm border border-stone-500 bg-white" />
                )}
              </td>
              <td className="border border-stone-600 px-2 py-2 align-bottom">
                {m.is_bye ? (
                  <span className="text-xs italic text-stone-600">
                    {pl(lang, "Advance", "अगले राउंड में")}
                  </span>
                ) : (
                  <div className="h-6 border-b border-dotted border-stone-600" />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * Printable A4 Bracket & Fixture Sheet supporting Knockout, Groups + Knockout,
 * Round-Robin cross-tables, and blank bracket slots when a category is undrawn.
 */
export function BracketFixtureSheet({
  festival,
  module,
  category,
  lang,
  generatedAt,
  blankCount = 0,
  className = "",
}: BracketFixtureSheetProps) {
  const dateRange = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);
  const venue = paperworkText(lang, festival.venue, festival.venue_hi);
  const generatedText = formatPaperworkDateTime(lang, generatedAt);
  const moduleName = paperworkText(lang, module.name, module.name_hi);
  const categoryName = paperworkText(lang, category.name, category.name_hi);
  const formatName = categoryFormatLabel(category.format, lang);

  const hasMatches = category.matches.length > 0;
  const isRoundRobin = category.format === "ROUND_ROBIN";
  const isGroupsKnockout = category.format === "GROUPS_KNOCKOUT";

  const groupMatches = isGroupsKnockout
    ? category.matches.filter(
        (m) => Boolean((m.group_label ?? "").trim()) && m.stage !== "KNOCKOUT",
      )
    : [];
  const knockoutMatches = isGroupsKnockout
    ? category.matches.filter(
        (m) => m.stage === "KNOCKOUT" || !(m.group_label ?? "").trim(),
      )
    : category.matches;

  const groupLabels = isGroupsKnockout
    ? [...new Set(groupMatches.map((m) => (m.group_label ?? "").trim()).filter(Boolean))].sort()
    : [];

  const knockoutRounds = groupByRound(knockoutMatches);

  // When undrawn, determine how many blank bracket match slots to print.
  const effectiveBlankMatches =
    !hasMatches
      ? Math.max(
          blankCount > 0 ? blankCount : 0,
          category.participants.length > 0
            ? Math.ceil(category.participants.length / 2)
            : 4,
        )
      : 0;

  return (
    <section
      style={PAPERWORK_PRINT_EXACT_STYLE}
      className={`mx-auto w-full max-w-[210mm] rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto ${className}`}
    >
      {/* Sheet Header */}
      <header className="mb-4 border-b-2 border-stone-900 pb-3 print:mb-3 print:pb-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
            <p className="text-xs font-bold uppercase tracking-wider text-stone-600">
              {pl(lang, "Bracket & Fixture Sheet", "ड्रॉ एवं मैच सूची")}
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
          <div className="rounded border border-stone-700 bg-stone-100 px-2.5 py-1 text-right text-xs">
            <div className="font-bold text-stone-900">{formatName}</div>
            {category.draw_state ? (
              <div className="text-stone-700">{category.draw_state}</div>
            ) : null}
          </div>
        </div>

        <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-stone-300 pt-2 text-sm print:text-xs">
          <div className="min-w-0 break-words">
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
          <div className="text-xs text-stone-600 tabular-nums">
            {pl(lang, "Generated", "निर्मित")}: {generatedText || "—"}
          </div>
        </div>
      </header>

      {/* Round-Robin Matrix (if applicable and participants exist) */}
      {isRoundRobin && category.participants.length > 0 ? (
        <div className="mb-4 break-inside-avoid print:mb-3 print:break-inside-avoid">
          <h3 className="mb-1.5 text-sm font-bold text-stone-900">
            {pl(lang, "Round-Robin Standings Matrix", "राउंड रॉबिन अंक तालिका")}
          </h3>
          <div className="overflow-x-auto print:overflow-visible">
            <table className="w-full border-collapse border border-stone-800 text-xs">
              <thead>
                <tr className="bg-stone-100">
                  <th className="w-8 border border-stone-700 px-1.5 py-1 text-center">#</th>
                  <th className="border border-stone-700 px-2 py-1 text-left">
                    {pl(lang, "Participant / Team", "प्रतिभागी / टीम")}
                  </th>
                  {category.participants.map((p) => (
                    <th
                      key={`rr-col-${p.registration_id}`}
                      className="w-8 border border-stone-700 px-1 py-1 text-center tabular-nums"
                    >
                      {p.serial_no}
                    </th>
                  ))}
                  <th className="w-9 border border-stone-700 px-1 py-1 text-center">
                    {pl(lang, "W", "जी")}
                  </th>
                  <th className="w-9 border border-stone-700 px-1 py-1 text-center">
                    {pl(lang, "D", "ब")}
                  </th>
                  <th className="w-9 border border-stone-700 px-1 py-1 text-center">
                    {pl(lang, "L", "हा")}
                  </th>
                  <th className="w-11 border border-stone-700 px-1 py-1 text-center">
                    {pl(lang, "Pts", "अंक")}
                  </th>
                  <th className="w-11 border border-stone-700 px-1 py-1 text-center">
                    {pl(lang, "Rank", "स्थान")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {category.participants.map((rowP) => (
                  <tr key={`rr-row-${rowP.registration_id}`}>
                    <td className="border border-stone-600 px-1.5 py-1.5 text-center font-bold tabular-nums">
                      {rowP.serial_no}
                    </td>
                    <td className="border border-stone-600 px-2 py-1.5">
                      <div className="font-semibold">
                        {paperworkText(lang, rowP.display_name, rowP.display_name_hi)}
                      </div>
                      {rowP.village_unit || rowP.village_unit_hi ? (
                        <div className="text-[11px] text-stone-600">
                          {paperworkText(lang, rowP.village_unit, rowP.village_unit_hi)}
                        </div>
                      ) : null}
                    </td>
                    {category.participants.map((colP) => (
                      <td
                        key={`rr-cell-${rowP.registration_id}-${colP.registration_id}`}
                        className={`h-8 border border-stone-600 ${
                          rowP.registration_id === colP.registration_id
                            ? "bg-stone-300"
                            : "bg-white"
                        }`}
                      />
                    ))}
                    <td className="border border-stone-600" />
                    <td className="border border-stone-600" />
                    <td className="border border-stone-600" />
                    <td className="border border-stone-600" />
                    <td className="border border-stone-600" />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {/* Groups Stage (Groups + Knockout) */}
      {isGroupsKnockout && groupLabels.length > 0 ? (
        <div className="mb-4 space-y-4 print:mb-3 print:space-y-3">
          {groupLabels.map((grp) => {
            const grpMatches = groupMatches.filter(
              (m) => (m.group_label ?? "").trim() === grp,
            );
            return (
              <div key={`grp-${grp}`} className="break-inside-avoid print:break-inside-avoid">
                <h3 className="mb-1.5 text-sm font-bold text-stone-900">
                  {pl(lang, "Group", "ग्रुप")} {grp}
                </h3>
                <MatchCardTable matches={grpMatches} lang={lang} />
                <div className="mt-1.5 grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded border border-stone-500 px-2 py-1.5">
                    {pl(lang, "Qualifier 1", "क्वालिफायर 1")}:{" "}
                    <span className="inline-block w-36 border-b border-dotted border-stone-600" />
                  </div>
                  <div className="rounded border border-stone-500 px-2 py-1.5">
                    {pl(lang, "Qualifier 2", "क्वालिफायर 2")}:{" "}
                    <span className="inline-block w-36 border-b border-dotted border-stone-600" />
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      ) : null}

      {/* Drawn Matches Grouped by Round */}
      {hasMatches && knockoutRounds.length > 0 ? (
        <div className="space-y-4 print:space-y-3">
          {isGroupsKnockout ? (
            <h3 className="text-sm font-extrabold uppercase tracking-wide text-stone-900">
              {pl(lang, "Knockout Stage", "नॉकआउट चरण")}
            </h3>
          ) : null}

          {knockoutRounds.map((round) => (
            <div
              key={`round-${round.roundNumber}`}
              className="break-inside-avoid print:break-inside-avoid"
            >
              <h4 className="mb-1.5 text-sm font-bold text-stone-900">
                {roundHeading(round.roundNumber, round.roundLabel, lang)}
              </h4>
              <MatchCardTable matches={round.matches} lang={lang} />
            </div>
          ))}
        </div>
      ) : null}

      {/* Undrawn Blank Bracket Slots */}
      {!hasMatches ? (
        <div className="space-y-4 print:space-y-3">
          <div className="rounded border border-dashed border-stone-600 bg-stone-50 px-3 py-2 text-xs text-stone-700">
            {pl(
              lang,
              "Blank manual draw template — fill pairings, scores, and winner directly on paper.",
              "रिक्त मैनुअल ड्रॉ प्रपत्र — जोड़ी, अंक और विजेता सीधे कागज़ पर लिखें।",
            )}
          </div>

          {category.participants.length > 0 ? (
            <div className="break-inside-avoid print:break-inside-avoid">
              <h3 className="mb-1.5 text-sm font-bold text-stone-900">
                {pl(lang, "Registered Entries", "पंजीकृत प्रविष्टियाँ")} ({category.participants.length})
              </h3>
              <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 print:grid-cols-2">
                {category.participants.map((p) => (
                  <div
                    key={p.registration_id}
                    className="flex items-baseline gap-2 rounded border border-stone-400 px-2 py-1 text-xs"
                  >
                    <span className="font-bold tabular-nums">{p.serial_no}.</span>
                    <span className="min-w-0 flex-1 break-words font-semibold">
                      {paperworkText(lang, p.display_name, p.display_name_hi)}
                      <PersonNumber of={p} />
                    </span>
                    {p.village_unit || p.village_unit_hi ? (
                      <span className="shrink-0 text-[11px] text-stone-600">
                        {paperworkText(lang, p.village_unit, p.village_unit_hi)}
                      </span>
                    ) : null}
                    {p.seed_number ? (
                      <span className="shrink-0 rounded border border-stone-500 px-1 text-[10px] font-bold">
                        S{p.seed_number}
                      </span>
                    ) : null}
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          <div className="overflow-x-auto print:overflow-visible">
            <table className="w-full min-w-[500px] border-collapse border border-stone-800 text-sm print:min-w-0 print:text-xs">
              <thead>
                <tr className="bg-stone-100 text-left">
                  <th className="w-16 border border-stone-700 px-2 py-1.5 font-bold">
                    {pl(lang, "Slot", "क्र.")}
                  </th>
                  <th className="w-[30%] border border-stone-700 px-2 py-1.5 font-bold">
                    {pl(lang, "Side A", "पक्ष A")}
                  </th>
                  <th className="w-14 border border-stone-700 px-2 py-1.5 text-center font-bold">
                    {pl(lang, "Score", "अंक")}
                  </th>
                  <th className="w-[30%] border border-stone-700 px-2 py-1.5 font-bold">
                    {pl(lang, "Side B", "पक्ष B")}
                  </th>
                  <th className="w-14 border border-stone-700 px-2 py-1.5 text-center font-bold">
                    {pl(lang, "Score", "अंक")}
                  </th>
                  <th className="border border-stone-700 px-2 py-1.5 font-bold">
                    {pl(lang, "Winner", "विजेता")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: effectiveBlankMatches }).map((_, idx) => (
                  <tr key={`blank-slot-${idx}`} className="h-11 break-inside-avoid">
                    <td className="border border-stone-600 px-2 py-2 font-bold tabular-nums">
                      #{idx + 1}
                    </td>
                    <td className="border border-stone-600 px-2 py-2" />
                    <td className="border border-stone-600 px-2 py-2" />
                    <td className="border border-stone-600 px-2 py-2" />
                    <td className="border border-stone-600 px-2 py-2" />
                    <td className="border border-stone-600 px-2 py-2" />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {/* Podium Summary & Signature Footer */}
      <footer className="mt-5 break-inside-avoid space-y-4 border-t-2 border-stone-800 pt-3 print:mt-4 print:space-y-3 print:break-inside-avoid">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 print:grid-cols-3 text-xs">
          <div className="rounded border border-stone-700 p-2">
            <div className="font-bold">{pl(lang, "1st Place", "प्रथम स्थान")}</div>
            <div className="mt-4 border-b border-dotted border-stone-700" />
          </div>
          <div className="rounded border border-stone-700 p-2">
            <div className="font-bold">{pl(lang, "2nd Place", "द्वितीय स्थान")}</div>
            <div className="mt-4 border-b border-dotted border-stone-700" />
          </div>
          <div className="rounded border border-stone-700 p-2">
            <div className="font-bold">{pl(lang, "3rd Place", "तृतीय स्थान")}</div>
            <div className="mt-4 border-b border-dotted border-stone-700" />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-6 pt-3 text-xs sm:grid-cols-3 print:grid-cols-3">
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Referee / Umpire", "रेफरी / निर्णायक")}
            </div>
          </div>
          <div>
            <div className="h-7 border-b border-stone-800" />
            <div className="mt-1 font-semibold text-stone-700">
              {pl(lang, "Scorer", "स्कोरर")}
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
