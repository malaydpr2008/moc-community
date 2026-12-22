/**
 * Spec 032 (FR-030): one match of a game played in sets, point by point: running points, who
 * serves, sets and time-outs. Its size comes from the game's own settings.
 */
import { pointBoxes, setSheet } from "@/lib/events/paper-kit";

import { PaperHeader, PaperPage, Signatures, TD, TH, Tick, type PaperCommon } from "./paper-frame";
import { paperworkText, pl, type PaperworkCategory, type PaperworkMatch, type PaperworkModule } from "./paperwork-types";

const SIDES = ["A", "B"] as const;

export function SetPointsSheet({
  module,
  category,
  match,
  ...c
}: PaperCommon & { module: PaperworkModule; category?: PaperworkCategory; match?: PaperworkMatch }) {
  const { lang } = c;
  const sheet = setSheet(module.template_config, category?.playing);
  const unit = sheet.unit === "Set" ? pl(lang, "Set", "सेट") : sheet.unit;
  const names = {
    A: paperworkText(lang, match?.side_a_name, match?.side_a_name_hi),
    B: paperworkText(lang, match?.side_b_name, match?.side_b_name_hi),
  };
  const round = match && paperworkText(lang, match.round_label, match.round_label_hi);
  return (
    <PaperPage lang={lang}>
      <PaperHeader
        {...c}
        module={module}
        category={category}
        title={pl(lang, "Point-by-point sheet", "अंक-दर-अंक शीट")}
        sub={match ? [`${pl(lang, "Match", "मैच")} ${match.match_number}`, round].filter(Boolean).join(" · ") : undefined}
      />
      <div className="grid grid-cols-2 gap-2 text-sm">
        {SIDES.map((s) => (
          <div key={s} className="border border-stone-700 px-2 py-1">
            <span className="font-extrabold">{s}</span>: <span className="font-bold">{names[s] || "____________________"}</span>
          </div>
        ))}
      </div>
      <p className="text-[10px] leading-snug text-stone-700">
        {pl(
          lang,
          "Cross out the next number when a side wins a point. The side that wins the point serves next. When a side loses the serve, write its points under that server. A set is won with a lead of two points.",
          "जो टीम अंक जीते, उसका अगला अंक काटें। अंक जीतने वाली टीम अगली सर्विस करेगी। सर्विस जाने पर उस खिलाड़ी के नीचे टीम के अंक लिखें। सेट दो अंक की बढ़त से जीता जाता है।",
        )}
      </p>
      {sheet.sets.map((points, i) => {
        const { boxes, columns } = pointBoxes(points);
        return (
          <div key={i} className="break-inside-avoid border-2 border-stone-900">
            <div className="flex flex-wrap items-center justify-between gap-x-4 border-b border-stone-900 bg-stone-100 px-2 py-0.5 text-xs">
              <span className="font-extrabold">
                {unit} {i + 1} · {pl(lang, `to ${points}`, `${points} अंक तक`)}
              </span>
              <span className="flex gap-3">
                {pl(lang, "First serve", "पहली सर्विस")}: <Tick>A</Tick> <Tick>B</Tick>
              </span>
              <span>{pl(lang, "Start", "शुरू")} ____ {pl(lang, "End", "खत्म")} ____</span>
            </div>
            {SIDES.map((s) => (
              <div key={s} className="flex border-b border-stone-700 last:border-b-0">
                <div className="flex w-20 shrink-0 flex-col justify-between border-r border-stone-700 p-1 text-[10px]">
                  <span className="text-sm font-extrabold">{s}</span>
                  <span>{pl(lang, "Time-outs", "टाइम-आउट")}</span>
                  <span className="flex gap-1">
                    <span className="h-4 w-4 border border-stone-800" />
                    <span className="h-4 w-4 border border-stone-800" />
                  </span>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="grid" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
                    {Array.from({ length: boxes }, (_, n) => (
                      <span
                        key={n}
                        className={`border-b border-r border-stone-400 py-1 text-center text-[10px] tabular-nums ${n + 1 === points ? "bg-stone-200 font-extrabold" : ""}`}
                      >
                        {n + 1}
                      </span>
                    ))}
                  </div>
                  <div className="grid" style={{ gridTemplateColumns: `repeat(${sheet.players}, minmax(0, 1fr))` }}>
                    {Array.from({ length: sheet.players }, (_, n) => (
                      <span key={n} className="h-8 border-r border-stone-400 px-1 text-[9px] text-stone-600 last:border-r-0">
                        {pl(lang, "Serve", "सर्विस")} {n + 1}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="w-14 shrink-0 border-l border-stone-700 p-1 text-[10px]">{pl(lang, "Points", "अंक")}</div>
              </div>
            ))}
          </div>
        );
      })}
      <table className="w-full break-inside-avoid border-collapse">
        <thead>
          <tr>
            <th className={TH}>{pl(lang, "Result", "परिणाम")}</th>
            {sheet.sets.map((_, i) => (
              <th key={i} className={TH}>
                {unit} {i + 1}
              </th>
            ))}
            <th className={TH}>{pl(lang, "Won", "जीते")}</th>
          </tr>
        </thead>
        <tbody>
          {SIDES.map((s) => (
            <tr key={s}>
              <td className={`${TD} w-2/5 font-bold`}>
                {s} {names[s]}
              </td>
              {sheet.sets.map((_, i) => (
                <td key={i} className={TD} />
              ))}
              <td className={TD} />
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex gap-6 text-sm font-bold">
        {pl(lang, "Winner", "विजेता")}: <Tick>A</Tick> <Tick>B</Tick>
      </div>
      <Signatures lang={lang} who={[["Scorer", "स्कोरर"], ["Referee", "रेफ़री"], ["Both captains", "दोनों कप्तान"]]} />
    </PaperPage>
  );
}
