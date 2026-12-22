/**
 * Spec 031 Part C: printable A4 sheets for the "Cricket innings" result style, in the spec 030
 * Paperwork Pack: fixtures, team sheets, innings scoresheets (also the super over) and a blank
 * squad form. EN, HI or EN + HI, independent of the screen language.
 *
 * Privacy: names, village and team role only (no phone, dates, family names, notes or fees).
 */
import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  BALL_BOXES,
  SUPER_OVER,
  inningsGameSettings,
  inningsSheetSize,
  onlyMatch,
  teamSheetLines,
} from "@/lib/events/innings-sheet";

import {
  PAPERWORK_PRINT_EXACT_STYLE,
  formatPaperworkDateRange,
  formatPaperworkDateTime,
  paperworkText,
  pl,
  type PaperworkCategory,
  type PaperworkFestivalInfo,
  type PaperworkLang,
  type PaperworkMatch,
  type PaperworkModule,
  type PaperworkParticipant,
} from "./paperwork-types";

export type InningsSheetPart = "fixtures" | "team_sheet" | "innings" | "super_over" | "squad_form";

interface Common {
  festival: PaperworkFestivalInfo;
  module: PaperworkModule;
  lang: PaperworkLang;
  generatedAt: string;
}

const PAGE =
  "mx-auto w-full max-w-[210mm] space-y-3 rounded-xl border border-stone-300 bg-white p-4 text-stone-950 shadow-sm sm:p-6 print:max-w-none print:break-after-page print:space-y-2 print:rounded-none print:border-0 print:p-0 print:shadow-none";
const TH = "border border-stone-800 px-1 py-0.5 text-left text-[10px] font-bold uppercase";
const TD = "border border-stone-700 px-1 py-1 text-xs";
const BOX = "h-6 border border-stone-700";

function Header({
  festival,
  module,
  category,
  title,
  sub,
  lang,
  generatedAt,
}: Common & { category?: PaperworkCategory; title: string; sub?: string }) {
  return (
    <div className="border-b-2 border-stone-900 pb-1.5">
      <DocumentHeader slug={festival.slug} lang={lang} variant="line" />
      <div className="text-[11px] font-bold uppercase tracking-wider text-stone-600">{title}</div>
      <div className="text-base font-extrabold">{paperworkText(lang, festival.title, festival.title_hi)}</div>
      <div className="text-xs text-stone-700">
        <span className="font-bold">{paperworkText(lang, module.name, module.name_hi)}</span>
        {category ? ` · ${paperworkText(lang, category.name, category.name_hi)}` : ""}
        {sub ? ` · ${sub}` : ""}
        {" · "}
        {formatPaperworkDateRange(lang, festival.start_date, festival.end_date)}
      </div>
      <div className="text-[10px] text-stone-500">
        {pl(lang, "Printed", "छपा")}: {formatPaperworkDateTime(lang, generatedAt)}
      </div>
    </div>
  );
}

function Signatures({ lang, who }: { lang: PaperworkLang; who: Array<[string, string]> }) {
  return (
    <div className="grid grid-cols-2 gap-4 pt-3 text-xs sm:grid-cols-3 print:grid-cols-3">
      {who.map(([en, hi]) => (
        <div key={en} className="border-t border-stone-800 pt-1">
          {pl(lang, en, hi)}
        </div>
      ))}
    </div>
  );
}

function sideName(lang: PaperworkLang, m: PaperworkMatch | undefined, side: "a" | "b"): string {
  if (!m) return "";
  if (side === "b" && m.is_bye) return "BYE";
  return side === "a"
    ? paperworkText(lang, m.side_a_name, m.side_a_name_hi)
    : paperworkText(lang, m.side_b_name, m.side_b_name_hi);
}

function roundText(lang: PaperworkLang, m: PaperworkMatch): string {
  return paperworkText(lang, m.round_label, m.round_label_hi) || `${pl(lang, "Round", "राउंड")} ${m.round_number}`;
}

/** Fixtures: every match of the group with its round, sides, ground, time and overs. */
export function InningsFixturesSheet({
  category,
  blankRows = 0,
  ...c
}: Common & { category: PaperworkCategory; blankRows?: number }) {
  const { overs } = inningsGameSettings(c.module.template_config);
  return (
    <section style={PAPERWORK_PRINT_EXACT_STYLE} className={PAGE}>
      <Header {...c} category={category} title={pl(c.lang, "Fixtures", "मैच सूची")} />
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={TH}>#</th>
            <th className={TH}>{pl(c.lang, "Round", "राउंड")}</th>
            <th className={TH}>{pl(c.lang, "Teams", "टीमें")}</th>
            <th className={TH}>{pl(c.lang, "Ground", "मैदान")}</th>
            <th className={TH}>{pl(c.lang, "Time", "समय")}</th>
            <th className={TH}>{pl(c.lang, "Overs", "ओवर")}</th>
            <th className={TH}>{pl(c.lang, "Result", "परिणाम")}</th>
          </tr>
        </thead>
        <tbody>
          {category.matches.map((m) => (
            <tr key={m.match_number} className="break-inside-avoid">
              <td className={TD}>{m.match_number}</td>
              <td className={TD}>{roundText(c.lang, m)}</td>
              <td className={TD}>
                <span className="font-semibold">{sideName(c.lang, m, "a") || "—"}</span>
                {" v "}
                <span className="font-semibold">{sideName(c.lang, m, "b") || "—"}</span>
              </td>
              <td className={TD}>{m.court_or_table ?? ""}</td>
              <td className={TD}>{m.scheduled_at ? formatPaperworkDateTime(c.lang, m.scheduled_at) : ""}</td>
              <td className={TD}>{m.overs ?? overs}</td>
              <td className={`${TD} w-1/4`}>{m.is_bye ? pl(c.lang, "Bye", "बाय") : ""}</td>
            </tr>
          ))}
          {Array.from({ length: blankRows }, (_, i) => (
            <tr key={`blank-${i}`}>
              {Array.from({ length: 7 }, (_, j) => (
                <td key={j} className={`${TD} h-7`} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Team sheet for one side of one match: XI ticks, batting order, captain and keeper marks. */
export function InningsTeamSheet({
  category,
  match,
  team,
  opponent,
  ...c
}: Common & {
  category: PaperworkCategory;
  match?: PaperworkMatch;
  team?: PaperworkParticipant;
  opponent?: string;
}) {
  const { playing } = inningsGameSettings(c.module.template_config);
  const xi = category.playing ?? playing;
  const players = team?.team_players ?? [];
  const lines = teamSheetLines(players.length, category.squad_max, xi);
  const teamName = team ? paperworkText(c.lang, team.display_name, team.display_name_hi) : "";
  return (
    <section style={PAPERWORK_PRINT_EXACT_STYLE} className={PAGE}>
      <Header
        {...c}
        category={category}
        title={pl(c.lang, "Team sheet", "टीम शीट")}
        sub={match ? `${pl(c.lang, "Match", "मैच")} ${match.match_number} · ${roundText(c.lang, match)}` : undefined}
      />
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span>
          {pl(c.lang, "Team", "टीम")}: <span className="font-bold">{teamName || "________________"}</span>
        </span>
        {opponent !== undefined && (
          <span>
            {pl(c.lang, "Against", "विरुद्ध")}: <span className="font-bold">{opponent || "________________"}</span>
          </span>
        )}
        <span>
          {pl(c.lang, `Tick the ${xi} who play; number the batting order`, `खेलने वाले ${xi} पर ✓; बैटिंग क्रम लिखें`)}
        </span>
      </div>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={`${TH} w-8`}>✓</th>
            <th className={`${TH} w-10`}>{pl(c.lang, "Bat", "क्रम")}</th>
            <th className={TH}>{pl(c.lang, "Player", "खिलाड़ी")}</th>
            <th className={TH}>{pl(c.lang, "Village", "गाँव")}</th>
            <th className={`${TH} w-10`}>C</th>
            <th className={`${TH} w-10`}>WK</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: lines }, (_, i) => {
            const p = players[i];
            return (
              <tr key={i} className="break-inside-avoid">
                <td className={`${TD} h-7`} />
                <td className={TD} />
                <td className={TD}>{p ? paperworkText(c.lang, p.name, p.name_hi) : ""}</td>
                <td className={TD}>{p ? paperworkText(c.lang, p.village, p.village_hi) : ""}</td>
                <td className={`${TD} text-center font-bold`}>{p?.is_captain ? "C" : ""}</td>
                <td className={TD} />
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="grid grid-cols-2 gap-3 text-xs">
        <div className="border border-stone-700 p-2">
          {pl(c.lang, "Toss won by", "टॉस जीता")}: ____________ · {pl(c.lang, "chose to", "चुना")}: {pl(c.lang, "bat / bowl", "बैटिंग / गेंदबाज़ी")}
        </div>
        <div className="border border-stone-700 p-2">
          {pl(c.lang, "12th player / substitutes", "12वाँ खिलाड़ी / बदली")}: ____________
        </div>
      </div>
      <Signatures lang={c.lang} who={[["Captain", "कप्तान"], ["Team manager", "टीम मैनेजर"], ["Scorer", "स्कोरर"]]} />
    </section>
  );
}

/** One innings on paper: over grid sized to the overs, batting and bowling cards, extras. */
export function InningsScoreSheet({
  category,
  match,
  innings,
  superOver = false,
  ...c
}: Common & { category?: PaperworkCategory; match?: PaperworkMatch; innings: 1 | 2; superOver?: boolean }) {
  const game = inningsGameSettings(c.module.template_config);
  const overs = superOver ? SUPER_OVER.overs : (match?.overs ?? game.overs);
  const size = inningsSheetSize(overs, category?.playing ?? game.playing);
  const batting = superOver ? SUPER_OVER.batters : size.battingRows;
  const bowling = superOver ? SUPER_OVER.bowlers : size.bowlingRows;
  const title = superOver
    ? pl(c.lang, `Super over · innings ${innings}`, `सुपर ओवर · पारी ${innings}`)
    : pl(c.lang, `Innings ${innings} scoresheet`, `पारी ${innings} स्कोरशीट`);
  const vs = match ? `${sideName(c.lang, match, "a")} v ${sideName(c.lang, match, "b")}` : "";
  return (
    <section style={PAPERWORK_PRINT_EXACT_STYLE} className={PAGE}>
      <Header
        {...c}
        category={category}
        title={title}
        sub={match ? `${pl(c.lang, "Match", "मैच")} ${match.match_number} · ${vs}` : undefined}
      />
      <div className="flex flex-wrap gap-x-6 text-sm">
        <span>{pl(c.lang, "Batting", "बैटिंग")}: ________________</span>
        <span>
          {pl(c.lang, "Overs", "ओवर")}: <span className="font-bold">{overs}</span>
        </span>
        {superOver && <span>{pl(c.lang, "Two wickets end it", "दो विकेट पर पारी खत्म")}</span>}
        {innings === 2 && (
          <span>
            {pl(c.lang, "Target", "लक्ष्य")}: ______ · {pl(c.lang, "needs", "चाहिए")} ______
          </span>
        )}
      </div>

      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={`${TH} w-8`}>{pl(c.lang, "Over", "ओवर")}</th>
            <th className={`${TH} w-28`}>{pl(c.lang, "Bowler", "गेंदबाज़")}</th>
            {Array.from({ length: BALL_BOXES }, (_, i) => (
              <th key={i} className={`${TH} text-center`}>
                {i < 6 ? i + 1 : "+"}
              </th>
            ))}
            <th className={`${TH} w-10`}>{pl(c.lang, "Runs", "रन")}</th>
            <th className={`${TH} w-12`}>{pl(c.lang, "Total", "कुल")}</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: overs }, (_, i) => (
            <tr key={i} className="break-inside-avoid">
              <td className={`${TD} text-center font-bold`}>{i + 1}</td>
              <td className={TD} />
              {Array.from({ length: BALL_BOXES }, (_, j) => (
                <td key={j} className={`${BOX} ${j >= 6 ? "bg-stone-100" : ""}`} />
              ))}
              <td className={TD} />
              <td className={TD} />
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[10px] text-stone-600">
        {pl(
          c.lang,
          "In each box: runs, • for a dot, W wicket, Wd wide, Nb no-ball, B bye, Lb leg bye. Grey boxes are for balls bowled again.",
          "हर खाने में: रन, • खाली गेंद, W विकेट, Wd वाइड, Nb नो-बॉल, B बाई, Lb लेग-बाई। धूसर खाने दोबारा डाली गेंदों के लिए।",
        )}
      </p>

      <div className="grid grid-cols-1 gap-3 print:grid-cols-[3fr_2fr] sm:grid-cols-[3fr_2fr]">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={`${TH} w-6`}>#</th>
              <th className={TH}>{pl(c.lang, "Batter", "बल्लेबाज़")}</th>
              <th className={TH}>{pl(c.lang, "How out", "कैसे आउट")}</th>
              <th className={TH}>{pl(c.lang, "Bowler", "गेंदबाज़")}</th>
              <th className={`${TH} w-8`}>R</th>
              <th className={`${TH} w-8`}>B</th>
              <th className={`${TH} w-7`}>4s</th>
              <th className={`${TH} w-7`}>6s</th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: batting }, (_, i) => (
              <tr key={i} className="break-inside-avoid">
                <td className={`${TD} h-6`}>{i + 1}</td>
                {Array.from({ length: 7 }, (_, j) => (
                  <td key={j} className={TD} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="space-y-2">
          <table className="w-full border-collapse">
            <thead>
              <tr>
                <th className={TH}>{pl(c.lang, "Bowler", "गेंदबाज़")}</th>
                <th className={`${TH} w-7`}>O</th>
                <th className={`${TH} w-7`}>M</th>
                <th className={`${TH} w-7`}>R</th>
                <th className={`${TH} w-7`}>W</th>
                <th className={`${TH} w-7`}>Wd</th>
                <th className={`${TH} w-7`}>Nb</th>
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: bowling }, (_, i) => (
                <tr key={i}>
                  {Array.from({ length: 7 }, (_, j) => (
                    <td key={j} className={`${TD} h-6`} />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <div className="space-y-1 border border-stone-700 p-2 text-xs">
            <div>
              {pl(c.lang, "Extras", "एक्स्ट्रा")}: B ___ Lb ___ Wd ___ Nb ___ = ___
            </div>
            <div className="font-bold">
              {pl(c.lang, "Total", "कुल")}: _____ / _____ {pl(c.lang, "in", "में")} _____ {pl(c.lang, "overs", "ओवर")}
            </div>
            <div>
              {pl(c.lang, "Fall of wickets", "विकेट गिरे")}:
              <div className="mt-1 grid grid-cols-5 gap-1">
                {Array.from({ length: superOver ? 2 : Math.min(10, batting - 1) }, (_, i) => (
                  <div key={i} className="border border-stone-600 px-0.5 text-[10px]">
                    {i + 1}-
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
      {innings === 2 && (
        <div className="border-2 border-stone-900 p-2 text-sm font-bold">
          {pl(c.lang, "Result", "परिणाम")}: ______________________________________________
        </div>
      )}
      <Signatures lang={c.lang} who={[["Scorer", "स्कोरर"], ["Umpire", "अंपायर"], ["Both captains", "दोनों कप्तान"]]} />
    </section>
  );
}

/** Blank squad form a team fills in: names and village only, with the squad maximum. */
export function InningsSquadForm({ category, ...c }: Common & { category?: PaperworkCategory }) {
  const { playing } = inningsGameSettings(c.module.template_config);
  const xi = category?.playing ?? playing;
  const lines = teamSheetLines(0, category?.squad_max, xi);
  return (
    <section style={PAPERWORK_PRINT_EXACT_STYLE} className={PAGE}>
      <Header {...c} category={category} title={pl(c.lang, "Squad form", "टीम फ़ॉर्म")} />
      <p className="text-sm">
        {pl(
          c.lang,
          `Up to ${lines} players; ${xi} play in each match. Write the captain first.`,
          `अधिकतम ${lines} खिलाड़ी; हर मैच में ${xi} खेलेंगे। सबसे पहले कप्तान का नाम लिखें।`,
        )}
      </p>
      <div className="text-sm">
        {pl(c.lang, "Team name", "टीम का नाम")}: ________________________________________
      </div>
      <table className="w-full border-collapse">
        <thead>
          <tr>
            <th className={`${TH} w-8`}>#</th>
            <th className={TH}>{pl(c.lang, "Full name", "पूरा नाम")}</th>
            <th className={TH}>{pl(c.lang, "Village", "गाँव")}</th>
            <th className={`${TH} w-24`}>{pl(c.lang, "Role", "भूमिका")}</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: lines }, (_, i) => (
            <tr key={i}>
              <td className={`${TD} h-8`}>{i + 1}</td>
              <td className={TD}>{i === 0 ? pl(c.lang, "(Captain)", "(कप्तान)") : ""}</td>
              <td className={TD} />
              <td className={TD} />
            </tr>
          ))}
        </tbody>
      </table>
      <Signatures lang={c.lang} who={[["Captain", "कप्तान"], ["Received by", "प्राप्तकर्ता"]]} />
    </section>
  );
}

/** Every chosen sheet for one game, in print order: fixtures, then per match team sheets and
 * innings, then squad forms. `blankCount` adds blank scoresheets and squad forms. With
 * `matchKey` only that match's team sheets and innings print. */
export function InningsGameSheets({
  parts,
  blankCount = 0,
  matchKey = "",
  ...c
}: Common & { parts: ReadonlySet<InningsSheetPart>; blankCount?: number; matchKey?: string }) {
  const nodes: React.ReactNode[] = [];
  const categories = matchKey ? onlyMatch(c.module.categories, matchKey) : c.module.categories;
  for (const cat of categories) {
    if (!matchKey && parts.has("fixtures") && (cat.matches.length > 0 || blankCount > 0)) {
      nodes.push(<InningsFixturesSheet key={`fx-${cat.id}`} {...c} category={cat} blankRows={blankCount} />);
    }
    const byId = new Map(cat.participants.map((p) => [p.registration_id, p]));
    for (const m of cat.matches.filter((x) => !x.is_bye)) {
      if (parts.has("team_sheet")) {
        for (const side of ["a", "b"] as const) {
          const id = side === "a" ? m.side_a_registration_id : m.side_b_registration_id;
          nodes.push(
            <InningsTeamSheet
              key={`ts-${cat.id}-${m.match_number}-${side}`}
              {...c}
              category={cat}
              match={m}
              team={id ? byId.get(id) : undefined}
              opponent={sideName(c.lang, m, side === "a" ? "b" : "a")}
            />,
          );
        }
      }
      if (parts.has("innings")) {
        for (const inn of [1, 2] as const) {
          nodes.push(<InningsScoreSheet key={`in-${cat.id}-${m.match_number}-${inn}`} {...c} category={cat} match={m} innings={inn} />);
        }
      }
      if (parts.has("super_over")) {
        for (const inn of [1, 2] as const) {
          nodes.push(
            <InningsScoreSheet key={`so-${cat.id}-${m.match_number}-${inn}`} {...c} category={cat} match={m} innings={inn} superOver />,
          );
        }
      }
    }
    if (parts.has("team_sheet") && cat.matches.length === 0) {
      for (const p of cat.participants) {
        nodes.push(<InningsTeamSheet key={`ts-${cat.id}-${p.registration_id}`} {...c} category={cat} team={p} />);
      }
    }
  }
  if (matchKey) return nodes.length > 0 ? <div className="space-y-4 print:space-y-0">{nodes}</div> : null;
  const firstCat = c.module.categories[0];
  for (let i = 0; i < blankCount; i += 1) {
    if (parts.has("innings")) {
      nodes.push(<InningsScoreSheet key={`in-blank-${i}-1`} {...c} category={firstCat} innings={1} />);
      nodes.push(<InningsScoreSheet key={`in-blank-${i}-2`} {...c} category={firstCat} innings={2} />);
    }
    if (parts.has("squad_form")) nodes.push(<InningsSquadForm key={`sq-blank-${i}`} {...c} category={firstCat} />);
  }
  if (parts.has("squad_form") && blankCount === 0) {
    nodes.push(<InningsSquadForm key="sq-one" {...c} category={firstCat} />);
  }
  return <div className="space-y-4 print:space-y-0">{nodes}</div>;
}
