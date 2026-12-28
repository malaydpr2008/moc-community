/** Spec 032 (FR-030): each day on its own page, by ground and time. */
import { scheduleDays } from "@/lib/events/paper-kit";
import { inLang } from "@/lib/events/document-lang";
import { paperClock, paperLongDay, sideText, words, type PaperScheduleRow } from "@/lib/events/paper-words";
import { cn } from "@/lib/utils";

import { HeadCode } from "./code-sheets";
import { EmptyRows, PaperHead, PaperPage, TABLE, TD, TH, type PaperCommon } from "./paper-frame";

/** Both sides of a line of the schedule in the shape that the other papers have. */
const sidesOf = (r: PaperScheduleRow) => ({
  stage: r.stage,
  side_a_name: r.side_a,
  side_a_name_hi: r.side_a_hi,
  side_a_from: r.side_a_from,
  side_b_name: r.side_b,
  side_b_name_hi: r.side_b_hi,
  side_b_from: r.side_b_from,
});

/** `day`: `YYYY-MM-DD` for one day, "open" for what has no time yet, empty for all. */
export function ScheduleSheet({ rows, day = "", ...c }: PaperCommon & { rows: readonly PaperScheduleRow[]; day?: string }) {
  const { lang } = c;
  const say = words(lang);
  const title = say("Schedule", "कार्यक्रम");
  const heads = (place?: string, date = "") => (
    <thead>
      {place && (
        <tr>
          <th colSpan={5} className="pb-1 text-left">
            <span className="flex items-baseline justify-between gap-3">
              <span className="text-base font-extrabold">{place}</span>
              <span className="shrink-0 text-[11px] font-semibold text-stone-600">{date}</span>
            </span>
          </th>
        </tr>
      )}
      <tr>
        <th className={cn(TH, "w-[17%]")}>{say("Time", "समय")}</th>
        <th className={cn(TH, "w-11 text-center")}>{say("Match", "मैच")}</th>
        <th className={cn(TH, "w-[27%]")}>{say("Game", "खेल")}</th>
        <th className={TH}>{say("Who plays", "कौन खेलेगा")}</th>
        <th className={cn(TH, "w-[16%]")}>{say("Change or result", "बदलाव या परिणाम")}</th>
      </tr>
    </thead>
  );
  const days = scheduleDays(rows).filter((d) => !day || (d.day || "open") === day);
  if (days.length === 0) {
    return (
      <PaperPage lang={lang}>
        <PaperHead {...c} title={title} sub={`${say("Date", "तारीख")} __________ · ${say("Place", "जगह")} ______________`} />
        <table className={TABLE}>
          {heads()}
          <tbody>
            <EmptyRows rows={22} cells={5} />
          </tbody>
        </table>
      </PaperPage>
    );
  }
  const dated = days.map((d) => ({ ...d, date: d.day ? paperLongDay(lang, d.day) : say("Time not decided yet", "समय अभी तय नहीं") }));
  return dated.map((d) => (
    <PaperPage lang={lang} key={d.day}>
      <PaperHead {...c} title={title} sub={d.date}>
        <HeadCode {...c} code={{ kind: "event", name: { name: c.event.title, name_hi: c.event.title_hi } }} />
      </PaperHead>
      {d.places.map(({ place, rows: list }) => (
        // Place and day stand in the head of the table, so that they come again on the next page.
        <table key={place} className={TABLE}>
          {heads(place ? inLang(lang, place, list[0]?.place_hi) : say("Place not decided yet", "जगह अभी तय नहीं"), d.date)}
          <tbody>
            {list.map((r, i) => {
              const game = [say(r.module_name, r.module_name_hi), say(r.group_name, r.group_name_hi)].filter(Boolean).join(" · ");
              const sides = (["a", "b"] as const).map((side) => sideText(lang, sidesOf(r), side));
              return (
                <tr key={i} className="break-inside-avoid">
                  <td className={cn(TD, "h-9 font-bold tabular-nums")}>
                    <span className="whitespace-nowrap">{paperClock(lang, r.starts_at)}</span>
                    {r.ends_at && <span className="block whitespace-nowrap font-normal">– {paperClock(lang, r.ends_at)}</span>}
                  </td>
                  <td className={cn(TD, "text-center tabular-nums")}>{r.match_number ?? ""}</td>
                  <td className={cn(TD, "text-xs")}>
                    <span className="font-bold">{game || say(r.title, r.title_hi)}</span>
                    {r.round_label && <span className="block">{say(r.round_label, r.round_label_hi)}</span>}
                  </td>
                  <td className={TD}>
                    {r.kind === "MATCH"
                      ? sides.map((who, n) => (
                          <span key={n} className={cn("block leading-tight", who.known ? "font-semibold" : "text-xs text-stone-600")}>
                            {who.text || "________________"}
                          </span>
                        ))
                      : game && say(r.title, r.title_hi)}
                  </td>
                  <td className={TD} />
                </tr>
              );
            })}
          </tbody>
        </table>
      ))}
    </PaperPage>
  ));
}
