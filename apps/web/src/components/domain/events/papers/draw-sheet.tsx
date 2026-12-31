/** Spec 081: all matches of one group with time, place and result: to hang up, and to write on. */
import * as React from "react";

import { byParts, CROSS_TABLE, leagueParts } from "@/lib/events/papers";
import {
  paperWhen,
  roundText,
  sideText,
  words,
  type Named,
  type PaperGameRow,
  type PaperGroupRow,
  type PaperMatchRow,
  type PaperWinner,
} from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { HeadCode } from "./code-sheets";
import { EmptyRows, PaperHead, PaperPage, PersonLine, RunningName, Signatures, TABLE, TD, TH, type PaperCommon } from "./paper-frame";

type Lang = PaperCommon["lang"];

const FORMAT: Record<string, [string, string]> = {
  KNOCKOUT: ["Knockout", "नॉकआउट"],
  ROUND_ROBIN: ["League: everyone plays everyone", "लीग: सबका मुकाबला सबसे"],
  GROUPS_KNOCKOUT: ["Groups, then knockout", "पहले समूह, फिर नॉकआउट"],
};

function Side({ lang, match, side }: { lang: Lang; match: PaperMatchRow; side: "a" | "b" }) {
  const say = words(lang);
  const who = sideText(lang, match, side);
  const won = match.winner_side === side.toUpperCase();
  const village = say(match[`side_${side}_village`], match[`side_${side}_village_hi`]);
  return (
    <td className={cn(TD, "h-10 w-[27%]", won && "bg-stone-200")}>
      <span className={cn("block break-words leading-tight", who.known ? "font-bold" : "text-xs text-stone-600")}>
        {won && "✓ "}
        {who.text}
      </span>
      {who.known && village && <span className="block text-[11px] leading-tight text-stone-700">{village}</span>}
    </td>
  );
}

/** The matches under each other, with a line for each round. */
function Matches({ lang, matches, of }: { lang: Lang; matches: readonly PaperMatchRow[]; of: readonly Named[] }) {
  const say = words(lang);
  const rounds = new Map<string, PaperMatchRow[]>();
  for (const m of matches) {
    const name = roundText(lang, m);
    rounds.set(name, [...(rounds.get(name) ?? []), m]);
  }
  return (
    <table className={TABLE}>
      <thead>
        <RunningName lang={lang} columns={5} of={of} />
        <tr>
          <th className={cn(TH, "w-9 text-center")}>{say("No.", "क्र.")}</th>
          <th className={cn(TH, "w-[19%]")}>{say("Time and place", "समय और जगह")}</th>
          <th className={TH}>{say("Side A", "पक्ष A")}</th>
          <th className={TH}>{say("Side B", "पक्ष B")}</th>
          <th className={cn(TH, "w-[21%]")}>{say("Result", "परिणाम")}</th>
        </tr>
      </thead>
      {[...rounds].map(([name, list]) => (
        <tbody key={name}>
          <tr className="break-inside-avoid break-after-avoid">
            <th colSpan={5} className="border border-stone-800 bg-black px-1.5 py-0.5 text-left text-xs font-bold text-white">
              {name}
            </th>
          </tr>
          {list.map((m) => (
            <tr key={m.match_number} className="break-inside-avoid">
              <td className={cn(TD, "text-center font-bold tabular-nums")}>{m.match_number}</td>
              {m.is_bye ? (
                <td colSpan={4} className={TD}>
                  {m.side_a_registration_id || m.side_a_name ? (
                    <>
                      <span className="font-bold">{sideText(lang, m, "a").text}</span>{" "}
                      <span className="text-xs text-stone-700">{say("goes on without a match", "बिना मैच के आगे")}</span>
                    </>
                  ) : (
                    <span className="text-xs text-stone-700">{say("No match here", "यहाँ कोई मैच नहीं")}</span>
                  )}
                </td>
              ) : (
                <>
                  <td className={cn(TD, "text-xs leading-tight")}>
                    {paperWhen(lang, m.scheduled_at)}
                    {m.court_or_table && <span className="block font-bold">{m.court_or_table}</span>}
                  </td>
                  <Side lang={lang} match={m} side="a" />
                  <Side lang={lang} match={m} side="b" />
                  <td className={cn(TD, "text-xs")}>
                    {m.status === "WALKOVER" ? (m.winner_side ? say("Walkover", "वॉकओवर") : say("Neither side came", "कोई पक्ष नहीं आया")) : m.status === "CANCELLED" ? say("Not played", "नहीं हुआ") : m.score}
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      ))}
    </table>
  );
}

/** Everybody against everybody, to fill in by hand. With too many for a page only the sums. */
function League({ lang, people }: { lang: Lang; people: PaperGroupRow["participants"] }) {
  const say = words(lang);
  const cross = people.length <= CROSS_TABLE;
  const sums: [string, string][] = [
    ["Won", "जीत"],
    ["Level", "बराबर"],
    ["Lost", "हार"],
    ["Points", "अंक"],
    ["Place", "स्थान"],
  ];
  return (
    <table className={TABLE}>
      <thead>
        <tr>
          <th className={cn(TH, "w-7 text-center")}>#</th>
          <th className={TH}>{say("Name", "नाम")}</th>
          {cross &&
            people.map((p, i) => (
              <th key={p.registration_id} className={cn(TH, "w-9 text-center")}>
                {i + 1}
              </th>
            ))}
          {sums.map(([english, hindi]) => (
            <th key={english} className={cn(TH, "w-11 text-center text-[10px]")}>
              {say(english, hindi)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {people.map((p, row) => (
          <tr key={p.registration_id} className="break-inside-avoid">
            <td className={cn(TD, "text-center font-bold")}>{row + 1}</td>
            <td className={TD}>
              <PersonLine lang={lang} of={p} />
            </td>
            {cross && people.map((other, i) => <td key={other.registration_id} className={cn(TD, "h-9", i === row && "bg-stone-400")} />)}
            {sums.map(([english]) => (
              <td key={english} className={TD} />
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The first three with a line each; filled in once they are known. */
export function PlacesLine({ lang, winners }: { lang: Lang; winners: readonly PaperWinner[] }) {
  const say = words(lang);
  const places: [number, string, string][] = [
    [1, "1st", "पहला"],
    [2, "2nd", "दूसरा"],
    [3, "3rd", "तीसरा"],
  ];
  return (
    <div className="grid break-inside-avoid grid-cols-3 gap-2 pt-1">
      {places.map(([rank, english, hindi]) => (
        <div key={rank} className="flex min-h-11 items-center gap-2 border-2 border-black px-2 py-1">
          <span className="shrink-0 text-sm font-extrabold">{say(english, hindi)}</span>
          <span className="min-w-0 break-words text-[13px] font-bold leading-tight">
            {winners
              .filter((w) => w.rank === rank)
              .map((w) => say(w.display_name, w.display_name_hi))
              .join(", ")}
          </span>
        </div>
      ))}
    </div>
  );
}

export function DrawSheet({ game, group, ...c }: PaperCommon & { game: PaperGameRow; group: PaperGroupRow }) {
  const { lang } = c;
  const say = words(lang);
  const { matches, participants } = group;
  const format = FORMAT[group.format];
  const entries = `${participants.length} ${say(group.entry_type === "TEAM" ? "teams" : "entries", group.entry_type === "TEAM" ? "टीमें" : "एंट्री")}`;
  const inGroups = group.format === "GROUPS_KNOCKOUT" ? matches.filter((m) => m.group_label && m.stage !== "KNOCKOUT") : [];
  const rest = matches.filter((m) => !inGroups.includes(m));
  const parts = group.format === "ROUND_ROBIN" ? leagueParts(participants, matches) : inGroups.length ? leagueParts(participants, inGroups) : [];

  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} group={group} title={say("Draw and matches", "ड्रॉ और मैच")} sub={[format && say(...format), entries].filter(Boolean).join(" · ")}>
        <HeadCode {...c} code={{ kind: "matches", slug: game.slug, name: game, group }} />
      </PaperHead>
      {matches.length === 0 ? (
        <NoDraw lang={lang} people={participants} />
      ) : (
        <>
          {parts.map(({ letter, people }) => (
            <div key={letter} className="space-y-2">
              {/* A table to compare everybody with everybody is of use only in one piece. */}
              <div className={cn("space-y-2", people.length <= CROSS_TABLE && "break-inside-avoid")}>
                {letter && (
                  <h3 className="break-after-avoid text-base font-extrabold">
                    {say("Group", "समूह")} {letter}
                  </h3>
                )}
                <League lang={lang} people={people} />
              </div>
              {letter && inGroups.length > 0 && <Matches lang={lang} of={[game, group]} matches={inGroups.filter((m) => m.group_label === letter)} />}
            </div>
          ))}
          {inGroups.length > 0 && rest.length > 0 && <h3 className="break-after-avoid text-base font-extrabold">{say("Knockout", "नॉकआउट")}</h3>}
          {rest.length > 0 && <Matches lang={lang} of={[game, group]} matches={rest} />}
        </>
      )}
      <PlacesLine lang={lang} winners={group.winners} />
      <Signatures
        lang={lang}
        who={[
          ["Referee", "रेफ़री"],
          ["Organizer", "आयोजक"],
        ]}
      />
    </PaperPage>
  );
}

/** Before the draw: the names to draw from, and pairs to write in. */
function NoDraw({ lang, people }: { lang: Lang; people: PaperGroupRow["participants"] }) {
  const say = words(lang);
  const half = Math.ceil(people.length / 2);
  return (
    <>
      <p className="border border-stone-700 px-2 py-1.5 text-sm font-semibold">
        {say("There is no draw yet. Write the pairs here, or make the draw on the site and print again.", "अभी ड्रॉ नहीं बना है। जोड़ियाँ यहाँ लिखें, या साइट पर ड्रॉ बनाकर फिर से छापें।")}
      </p>
      {people.length > 0 && (
        <div className="grid grid-cols-2 gap-x-6">
          {byParts(people, half).map((part, i) => (
            <ol key={i} className="divide-y divide-stone-400">
              {part.map((p, n) => (
                <li key={p.registration_id} className="flex break-inside-avoid gap-2 py-1 text-[13px]">
                  <span className="w-6 shrink-0 text-right font-bold tabular-nums">{i * half + n + 1}.</span>
                  <PersonLine lang={lang} of={p} />
                </li>
              ))}
            </ol>
          ))}
        </div>
      )}
      <table className={TABLE}>
        <thead>
          <tr>
            <th className={cn(TH, "w-9")}>{say("No.", "क्र.")}</th>
            <th className={cn(TH, "w-[17%]")}>{say("Time and place", "समय और जगह")}</th>
            <th className={TH}>{say("Side A", "पक्ष A")}</th>
            <th className={TH}>{say("Side B", "पक्ष B")}</th>
            <th className={cn(TH, "w-[21%]")}>{say("Result", "परिणाम")}</th>
          </tr>
        </thead>
        <tbody>
          <EmptyRows rows={Math.max(8, people.length - 1)} cells={5} />
        </tbody>
      </table>
    </>
  );
}
