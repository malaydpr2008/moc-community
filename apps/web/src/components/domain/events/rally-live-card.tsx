import type { MatchLive } from "@moc-community/api-client";
import { useTranslations } from "next-intl";

/** Spec 032 (FR-036): the score of a match scored point by point, on the public match page. */
export function RallyLiveCard({
  rally,
  sideLabel,
}: {
  rally: NonNullable<MatchLive["rally"]>;
  sideLabel: { A: string; B: string };
}) {
  const t = useTranslations("rally");
  const done = rally.sets.slice(0, rally.sets_won_a + rally.sets_won_b);
  const lead = rally.match_point || rally.set_point;
  return (
    <div className="space-y-3">
      <p className="flex flex-wrap items-center justify-between gap-2 text-base font-semibold">
        <span>{t("setOf", { n: rally.set, total: rally.best_of })}</span>
        <span>{t("setsWon", { a: rally.sets_won_a, b: rally.sets_won_b })}</span>
      </p>
      <ul className="space-y-2">
        {(["A", "B"] as const).map((s) => (
          <li key={s} className="flex items-center justify-between gap-3">
            <span className="min-w-0 text-lg font-bold">
              {sideLabel[s]}
              {rally.serving === s && <span className="block text-base font-semibold text-red-700 dark:text-red-300">{t("serving")}</span>}
            </span>
            <span className="font-heading text-5xl font-extrabold tabular-nums">{s === "A" ? rally.a : rally.b}</span>
          </li>
        ))}
      </ul>
      {(lead === "A" || lead === "B") && (
        <p className="text-base font-bold text-red-700 dark:text-red-300">
          {t(rally.match_point ? "matchPoint" : "setPoint", { side: sideLabel[lead] })}
        </p>
      )}
      {done.length > 0 && (
        <p className="text-base tabular-nums text-muted-foreground">
          {done.map((s, i) => `${t("setN", { n: i + 1 })}: ${s.a}–${s.b}`).join(" · ")}
        </p>
      )}
    </div>
  );
}
