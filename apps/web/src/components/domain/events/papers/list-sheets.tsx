/** Spec 081: lists of the people of one group: for a race, for the stage, and for one team. */
import { teamLines } from "@/lib/events/paper-kit";
import { words, type PaperGameRow, type PaperGroupRow, type PaperPerson } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { PlacesLine } from "./draw-sheet";
import { EmptyRows, PaperHead, PaperPage, PersonLine, RunningName, Signatures, TABLE, TD, TH, Tick, WriteLine, type PaperCommon } from "./paper-frame";

type OfGroup = PaperCommon & { game: PaperGameRow; group?: PaperGroupRow };

const count = (lang: PaperCommon["lang"], group: PaperGroupRow | undefined) => {
  const n = group?.participants.length ?? 0;
  if (!n) return undefined;
  return `${n} ${group?.entry_type === "TEAM" ? words(lang)("teams", "टीमें") : words(lang)("entries", "एंट्री")}`;
};

/** People who come on the day are written below the others. */
const spare = (n: number) => (n ? Math.min(5, Math.max(2, 24 - n)) : 20);

/** For races and fun games: who is here, and who comes first, second and third. Nobody counts points. */
export function RaceSheet({ game, group, ...c }: OfGroup) {
  const { lang } = c;
  const say = words(lang);
  const people = group?.participants ?? [];
  const place = new Map((group?.winners ?? []).map((w) => [w.registration_id, w]));
  const places: Record<number, string> = { 1: say("1st", "पहला"), 2: say("2nd", "दूसरा"), 3: say("3rd", "तीसरा") };
  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} group={group} title={say("Names and places", "नाम और स्थान")} sub={count(lang, group)} />
      <p className="text-sm">
        {say("Tick who is here. At the end write 1, 2 and 3.", "जो आए हैं उन पर ✓ लगाएँ। अंत में 1, 2 और 3 लिखें।")}
      </p>
      <table className={TABLE}>
        <thead>
          <RunningName lang={lang} columns={5} of={[game, group]} />
          <tr>
            <th className={cn(TH, "w-9 text-center")}>#</th>
            <th className={cn(TH, "w-14 text-center")}>{say("Here", "आए")}</th>
            <th className={TH}>{say("Name", "नाम")}</th>
            <th className={cn(TH, "w-[24%]")}>{say("Time or remark", "समय या टिप्पणी")}</th>
            <th className={cn(TH, "w-20 text-center")}>{say("Place", "स्थान")}</th>
          </tr>
        </thead>
        <tbody>
          {people.map((p, i) => {
            const won = place.get(p.registration_id);
            return (
              <tr key={p.registration_id} className="break-inside-avoid">
                <td className={cn(TD, "h-9 text-center font-bold tabular-nums")}>{i + 1}</td>
                <td className={cn(TD, "text-center")}>
                  <Tick className="align-middle" />
                </td>
                <td className={TD}>
                  <PersonLine lang={lang} of={p} />
                </td>
                <td className={TD}>{won?.result_note}</td>
                <td className={cn(TD, "text-center font-extrabold")}>{won ? places[won.rank] : ""}</td>
              </tr>
            );
          })}
          <EmptyRows rows={spare(people.length)} cells={5} />
        </tbody>
      </table>
      <PlacesLine lang={lang} winners={group?.winners ?? []} />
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

/** Who is entered for a stage programme, to tick off by hand. There is no order (spec 062). */
export function StageSheet({ game, group, ...c }: OfGroup) {
  const { lang } = c;
  const say = words(lang);
  const name = (p: PaperPerson) => say(p.display_name, p.display_name_hi);
  const people = [...(group?.participants ?? [])].sort((a, b) => name(a).localeCompare(name(b), lang === "en" ? "en" : "hi"));
  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} group={group} title={say("Stage list", "मंच सूची")} sub={count(lang, group)} />
      <table className={TABLE}>
        <thead>
          <RunningName lang={lang} columns={5} of={[game, group]} />
          <tr>
            <th className={cn(TH, "w-9 text-center")}>#</th>
            <th className={cn(TH, "w-14 text-center")}>{say("Here", "आए")}</th>
            <th className={TH}>{say("Name", "नाम")}</th>
            <th className={cn(TH, "w-[34%]")}>{say("What", "क्या प्रस्तुत करेंगे")}</th>
            <th className={cn(TH, "w-16 text-center")}>{say("Done", "हो गया")}</th>
          </tr>
        </thead>
        <tbody>
          {people.map((p, i) => (
            <tr key={p.registration_id} className="break-inside-avoid">
              <td className={cn(TD, "h-9 text-center font-bold tabular-nums")}>{i + 1}</td>
              <td className={cn(TD, "text-center")}>
                <Tick className="align-middle" />
              </td>
              <td className={TD}>
                <PersonLine lang={lang} of={p} />
                {p.team_member_names.length > 0 && <span className="block text-[11px] leading-tight text-stone-700">{p.team_member_names.join(", ")}</span>}
              </td>
              <td className={TD}>{p.performance_title}</td>
              <td className={cn(TD, "text-center")}>
                <Tick className="align-middle" />
              </td>
            </tr>
          ))}
          <EmptyRows rows={spare(people.length)} cells={5} />
        </tbody>
      </table>
    </PaperPage>
  );
}

const MATCHES = [1, 2, 3, 4, 5];

/** The players of one team, the captain first; without a team the same sheet to fill in. */
export function TeamSheet({ game, group, team, ...c }: OfGroup & { team?: PaperPerson }) {
  const { lang } = c;
  const say = words(lang);
  const players = [...(team?.team_players ?? [])].sort((a, b) => Number(b.is_captain) - Number(a.is_captain));
  const config = game.template_config as Record<string, unknown>;
  const lines = teamLines(players.length, group?.squad_max, group?.playing ?? (Number(config.players_per_team) || null));
  const keeper = game.template_type === "CRICKET_INNINGS";
  return (
    <PaperPage lang={lang}>
      <PaperHead {...c} game={game} group={group} title={say("Team", "टीम")} sub={team ? say(team.display_name, team.display_name_hi) : undefined} />
      {!team && <WriteLine label={say("Name of the team", "टीम का नाम")} />}
      <p className="text-sm">
        {team
          ? say("Correct the list. Then tick who plays in each match.", "सूची ठीक करें। फिर हर मैच में खेलने वालों पर ✓ लगाएँ।")
          : say("Write the captain first. Then tick who plays in each match.", "सबसे पहले कप्तान का नाम लिखें। फिर हर मैच में खेलने वालों पर ✓ लगाएँ।")}{" "}
        {keeper && say("C is the captain, K the wicketkeeper.", "C कप्तान है, K विकेटकीपर।")}
      </p>
      <table className={TABLE}>
        <thead>
          <tr>
            <th className={cn(TH, "w-9 text-center")}>#</th>
            <th className={TH}>{say("Player", "खिलाड़ी")}</th>
            <th className={cn(TH, "w-[22%]")}>{say("Village", "गाँव")}</th>
            <th className={cn(TH, "w-14 text-center")}>{say("Shirt", "जर्सी")}</th>
            <th className={cn(TH, "w-12 text-center")}>{keeper ? "C / K" : "C"}</th>
            {MATCHES.map((n) => (
              <th key={n} className={cn(TH, "w-11 text-center")}>
                {say("Match", "मैच")} {n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: lines }, (_, i) => {
            const p = players[i];
            return (
              <tr key={i} className="break-inside-avoid">
                <td className={cn(TD, "h-8 text-center font-bold tabular-nums")}>{i + 1}</td>
                <td className={TD}>
                  {p && <span className="font-bold">{say(p.name, p.name_hi)}</span>}
                  {p?.person_number && <span className="whitespace-nowrap font-mono text-[10px]"> {p.person_number}</span>}
                </td>
                <td className={TD}>{p && say(p.village, p.village_hi)}</td>
                <td className={TD} />
                <td className={cn(TD, "text-center font-bold")}>{p?.is_captain || (!team && i === 0) ? "C" : ""}</td>
                {MATCHES.map((n) => (
                  <td key={n} className={TD} />
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <Signatures
        lang={lang}
        who={[
          ["Captain", "कप्तान"],
          ["Received by", "किसने लिया"],
          ["Date and time", "तारीख और समय"],
        ]}
      />
    </PaperPage>
  );
}
