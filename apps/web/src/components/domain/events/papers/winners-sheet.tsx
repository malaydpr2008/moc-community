/** Spec 081: first, second and third of every group on as few pages as possible, to call them up and to give the prizes. */
import { groupKind } from "@/lib/events/papers";
import { nameOf, words, type PaperGameRow, type PaperGroupRow } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { PaperHead, PaperPage, Signatures, TABLE, TD, TH, Tick, type PaperCommon } from "./paper-frame";

function Place({ lang, group, rank }: { lang: PaperCommon["lang"]; group: PaperGroupRow; rank: number }) {
  const say = words(lang);
  const here = group.winners.filter((w) => w.rank === rank);
  return (
    <td className={cn(TD, "h-9 w-[26%] py-0.5")}>
      {(here.length ? here : [undefined]).map((w, i) => (
        <span key={i} className="flex items-center gap-1.5 leading-tight">
          <Tick />
          <span className="min-w-0 break-words">
            <span className="font-bold">{w && say(w.display_name, w.display_name_hi)}</span>
            {w && (w.village_unit || w.village_unit_hi) && <span className="block text-[11px] text-stone-700">{say(w.village_unit, w.village_unit_hi)}</span>}
          </span>
        </span>
      ))}
    </td>
  );
}

/** `game`: only this one, and all of its groups. Else the whole event, with a stage programme only if it has places. */
export function WinnersSheet({ games, game, ...c }: PaperCommon & { games: readonly PaperGameRow[]; game?: PaperGameRow }) {
  const { lang } = c;
  const say = words(lang);
  const shown = (game ? [game] : games)
    .map((g) => ({ game: g, groups: g.categories.filter((x) => game || x.winners.length > 0 || groupKind(g, x) !== "stage") }))
    .filter((x) => x.groups.length > 0);
  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} title={say("Winners", "विजेता")} />
      <p className="text-sm">{say("Tick a name when the prize is given.", "पुरस्कार देने पर नाम के आगे ✓ लगाएँ।")}</p>
      <table className={TABLE}>
        <thead>
          <tr>
            <th className={TH}>{say("Group", "समूह")}</th>
            <th className={TH}>{say("1st place", "पहला स्थान")}</th>
            <th className={TH}>{say("2nd place", "दूसरा स्थान")}</th>
            <th className={TH}>{say("3rd place", "तीसरा स्थान")}</th>
          </tr>
        </thead>
        {shown.map(({ game: g, groups }) => (
          <tbody key={g.id}>
            {!game && (
              <tr className="break-inside-avoid break-after-avoid">
                <th colSpan={4} className="border border-stone-800 bg-black px-1.5 py-0.5 text-left text-sm font-bold text-white">
                  {nameOf(lang, g)}
                </th>
              </tr>
            )}
            {groups.map((group) => (
              <tr key={group.id} className="break-inside-avoid">
                <td className={cn(TD, "font-semibold")}>{nameOf(lang, group)}</td>
                {[1, 2, 3].map((rank) => (
                  <Place key={rank} lang={lang} group={group} rank={rank} />
                ))}
              </tr>
            ))}
          </tbody>
        ))}
      </table>
      <Signatures
        lang={lang}
        who={[
          ["Organizer", "आयोजक"],
          ["Date and time", "तारीख और समय"],
        ]}
      />
    </PaperPage>
  );
}
