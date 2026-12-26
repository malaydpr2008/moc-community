"use client";

import { useTranslations } from "next-intl";

import { EXTRAS, dismissal, economy, strikeRate, type ExtraKey, type Innings } from "@/lib/innings";

/** The scorecard of one innings: who batted, the extras, and who bowled. */
export function InningsCard({ inn, side, nameOf }: { inn: Innings; side: string; nameOf: (id: string) => string }) {
  const t = useTranslations("scorecard");
  const tp = useTranslations("scorecardPublic");
  const batted = inn.batting.filter((b) => b.how_out !== "did_not_bat" || b.balls > 0 || b.runs > 0);
  const dnb = inn.batting.filter((b) => !batted.includes(b));
  const extras = EXTRAS.reduce((s, k) => s + inn.extras[k], 0);
  const short: Record<ExtraKey, string> = { byes: "b", leg_byes: "lb", wides: "w", no_balls: "nb", penalties: "p" };
  return (
    <section className="space-y-3 border-t border-border pt-4">
      <h2 className="flex items-baseline justify-between gap-2 font-heading text-lg font-bold">
        <span>{t("inningsOf", { side })}</span>
        <span className="tabular-nums">
          {inn.runs}/{inn.wickets} <span className="text-base font-normal">({tp("oversN", { overs: inn.overs })})</span>
        </span>
      </h2>

      {batted.length > 0 && (
        <ol className="divide-y divide-border/70">
          {batted.map((b) => {
            const how = dismissal(b, nameOf);
            return (
              <li key={b.member_id} className="flex items-start justify-between gap-3 py-2">
                <div className="min-w-0">
                  <p className="text-base font-semibold">{nameOf(b.member_id)}</p>
                  <p className="text-base text-muted-foreground">{tp(`out.${how.key}`, how.values)}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="text-base font-bold tabular-nums">
                    {b.runs} <span className="text-base font-normal">({b.balls})</span>
                  </p>
                  <p className="text-base text-muted-foreground tabular-nums">
                    {tp("batFacts", { fours: b.fours, sixes: b.sixes, sr: strikeRate(b.runs, b.balls) })}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
      {(extras > 0 || batted.length > 0) && (
        <p className="text-base">
          <span className="font-semibold">{t("extras")}</span> {extras}{" "}
          <span className="text-muted-foreground">
            ({EXTRAS.map((k) => `${short[k]} ${inn.extras[k]}`).join(", ")})
          </span>
        </p>
      )}
      {dnb.length > 0 && (
        <p className="text-base">
          <span className="font-semibold">{tp("didNotBat")}</span> {dnb.map((b) => nameOf(b.member_id)).join(", ")}
        </p>
      )}
      {inn.fall_of_wickets.length > 0 && (
        <p className="text-base">
          <span className="font-semibold">{tp("fall")}</span>{" "}
          {inn.fall_of_wickets
            .map((f, i) => `${f.score}-${i + 1}${f.batter_id ? ` (${nameOf(f.batter_id)}, ${f.over})` : ` (${f.over})`}`)
            .join(", ")}
        </p>
      )}

      {inn.bowling.length > 0 && (
        <div className="space-y-1 border-t border-border pt-3">
          <h3 className="text-base font-bold">{t("bowling")}</h3>
          <ol className="divide-y divide-border/70">
            {inn.bowling.map((b) => (
              <li key={b.member_id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 text-base font-semibold">{nameOf(b.member_id)}</span>
                <span className="shrink-0 text-right">
                  <span className="block text-base font-bold tabular-nums">
                    {b.wickets}/{b.runs}
                  </span>
                  <span className="block text-base text-muted-foreground tabular-nums">
                    {tp("bowlFacts", { overs: b.overs, maidens: b.maidens, econ: economy(b.runs, b.overs) })}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {inn.batting.length === 0 && inn.bowling.length === 0 && (
        <p className="text-base text-muted-foreground">{tp("totalsOnly")}</p>
      )}
    </section>
  );
}
