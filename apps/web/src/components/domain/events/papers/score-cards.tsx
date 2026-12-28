/** Spec 081: one small card for each match, four on a page, to cut apart. Whoever scores ticks the winner and brings it back. */
import * as React from "react";

import { SheetHead } from "@/components/domain/events/document-header";
import { inningsGameSettings } from "@/lib/events/innings-sheet";
import { setSheet } from "@/lib/events/paper-kit";
import { byParts, mayEndLevel } from "@/lib/events/papers";
import { nameOf, sideText, words, type PaperGameRow, type PaperGroupRow, type PaperMatchRow } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { MatchBox, PaperPage, TABLE, TD, TH, Tick, type PaperCommon } from "./paper-frame";

const ON_A_PAGE = 4;

export interface CardOf {
  group?: PaperGroupRow;
  match?: PaperMatchRow;
}

/** The boxes to fill in, by the settings of the game. Below the name of a box stands how far it goes. */
function boxesOf(
  game: PaperGameRow,
  group: PaperGroupRow | undefined,
  match: PaperMatchRow | undefined,
  lang: PaperCommon["lang"],
): { name: string; to?: string }[] {
  const say = words(lang);
  // Short, and on a sheet in both languages only once: the number says it.
  const small = words(lang === "both" ? "hi" : lang);
  const config = game.template_config as Record<string, unknown>;
  switch (game.template_type) {
    case "SETS_POINTS": {
      const { sets, unit } = setSheet(config, group?.playing);
      const name = unit === "Set" ? say("Set", "सेट") : unit;
      return [...sets.map((points, i) => ({ name: `${name} ${i + 1}`, to: small(`to ${points}`, `${points} तक`) })), { name: say("Won", "जीते") }];
    }
    case "CRICKET_INNINGS": {
      const overs = match?.overs ?? inningsGameSettings(config).overs;
      return [{ name: say("Runs", "रन") }, { name: say("Wickets", "विकेट") }, { name: say("Overs", "ओवर"), to: small(`of ${overs}`, `${overs} में से`) }];
    }
    case "WIN_DRAW_LOSS":
      return [{ name: say("Points", "अंक") }];
    default:
      return [{ name: "1" }, { name: "2" }, { name: "3" }, { name: say("Total", "कुल") }];
  }
}

function Card({ game, group, match, ...c }: PaperCommon & CardOf & { game: PaperGameRow }) {
  const { lang, event } = c;
  const say = words(lang);
  // What is small stands on a card in both languages only once.
  const once = lang === "both" ? "hi" : lang;
  const config = game.template_config as Record<string, unknown>;
  const boxes = boxesOf(game, group, match, lang);
  const level = mayEndLevel(config, game.template_type, { category_format: group?.format, stage: match?.stage });
  return (
    <article className="flex h-[64.5mm] flex-col justify-between overflow-hidden border-2 border-black px-[3mm] py-[2mm]">
      <div className="flex items-start gap-3">
        {/* In both languages the name of the organization would fill two lines, and the card has no room for them. */}
        <SheetHead small slug={event.slug} lang={once} beside={lang === "both" ? undefined : say(event.title, event.title_hi)}>
          <h3 className="line-clamp-2 break-words text-base font-extrabold leading-5">{[nameOf(lang, game), nameOf(lang, group)].filter(Boolean).join(" · ")}</h3>
        </SheetHead>
        <MatchBox flat lang={lang} match={match} />
      </div>
      <table className={TABLE}>
        <thead>
          <tr>
            <th className={cn(TH, "w-[13mm] py-0.5 text-center text-sm")}>✓</th>
            <th className={cn(TH, "py-0.5")}>{say("Tick the winner", "विजेता पर ✓ लगाएँ")}</th>
            {boxes.map((box) => (
              <th key={box.name} className={cn(TH, "w-[17mm] whitespace-nowrap px-0.5 py-0.5 text-center text-[10px]")}>
                {box.name}
                {box.to && <span className="block font-normal">{box.to}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {(["a", "b"] as const).map((side) => {
            const who = sideText(lang, match, side);
            const village = match && words(once)(match[`side_${side}_village`], match[`side_${side}_village_hi`]);
            return (
              <tr key={side}>
                <td className={cn(TD, "h-[10mm] py-0 text-center")}>
                  <Tick className="h-[5.5mm] w-[5.5mm]" />
                </td>
                <td className={cn(TD, "py-0 leading-tight")}>
                  <span className="mr-1.5 font-extrabold">{side.toUpperCase()}</span>
                  <span className={who.known ? "text-[15px] font-bold" : "text-xs text-stone-600"}>{who.text}</span>
                  {who.known && village && <span className="text-[11px] text-stone-700"> · {village}</span>}
                </td>
                {boxes.map((box) => (
                  <td key={box.name} className={cn(TD, "py-0")} />
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="flex flex-wrap items-center gap-x-4 text-[11px] leading-4">
        {level && <Tick>{say("Level", "बराबर")}</Tick>}
        <Tick>{say("The other side did not come", "दूसरा पक्ष नहीं आया")}</Tick>
        {Boolean(config.track_queen) && (
          <span className="text-[10px]">{say("Draw a ring round the points of the side that took the queen.", "क्वीन लेने वाले के अंकों पर गोला बनाएँ।")}</span>
        )}
      </p>
      <div className="grid grid-cols-3 gap-4 text-[11px] leading-3">
        {[say("Scorer", "स्कोरर"), `${say("Signature", "हस्ताक्षर")} A`, `${say("Signature", "हस्ताक्षर")} B`].map((text) => (
          <p key={text} className="flex h-[8mm] items-end gap-1.5">
            <span className="shrink-0">{text}</span>
            <span className="flex-1 border-b border-black" />
          </p>
        ))}
      </div>
    </article>
  );
}

export function ScoreCards({ cards, game, ...c }: PaperCommon & { cards: readonly CardOf[]; game: PaperGameRow }) {
  return byParts(cards, ON_A_PAGE).map((part, i) => (
    <PaperPage key={i} lang={c.lang} className="space-y-[3mm]">
      {part.map((card, n) => (
        <Card key={n} {...c} {...card} game={game} />
      ))}
    </PaperPage>
  ));
}
