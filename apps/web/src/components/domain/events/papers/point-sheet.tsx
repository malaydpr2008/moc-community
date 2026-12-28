/**
 * Spec 032 (FR-030): one match of a game played in sets, point by point. Its size, and who serves next, come from the
 * settings of the game.
 */
import { pointBoxes, setSheet } from "@/lib/events/paper-kit";
import { SERVE_WORDS, sideText, words, type PaperGameRow, type PaperGroupRow, type PaperMatchRow } from "@/lib/events/paper-words";
import { rulesFrom } from "@/lib/rally";
import { cn } from "@/lib/utils";

import { MatchBox, PaperHead, PaperPage, Signatures, TABLE, TD, TH, Tick, type PaperCommon } from "./paper-frame";

const SIDES = ["A", "B"] as const;

export function PointSheet({ game, group, match, ...c }: PaperCommon & { game: PaperGameRow; group?: PaperGroupRow; match?: PaperMatchRow }) {
  const { lang } = c;
  const say = words(lang);
  // Beside the points is no room for two languages.
  const small = words(lang === "both" ? "hi" : lang);
  const config = game.template_config as Record<string, unknown>;
  const sheet = setSheet(config, group?.playing);
  const rules = rulesFrom(config);
  const unit = sheet.unit === "Set" ? say("Set", "सेट") : sheet.unit;
  // Only a team changes its servers, and only its scorer needs to know at which points.
  const servers = group?.entry_type === "TEAM" && sheet.players > 2 ? sheet.players : 0;
  // With servers three sets fill the page, so that their lines are lower.
  const names = { A: sideText(lang, match, "a"), B: sideText(lang, match, "b") };
  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} group={group} title={say("Point by point", "अंक दर अंक")}>
        <MatchBox lang={lang} match={match} />
      </PaperHead>
      <div className="grid grid-cols-2 gap-2">
        {SIDES.map((s) => (
          <p key={s} className="flex min-h-10 items-center gap-2 border-2 border-black px-2 py-1">
            <span className="text-xl font-extrabold">{s}</span>
            <span className={names[s].known ? "text-base font-bold leading-5" : "text-sm text-stone-600"}>{names[s].text}</span>
          </p>
        ))}
      </div>
      <p className="text-[11px] leading-4 text-stone-800">
        {[
          say("Cross out the next number of the side that wins the point.", "जो पक्ष अंक जीते, उसका अगला अंक काटें।"),
          say(...SERVE_WORDS[rules.serve_rule ?? "RALLY"]),
          rules.win_by_two &&
            (rules.cap
              ? say(`A set is won with a lead of two points, or with ${rules.cap} points.`, `सेट दो अंक की बढ़त से, या ${rules.cap} अंक पर जीता जाता है।`)
              : say("A set is won with a lead of two points.", "सेट दो अंक की बढ़त से जीता जाता है।")),
          servers > 0 && say("When a side loses the serve, write its points under that server.", "सर्विस जाने पर उस खिलाड़ी के नीचे टीम के अंक लिखें।"),
        ]
          .filter(Boolean)
          .join(" ")}
      </p>
      {sheet.sets.map((points, i) => {
        const { boxes, columns } = pointBoxes(points);
        return (
          <div key={i} className="break-inside-avoid border-2 border-black">
            <div className="flex flex-wrap items-center justify-between gap-x-4 border-b border-black bg-stone-100 px-2 py-1 text-xs">
              <span className="text-sm font-extrabold">
                {unit} {i + 1} · {say(`to ${points}`, `${points} अंक तक`)}
              </span>
              <span className="flex gap-3">
                {say("First serve", "पहली सर्विस")}: <Tick>A</Tick> <Tick>B</Tick>
              </span>
              <span>
                {say("Start", "शुरू")} _____ {say("End", "खत्म")} _____
              </span>
            </div>
            {SIDES.map((s) => (
              <div key={s} className="flex border-b border-stone-700 last:border-b-0">
                <div className="flex w-16 shrink-0 flex-col justify-between border-r border-stone-700 p-1 text-[10px]">
                  <span className="text-base font-extrabold leading-5">{s}</span>
                  {servers > 0 && (
                    <>
                      <span className="leading-tight">{small("Time-outs", "टाइम-आउट")}</span>
                      <span className="flex gap-1">
                        <span className="h-4 w-4 border border-black" />
                        <span className="h-4 w-4 border border-black" />
                      </span>
                    </>
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="grid" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
                    {Array.from({ length: boxes }, (_, n) => (
                      <span
                        key={n}
                        className={cn(
                          "border-b border-r border-stone-400 text-center text-[11px] tabular-nums",
                          servers > 0 ? "py-0.5" : "py-1",
                          n + 1 === points && "bg-stone-300 font-extrabold",
                        )}
                      >
                        {n + 1}
                      </span>
                    ))}
                  </div>
                  {servers > 0 && (
                    <div className="grid" style={{ gridTemplateColumns: `repeat(${servers}, minmax(0, 1fr))` }}>
                      {Array.from({ length: servers }, (_, n) => (
                        <span key={n} className={cn("border-r border-stone-400 px-1 text-[9px] text-stone-700 last:border-r-0", lang === "both" ? "h-6" : "h-7")}>
                          {say("Serve", "सर्विस")} {n + 1}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="w-14 shrink-0 border-l border-stone-700 p-1 text-[10px]">{small("Points", "अंक")}</div>
              </div>
            ))}
          </div>
        );
      })}
      <table className={cn(TABLE, "break-inside-avoid")}>
        <thead>
          <tr>
            <th className={cn(TH, "w-14 text-center")}>{say("Winner", "विजेता")}</th>
            <th className={TH}>{say("Who plays", "कौन खेलेगा")}</th>
            {sheet.sets.map((_, i) => (
              <th key={i} className={cn(TH, "w-[17mm] text-center")}>
                {unit} {i + 1}
              </th>
            ))}
            <th className={cn(TH, "w-[17mm] text-center")}>{say("Won", "जीते")}</th>
          </tr>
        </thead>
        <tbody>
          {SIDES.map((s) => (
            <tr key={s}>
              <td className={cn(TD, "h-9 text-center")}>
                <Tick className="h-5 w-5" />
              </td>
              <td className={TD}>
                <span className="font-extrabold">{s}</span>{" "}
                <span className={names[s].known ? "font-bold" : "text-xs text-stone-600"}>{names[s].text}</span>
              </td>
              {sheet.sets.map((_, i) => (
                <td key={i} className={TD} />
              ))}
              <td className={TD} />
            </tr>
          ))}
        </tbody>
      </table>
      <Signatures
        lang={lang}
        className="pt-7"
        who={[
          ["Scorer", "स्कोरर"],
          ["Referee", "रेफ़री"],
          ["Signature A", "हस्ताक्षर A"],
          ["Signature B", "हस्ताक्षर B"],
        ]}
      />
    </PaperPage>
  );
}
