/** Spec 032 (FR-030): each day on its own page, by ground and time. */
import type { PaperworkPackResponse } from "@moc-community/api-client";

import { scheduleDays } from "@/lib/events/paper-kit";

import { PaperHeader, PaperPage, TD, TH, type PaperCommon } from "./paper-frame";
import { formatPaperworkDate, paperworkText, pl } from "./paperwork-types";

type Row = PaperworkPackResponse["schedule"][number];

function clock(iso: string | null): string {
  if (!iso) return "";
  return new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }).format(new Date(iso));
}

export function ScheduleSheet({ rows, blankCount = 0, ...c }: PaperCommon & { rows: Row[]; blankCount?: number }) {
  const { lang } = c;
  const title = pl(lang, "Day schedule", "दिन का कार्यक्रम");
  const heads = (
    <thead>
      <tr>
        <th className={`${TH} w-24`}>{pl(lang, "Time", "समय")}</th>
        <th className={`${TH} w-10`}>{pl(lang, "Match", "मैच")}</th>
        <th className={TH}>{pl(lang, "Game", "खेल")}</th>
        <th className={TH}>{pl(lang, "Who plays", "कौन खेलेगा")}</th>
        <th className={`${TH} w-28`}>{pl(lang, "Change / result", "बदलाव / परिणाम")}</th>
      </tr>
    </thead>
  );
  const line = (r: Row, key: number) => {
    const sides = [paperworkText(lang, r.side_a, r.side_a_hi), paperworkText(lang, r.side_b, r.side_b_hi)];
    const game = [
      paperworkText(lang, r.module_name, r.module_name_hi),
      paperworkText(lang, r.group_name, r.group_name_hi),
      paperworkText(lang, r.round_label, r.round_label_hi),
    ].filter(Boolean);
    return (
      <tr key={key} className="break-inside-avoid">
        <td className={`${TD} h-8 font-bold tabular-nums`}>
          {clock(r.starts_at)}
          {r.ends_at ? `–${clock(r.ends_at)}` : ""}
        </td>
        <td className={`${TD} text-center`}>{r.match_number ?? ""}</td>
        <td className={TD}>{game.join(" · ") || paperworkText(lang, r.title, r.title_hi)}</td>
        <td className={TD}>
          {r.kind === "MATCH" ? sides.map((s) => s || "________").join(" v ") : game.length > 0 ? paperworkText(lang, r.title, r.title_hi) : ""}
        </td>
        <td className={TD} />
      </tr>
    );
  };
  return (
    <>
      {scheduleDays(rows).map(({ day, places }) => (
        <PaperPage lang={lang} key={day}>
          <PaperHeader {...c} title={title} sub={day ? undefined : pl(lang, "Time not decided yet", "समय अभी तय नहीं")} />
          {day && <h2 className="text-lg font-extrabold">{formatPaperworkDate(lang, day)}</h2>}
          {places.map(({ place, rows: list }) => (
            <div key={place} className="space-y-1">
              <h3 className="break-after-avoid text-sm font-bold">
                {place ? paperworkText(lang, place, list[0]?.place_hi) : pl(lang, "Ground not decided yet", "मैदान अभी तय नहीं")}
              </h3>
              <table className="w-full border-collapse">
                {heads}
                <tbody>{list.map(line)}</tbody>
              </table>
            </div>
          ))}
        </PaperPage>
      ))}
      {Array.from({ length: rows.length === 0 ? Math.max(1, blankCount) : blankCount }, (_, i) => (
        <PaperPage lang={lang} key={`blank-${i}`}>
          <PaperHeader {...c} title={title} sub={`${pl(lang, "Date", "तारीख")} ________ · ${pl(lang, "Ground", "मैदान")} ____________`} />
          <table className="w-full border-collapse">
            {heads}
            <tbody>
              {Array.from({ length: 22 }, (_, n) => (
                <tr key={n}>
                  {Array.from({ length: 5 }, (_, j) => (
                    <td key={j} className={`${TD} h-9`} />
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </PaperPage>
      ))}
    </>
  );
}
