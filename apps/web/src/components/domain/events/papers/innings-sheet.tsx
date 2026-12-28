/** Spec 031: one innings on paper: the overs, batting and bowling, extras. Its size comes from the overs of the match. */
import { BALL_BOXES, SUPER_OVER, inningsGameSettings, inningsLines, inningsSheetSize } from "@/lib/events/innings-sheet";
import { sideText, words, type PaperGameRow, type PaperGroupRow, type PaperMatchRow } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { EmptyRows, MatchBox, PaperHead, PaperPage, Signatures, TABLE, TD, TH, type PaperCommon } from "./paper-frame";

/** In both languages the words of a small column stand in two lines, not three. */
const NARROW = "px-0.5 text-center text-[10px]";

const HEIGHT = { 28: "h-7", 24: "h-6", 20: "h-5", 18: "h-[18px]" } as const;

export function InningsSheet({
  game,
  group,
  match,
  innings,
  superOver = false,
  ...c
}: PaperCommon & { game: PaperGameRow; group?: PaperGroupRow; match?: PaperMatchRow; innings: 1 | 2; superOver?: boolean }) {
  const { lang } = c;
  const say = words(lang);
  const settings = inningsGameSettings(game.template_config as Record<string, unknown>);
  const overs = superOver ? SUPER_OVER.overs : (match?.overs ?? settings.overs);
  const size = superOver
    ? { battingRows: SUPER_OVER.batters, bowlingRows: SUPER_OVER.bowlers }
    : inningsSheetSize(overs, group?.playing ?? settings.playing);
  const lines = inningsLines(overs, size, lang === "both");
  const both = match ? [sideText(lang, match, "a").text, sideText(lang, match, "b").text].filter(Boolean).join(" – ") : "";
  return (
    <PaperPage lang={lang} className={lines.close ? "space-y-2" : undefined}>
      <PaperHead
        {...c}
        game={game}
        group={group}
        title={superOver ? say(`Super over, innings ${innings}`, `सुपर ओवर, पारी ${innings}`) : say(`Innings ${innings}`, `पारी ${innings}`)}
        sub={both}
      >
        <MatchBox lang={lang} match={match} />
      </PaperHead>
      <p className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span>{say("Batting", "बैटिंग")}: ______________________</span>
        <span>
          {say("Overs", "ओवर")}: <strong>{overs}</strong>
        </span>
        {superOver && <span>{say("Two wickets end it.", "दो विकेट पर पारी खत्म।")}</span>}
        {innings === 2 && (
          <span>
            {say("To win", "जीत के लिए")}: ______ {say("runs", "रन")}
          </span>
        )}
      </p>
      <table className={TABLE}>
        <thead>
          <tr>
            <th className={cn(TH, NARROW, "w-10")}>{say("Over", "ओवर")}</th>
            <th className={cn(TH, "w-[21%]")}>{say("Bowler", "गेंदबाज़")}</th>
            {Array.from({ length: BALL_BOXES }, (_, i) => (
              <th key={i} className={cn(TH, "text-center")}>
                {i < 6 ? i + 1 : "+"}
              </th>
            ))}
            <th className={cn(TH, NARROW, "w-11")}>{say("Runs", "रन")}</th>
            <th className={cn(TH, NARROW, "w-12")}>{say("Total", "कुल")}</th>
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: overs }, (_, i) => (
            <tr key={i} className="break-inside-avoid">
              <td className={cn(TD, "py-0 text-center font-bold leading-none", HEIGHT[lines.over])}>{i + 1}</td>
              <td className={TD} />
              {Array.from({ length: BALL_BOXES }, (_, j) => (
                <td key={j} className={cn(TD, j >= 6 && "bg-stone-200")} />
              ))}
              <td className={TD} />
              <td className={TD} />
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-[10px] leading-3.5 text-stone-700">
        {say(
          "In each box: the runs, • no run, W wicket, Wd wide, Nb no-ball, B bye, Lb leg bye. Grey boxes are for balls that are bowled again.",
          "हर खाने में: रन, • कोई रन नहीं, W विकेट, Wd वाइड, Nb नो-बॉल, B बाई, Lb लेग-बाई। धूसर खाने दोबारा डाली गेंदों के लिए।",
        )}
      </p>
      <div className="grid grid-cols-[3fr_2fr] gap-3">
        <table className={cn(TABLE, "self-start")}>
          <thead>
            <tr>
              <th className={cn(TH, "w-7")}>#</th>
              <th className={TH}>{say("Batter", "बल्लेबाज़")}</th>
              <th className={cn(TH, "w-[22%]")}>{say("How out", "कैसे आउट")}</th>
              <th className={cn(TH, NARROW, "w-9")}>{say("Runs", "रन")}</th>
              <th className={cn(TH, NARROW, "w-9")}>{say("Balls", "गेंद")}</th>
              <th className={cn(TH, "w-7 text-center")}>4</th>
              <th className={cn(TH, "w-7 text-center")}>6</th>
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: size.battingRows }, (_, i) => (
              <tr key={i} className="break-inside-avoid">
                <td className={cn(TD, "py-0", HEIGHT[lines.player])}>{i + 1}</td>
                {Array.from({ length: 6 }, (_, j) => (
                  <td key={j} className={cn(TD, "py-0")} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="space-y-2">
          <table className={TABLE}>
            <thead>
              <tr>
                <th className={TH}>{say("Bowler", "गेंदबाज़")}</th>
                <th className={cn(TH, NARROW, "w-10")}>{say("Overs", "ओवर")}</th>
                <th className={cn(TH, NARROW, "w-9")}>{say("Runs", "रन")}</th>
                <th className={cn(TH, NARROW, "w-10")}>{say("Wkts", "विकेट")}</th>
              </tr>
            </thead>
            <tbody>
              <EmptyRows rows={size.bowlingRows} cells={4} className={cn("py-0", HEIGHT[lines.player])} />
            </tbody>
          </table>
          <div className={cn("border border-stone-700 text-xs", lines.close ? "space-y-1 p-1.5" : "space-y-1.5 p-2")}>
            <p>{say("Extras", "एक्स्ट्रा")}: B ___ Lb ___ Wd ___ Nb ___</p>
            <p className="font-bold">
              {say("Total", "कुल")}: ______ / ____ {say("Overs", "ओवर")}: ____
            </p>
            <div>
              {say("Score at each wicket", "हर विकेट पर स्कोर")}
              <div className="mt-1 grid grid-cols-5 gap-1">
                {Array.from({ length: superOver ? SUPER_OVER.wickets : Math.min(10, size.battingRows - 1) }, (_, i) => (
                  <span key={i} className="h-5 border border-stone-600 px-0.5 text-[10px]">
                    {i + 1}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
      {innings === 2 && (
        <p className={cn("border-2 border-black px-2 text-sm font-bold", lines.close ? "py-1" : "py-2")}>
          {say("Result", "परिणाम")}: ______________________________________
        </p>
      )}
      <Signatures
        lang={lang}
        className={lines.close ? "pt-5" : "pt-7"}
        who={[
          ["Scorer", "स्कोरर"],
          ["Umpire", "अंपायर"],
          ["Both captains", "दोनों कप्तान"],
        ]}
      />
    </PaperPage>
  );
}
