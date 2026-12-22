import { DocumentFooter } from "@/components/domain/events/document-footer";
import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  PAPERWORK_PRINT_EXACT_STYLE,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  paperworkText,
  pl,
  templateScorecardTitle,
  type PaperworkCategory,
  type PaperworkFestivalInfo,
  type PaperworkLang,
  type PaperworkMatch,
  type PaperworkModule,
} from "./paperwork-types";

export interface MatchScorecardSheetProps {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  /** Optional category; omit when printing blank module-level scorecards. */
  category?: PaperworkCategory;
  /** Optional explicit matches list; defaults to `category?.matches ?? []`. */
  matches?: PaperworkMatch[];
  lang: PaperworkLang;
  generatedAt: string;
  /** Number of blank template scorecards to generate (per selected game module). */
  blankCount?: number;
  className?: string;
}

interface CardItem {
  key: string;
  match?: PaperworkMatch;
  blankIndex?: number;
}

function chunkItems<T>(items: T[], size: number): T[][] {
  if (size <= 0) return [items];
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) {
    out.push(items.slice(i, i + size));
  }
  return out;
}

function CardHeader({
  festival,
  module,
  category,
  match,
  blankIndex,
  lang,
  generatedAt,
}: {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  category?: PaperworkCategory;
  match?: PaperworkMatch;
  blankIndex?: number;
  lang: PaperworkLang;
  generatedAt: string;
}) {
  const title = templateScorecardTitle(module.template_type, lang);
  const moduleName = paperworkText(lang, module.name, module.name_hi);
  const categoryName = category
    ? paperworkText(lang, category.name, category.name_hi)
    : "";
  const dateRange = formatPaperworkDateRange(lang, festival.start_date, festival.end_date);

  return (
    <div className="mb-3 border-b-2 border-stone-900 pb-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
          <div className="text-[11px] font-bold uppercase tracking-wider text-stone-600">
            {title}
          </div>
          <div className="break-words text-base font-extrabold text-stone-950">
            {paperworkText(lang, festival.title, festival.title_hi)}
          </div>
          <div className="mt-0.5 text-xs text-stone-700">
            <span className="font-bold">{moduleName}</span>
            {categoryName ? (
              <>
                {" • "}
                <span>{categoryName}</span>
              </>
            ) : null}
            {dateRange ? (
              <>
                {" • "}
                <span>{dateRange}</span>
              </>
            ) : null}
          </div>
        </div>
        <div className="shrink-0 rounded border border-stone-800 bg-stone-100 px-2 py-1 text-right text-xs">
          {match ? (
            <>
              <div className="font-extrabold tabular-nums">
                {pl(lang, "Match", "मैच")} #{match.match_number}
              </div>
              {match.round_label || match.round_label_hi ? (
                <div className="text-[11px] text-stone-700">
                  {paperworkText(lang, match.round_label, match.round_label_hi)}
                </div>
              ) : null}
              {match.court_or_table ? (
                <div className="text-[11px] text-stone-700">{match.court_or_table}</div>
              ) : null}
            </>
          ) : (
            <>
              <div className="font-bold">
                {pl(lang, "Blank Card", "रिक्त कार्ड")} #{blankIndex ?? 1}
              </div>
              <div className="text-[11px] text-stone-600">
                {pl(lang, "Match #", "मैच क्र.")}: ______
              </div>
            </>
          )}
        </div>
      </div>
      <div className="mt-1 flex flex-wrap justify-between gap-2 text-[11px] text-stone-600">
        <span>
          {pl(lang, "Court / Table / Ground", "कोर्ट / टेबल / मैदान")}:{" "}
          {match?.court_or_table || "_________________"}
        </span>
        <span className="tabular-nums">
          {pl(lang, "Generated", "निर्मित")}:{" "}
          {formatPaperworkDateTime(lang, generatedAt) || "—"}
        </span>
      </div>
    </div>
  );
}

function SideLabel({
  label,
  name,
  nameHi,
  village,
  villageHi,
  seed,
  lang,
}: {
  label: string;
  name?: string | null;
  nameHi?: string | null;
  village?: string | null;
  villageHi?: string | null;
  seed?: number | null;
  lang: PaperworkLang;
}) {
  const fullName = paperworkText(lang, name, nameHi);
  const fullVillage = paperworkText(lang, village, villageHi);
  return (
    <div className="min-w-0">
      <div className="text-[10px] font-bold uppercase tracking-wider text-stone-600">
        {label}
      </div>
      {fullName ? (
        <div className="break-words text-sm font-bold text-stone-950">
          {seed ? (
            <span className="mr-1 rounded border border-stone-500 px-1 text-[10px] tabular-nums">
              #{seed}
            </span>
          ) : null}
          {fullName}
        </div>
      ) : (
        <div className="mt-3 border-b border-dotted border-stone-700" />
      )}
      {fullVillage ? (
        <div className="break-words text-xs text-stone-700">{fullVillage}</div>
      ) : !fullName ? (
        <div className="mt-1 text-[10px] text-stone-500">
          {pl(lang, "Village / Unit", "गाँव / इकाई")}: ________________
        </div>
      ) : null}
    </div>
  );
}

function SignatureRow({ lang }: { lang: PaperworkLang }) {
  return (
    <div className="mt-3 grid grid-cols-3 gap-4 border-t border-stone-400 pt-2 text-[11px]">
      <div>
        <div className="h-6 border-b border-stone-700" />
        <div className="mt-0.5 font-semibold text-stone-700">
          {pl(lang, "Side A / Captain", "पक्ष A / कप्तान")}
        </div>
      </div>
      <div>
        <div className="h-6 border-b border-stone-700" />
        <div className="mt-0.5 font-semibold text-stone-700">
          {pl(lang, "Side B / Captain", "पक्ष B / कप्तान")}
        </div>
      </div>
      <div>
        <div className="h-6 border-b border-stone-700" />
        <div className="mt-0.5 font-semibold text-stone-700">
          {pl(lang, "Referee / Umpire", "रेफरी / निर्णायक")}
        </div>
      </div>
    </div>
  );
}

function SetsPointsBody({
  module,
  match,
  lang,
}: {
  module: PaperworkModule;
  match?: PaperworkMatch;
  lang: PaperworkLang;
}) {
  const cfg = module.template_config ?? {};
  const bestOfRaw = Number(cfg.best_of ?? 3);
  const bestOf = Number.isFinite(bestOfRaw)
    ? Math.min(7, Math.max(1, Math.round(bestOfRaw)))
    : 3;
  const unitLabel = String(cfg.unit_label ?? "Set").trim() || "Set";
  const pointsToWin = Number(cfg.points_to_win ?? 0);
  const trackBonus = Boolean(cfg.track_queen);

  return (
    <div className="space-y-3 text-xs">
      <div className="flex flex-wrap gap-3 text-[11px] text-stone-700">
        <span>
          <strong>{pl(lang, "Format", "प्रारूप")}:</strong>{" "}
          {pl(lang, `Best of ${bestOf}`, `${bestOf} में से श्रेष्ठ`)} ({unitLabel})
        </span>
        {pointsToWin > 0 ? (
          <span>
            <strong>{pl(lang, "Target", "लक्ष्य")}:</strong> {pointsToWin}{" "}
            {pl(lang, "pts", "अंक")}
          </span>
        ) : null}
      </div>

      <table className="w-full border-collapse border border-stone-800">
        <thead>
          <tr className="bg-stone-100">
            <th className="w-[36%] border border-stone-700 px-2 py-1.5 text-left">
              {pl(lang, "Side / Player / Team", "पक्ष / खिलाड़ी / टीम")}
            </th>
            {Array.from({ length: bestOf }).map((_, i) => (
              <th
                key={`set-col-${i}`}
                className="border border-stone-700 px-1.5 py-1.5 text-center"
              >
                {unitLabel} {i + 1}
              </th>
            ))}
            {trackBonus ? (
              <th className="w-16 border border-stone-700 px-1.5 py-1.5 text-center">
                {pl(lang, "Bonus", "बोनस")}
              </th>
            ) : null}
            <th className="w-16 border border-stone-700 px-1.5 py-1.5 text-center">
              {pl(lang, "Won", "जीत")}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr className="h-12">
            <td className="border border-stone-600 px-2 py-1.5">
              <SideLabel
                label="Side A"
                name={match?.side_a_name}
                nameHi={match?.side_a_name_hi}
                village={match?.side_a_village}
                villageHi={match?.side_a_village_hi}
                seed={match?.side_a_seed}
                lang={lang}
              />
            </td>
            {Array.from({ length: bestOf }).map((_, i) => (
              <td key={`a-set-${i}`} className="border border-stone-600" />
            ))}
            {trackBonus ? <td className="border border-stone-600" /> : null}
            <td className="border border-stone-600" />
          </tr>
          <tr className="h-12">
            <td className="border border-stone-600 px-2 py-1.5">
              <SideLabel
                label="Side B"
                name={match?.side_b_name}
                nameHi={match?.side_b_name_hi}
                village={match?.side_b_village}
                villageHi={match?.side_b_village_hi}
                seed={match?.side_b_seed}
                lang={lang}
              />
            </td>
            {Array.from({ length: bestOf }).map((_, i) => (
              <td key={`b-set-${i}`} className="border border-stone-600" />
            ))}
            {trackBonus ? <td className="border border-stone-600" /> : null}
            <td className="border border-stone-600" />
          </tr>
        </tbody>
      </table>

      <div className="flex flex-wrap items-center gap-6 pt-1 text-xs">
        <span className="font-bold">{pl(lang, "Winner", "विजेता")}:</span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800" />
          {pl(lang, "Side A", "पक्ष A")}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800" />
          {pl(lang, "Side B", "पक्ष B")}
        </span>
        <span className="ml-auto text-stone-700">
          {pl(lang, "Winner Name", "विजेता का नाम")}: ______________________
        </span>
      </div>
    </div>
  );
}

function WinDrawLossBody({
  module,
  match,
  lang,
}: {
  module: PaperworkModule;
  match?: PaperworkMatch;
  lang: PaperworkLang;
}) {
  const cfg = module.template_config ?? {};
  const allowDraw = cfg.allow_draw !== false;
  const timeControl =
    typeof cfg.default_time_control === "string" ? cfg.default_time_control : "";

  return (
    <div className="space-y-3 text-xs">
      {timeControl ? (
        <div className="text-[11px] text-stone-700">
          <strong>{pl(lang, "Time Control", "समय नियंत्रण")}:</strong> {timeControl}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 print:grid-cols-2">
        <div className="rounded border border-stone-700 p-2.5">
          <SideLabel
            label={pl(lang, "Side A", "पक्ष A")}
            name={match?.side_a_name}
            nameHi={match?.side_a_name_hi}
            village={match?.side_a_village}
            villageHi={match?.side_a_village_hi}
            seed={match?.side_a_seed}
            lang={lang}
          />
          <div className="mt-2 flex items-center justify-between border-t border-stone-300 pt-1.5">
            <span>{pl(lang, "Points / Score", "अंक / स्कोर")}:</span>
            <span className="inline-block h-6 w-14 border border-stone-700" />
          </div>
        </div>

        <div className="rounded border border-stone-700 p-2.5">
          <SideLabel
            label={pl(lang, "Side B", "पक्ष B")}
            name={match?.side_b_name}
            nameHi={match?.side_b_name_hi}
            village={match?.side_b_village}
            villageHi={match?.side_b_village_hi}
            seed={match?.side_b_seed}
            lang={lang}
          />
          <div className="mt-2 flex items-center justify-between border-t border-stone-300 pt-1.5">
            <span>{pl(lang, "Points / Score", "अंक / स्कोर")}:</span>
            <span className="inline-block h-6 w-14 border border-stone-700" />
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-5 rounded border border-stone-700 bg-stone-50 px-3 py-2">
        <span className="font-bold">{pl(lang, "Result", "परिणाम")}:</span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800 bg-white" />
          {pl(lang, "Side A Win", "पक्ष A जीत")}
        </span>
        {allowDraw ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-4 w-4 border-2 border-stone-800 bg-white" />
            {pl(lang, "Draw", "बराबरी")}
          </span>
        ) : null}
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800 bg-white" />
          {pl(lang, "Side B Win", "पक्ष B जीत")}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 text-[11px] text-stone-700">
        <div>{pl(lang, "Start Time", "प्रारंभ समय")}: ________________</div>
        <div>{pl(lang, "End Time", "समाप्ति समय")}: ________________</div>
      </div>
      <div className="h-8 rounded border border-stone-400 px-2 py-1 text-[10px] text-stone-500">
        {pl(lang, "Official Remark / Tie-Break", "आधिकारिक टिप्पणी / टाई-ब्रेक")}
      </div>
    </div>
  );
}

function InningsScorecardBody({
  module,
  match,
  lang,
}: {
  module: PaperworkModule;
  match?: PaperworkMatch;
  lang: PaperworkLang;
}) {
  const cfg = module.template_config ?? {};
  const oversPerSide = Number(cfg.overs_per_side ?? 10) || 10;

  return (
    <div className="space-y-3 text-xs">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 print:grid-cols-2">
        <div className="rounded border border-stone-700 p-2">
          <SideLabel
            label={pl(lang, "Team A", "टीम A")}
            name={match?.side_a_name}
            nameHi={match?.side_a_name_hi}
            village={match?.side_a_village}
            villageHi={match?.side_a_village_hi}
            seed={match?.side_a_seed}
            lang={lang}
          />
        </div>
        <div className="rounded border border-stone-700 p-2">
          <SideLabel
            label={pl(lang, "Team B", "टीम B")}
            name={match?.side_b_name}
            nameHi={match?.side_b_name_hi}
            village={match?.side_b_village}
            villageHi={match?.side_b_village_hi}
            seed={match?.side_b_seed}
            lang={lang}
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-stone-600 bg-stone-50 px-2.5 py-1.5 text-[11px]">
        <span>
          <strong>{pl(lang, "Overs / Side", "ओवर / टीम")}:</strong> {oversPerSide}
        </span>
        <span>
          <strong>{pl(lang, "Toss Won By", "टॉस विजेता")}:</strong>{" "}
          [ ] {pl(lang, "Team A", "टीम A")} &nbsp; [ ] {pl(lang, "Team B", "टीम B")}
        </span>
        <span>
          <strong>{pl(lang, "Elected To", "चुना")}:</strong>{" "}
          [ ] {pl(lang, "Bat", "बल्लेबाज़ी")} &nbsp; [ ] {pl(lang, "Bowl", "गेंदबाज़ी")}
        </span>
      </div>

      {[1, 2].map((inning) => (
        <div
          key={`innings-${inning}`}
          className="break-inside-avoid rounded border-2 border-stone-800 p-2.5 print:break-inside-avoid"
        >
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-stone-400 pb-1">
            <h4 className="font-extrabold text-stone-950">
              {inning === 1
                ? pl(lang, "1st Innings Summary", "प्रथम पारी सारांश")
                : pl(lang, "2nd Innings Summary", "द्वितीय पारी सारांश")}
            </h4>
            <span className="text-[11px]">
              {pl(lang, "Batting Team", "बल्लेबाज़ी टीम")}: _______________________
            </span>
          </div>

          {/* Summary KPI boxes */}
          <div className="mb-2 grid grid-cols-5 gap-1.5 text-center text-[11px]">
            {[
              pl(lang, "Runs", "रन"),
              pl(lang, "Wickets", "विकेट"),
              pl(lang, "Overs", "ओवर"),
              pl(lang, "Extras", "अतिरिक्त"),
              pl(lang, "Total", "कुल"),
            ].map((lbl) => (
              <div key={`${inning}-${lbl}`} className="rounded border border-stone-700 p-1">
                <div className="text-[10px] font-bold text-stone-600">{lbl}</div>
                <div className="h-6" />
              </div>
            ))}
          </div>

          {/* Batting & Bowling compact tally */}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 print:grid-cols-2">
            <table className="w-full border-collapse border border-stone-700 text-[11px]">
              <thead>
                <tr className="bg-stone-100">
                  <th className="border border-stone-600 px-1.5 py-1 text-left">
                    {pl(lang, "Top Batters", "प्रमुख बल्लेबाज़")}
                  </th>
                  <th className="w-10 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "R", "रन")}
                  </th>
                  <th className="w-10 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "B", "गें.")}
                  </th>
                  <th className="w-12 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "4/6", "4/6")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 6 }).map((_, idx) => (
                  <tr key={`bat-${inning}-${idx}`} className="h-6">
                    <td className="border border-stone-500 px-1" />
                    <td className="border border-stone-500" />
                    <td className="border border-stone-500" />
                    <td className="border border-stone-500" />
                  </tr>
                ))}
              </tbody>
            </table>

            <table className="w-full border-collapse border border-stone-700 text-[11px]">
              <thead>
                <tr className="bg-stone-100">
                  <th className="border border-stone-600 px-1.5 py-1 text-left">
                    {pl(lang, "Bowlers", "गेंदबाज़")}
                  </th>
                  <th className="w-10 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "O", "ओ.")}
                  </th>
                  <th className="w-10 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "R", "रन")}
                  </th>
                  <th className="w-10 border border-stone-600 px-1 py-1 text-center">
                    {pl(lang, "W", "वि.")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 6 }).map((_, idx) => (
                  <tr key={`bowl-${inning}-${idx}`} className="h-6">
                    <td className="border border-stone-500 px-1" />
                    <td className="border border-stone-500" />
                    <td className="border border-stone-500" />
                    <td className="border border-stone-500" />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      <div className="grid grid-cols-1 gap-2 rounded border border-stone-700 bg-stone-50 p-2 sm:grid-cols-2 print:grid-cols-2">
        <div>
          <span className="font-bold">{pl(lang, "Target", "लक्ष्य")}:</span> _______________
        </div>
        <div>
          <span className="font-bold">{pl(lang, "Result / Winner", "परिणाम / विजेता")}:</span>{" "}
          ________________________
        </div>
        <div className="sm:col-span-2 print:col-span-2">
          <span className="font-bold">{pl(lang, "Margin (runs / wickets)", "अंतर (रन / विकेट)")}:</span>{" "}
          ______________________________________
        </div>
      </div>
    </div>
  );
}

function GenericScoreBody({
  module,
  match,
  lang,
}: {
  module: PaperworkModule;
  match?: PaperworkMatch;
  lang: PaperworkLang;
}) {
  const cfg = module.template_config ?? {};
  const scoreUnit = String(cfg.score_unit ?? "Points").trim() || "Points";
  const allowDraw = cfg.allow_draw !== false;

  return (
    <div className="space-y-3 text-xs">
      <div className="text-[11px] text-stone-700">
        <strong>{pl(lang, "Scoring Unit", "अंक इकाई")}:</strong> {scoreUnit}
      </div>

      <table className="w-full border-collapse border border-stone-800">
        <thead>
          <tr className="bg-stone-100">
            <th className="w-[34%] border border-stone-700 px-2 py-1.5 text-left">
              {pl(lang, "Side / Participant", "पक्ष / प्रतिभागी")}
            </th>
            {[1, 2, 3, 4].map((r) => (
              <th key={`gen-r-${r}`} className="border border-stone-700 px-1 py-1.5 text-center">
                {pl(lang, `Rd ${r}`, `राउंड ${r}`)}
              </th>
            ))}
            <th className="w-20 border border-stone-700 px-1.5 py-1.5 text-center">
              {pl(lang, "Total", "कुल")}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr className="h-12">
            <td className="border border-stone-600 px-2 py-1.5">
              <SideLabel
                label="Side A"
                name={match?.side_a_name}
                nameHi={match?.side_a_name_hi}
                village={match?.side_a_village}
                villageHi={match?.side_a_village_hi}
                seed={match?.side_a_seed}
                lang={lang}
              />
            </td>
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
          </tr>
          <tr className="h-12">
            <td className="border border-stone-600 px-2 py-1.5">
              <SideLabel
                label="Side B"
                name={match?.side_b_name}
                nameHi={match?.side_b_name_hi}
                village={match?.side_b_village}
                villageHi={match?.side_b_village_hi}
                seed={match?.side_b_seed}
                lang={lang}
              />
            </td>
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
            <td className="border border-stone-600" />
          </tr>
        </tbody>
      </table>

      <div className="flex flex-wrap items-center gap-5 pt-1 text-xs">
        <span className="font-bold">{pl(lang, "Winner", "विजेता")}:</span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800" />
          {pl(lang, "Side A", "पक्ष A")}
        </span>
        {allowDraw ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-4 w-4 border-2 border-stone-800" />
            {pl(lang, "Draw / Tie", "बराबरी")}
          </span>
        ) : null}
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-4 w-4 border-2 border-stone-800" />
          {pl(lang, "Side B", "पक्ष B")}
        </span>
      </div>
    </div>
  );
}

/**
 * Printable A4 Match Scorecards supporting `SETS_POINTS`, `WIN_DRAW_LOSS`,
 * `CRICKET_INNINGS` (rendered using template-derived heading), and `GENERIC_SCORE`.
 * Renders pre-filled matches (excluding BYEs) and/or `blankCount` blank cards.
 */
export function MatchScorecardSheet({
  festival,
  module,
  category,
  matches,
  lang,
  generatedAt,
  blankCount = 0,
  className = "",
}: MatchScorecardSheetProps) {
  const sourceMatches = (matches ?? category?.matches ?? []).filter((m) => !m.is_bye);
  const items: CardItem[] = [];

  for (const m of sourceMatches) {
    items.push({ key: `match-${m.match_number}-${m.round_number}`, match: m });
  }
  const safeBlankCount = Math.min(50, Math.max(0, Math.floor(blankCount)));
  for (let i = 1; i <= safeBlankCount; i += 1) {
    items.push({ key: `blank-${module.id}-${category?.id ?? "mod"}-${i}`, blankIndex: i });
  }

  if (items.length === 0) {
    items.push({ key: `blank-default-${module.id}`, blankIndex: 1 });
  }

  const isInnings = module.template_type === "CRICKET_INNINGS";
  const cardsPerPage = isInnings ? 1 : 2;
  const pages = chunkItems(items, cardsPerPage);

  return (
    <div className={`space-y-4 print:space-y-0 ${className}`}>
      {pages.map((pageCards, pageIdx) => (
        <section
          key={`sc-page-${module.id}-${category?.id ?? "mod"}-${pageIdx}`}
          style={PAPERWORK_PRINT_EXACT_STYLE}
          className="mx-auto w-full max-w-[210mm] space-y-5 rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:space-y-4 print:rounded-none print:border-0 print:p-0 print:shadow-none last:print:break-after-auto"
        >
          {pageCards.map((item) => (
            <article
              key={item.key}
              className="break-inside-avoid rounded-lg border-2 border-stone-900 p-4 print:break-inside-avoid print:rounded-none"
            >
              <CardHeader
                festival={festival}
                module={module}
                category={category}
                match={item.match}
                blankIndex={item.blankIndex}
                lang={lang}
                generatedAt={generatedAt}
              />

              {module.template_type === "SETS_POINTS" ? (
                <SetsPointsBody module={module} match={item.match} lang={lang} />
              ) : module.template_type === "WIN_DRAW_LOSS" ? (
                <WinDrawLossBody module={module} match={item.match} lang={lang} />
              ) : module.template_type === "CRICKET_INNINGS" ? (
                <InningsScorecardBody module={module} match={item.match} lang={lang} />
              ) : (
                <GenericScoreBody module={module} match={item.match} lang={lang} />
              )}

              <SignatureRow lang={lang} />
              <DocumentFooter lang={lang} className="mt-2" />
            </article>
          ))}
        </section>
      ))}
    </div>
  );
}
