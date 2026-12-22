"use client";

import type { InningsFigures } from "@moc-community/api-client";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { fetchMemberInningsFigures } from "@/lib/events/api";

/** Spec 018 Part D: a member's figures from full scorecards; nothing shows when there are none. */
export function InningsFiguresCard({ memberId }: { memberId: string }) {
  const t = useTranslations("inningsStats");
  const [f, setF] = useState<InningsFigures | null>(null);

  useEffect(() => {
    if (!memberId) return;
    void fetchMemberInningsFigures(memberId).then((res) => setF(res.ok ? res.data : null));
  }, [memberId]);

  if (!f) return null;
  const dash = (v: number | null | undefined, digits = 2) => (v === null || v === undefined ? "–" : v.toFixed(digits));
  const groups: { title: string; items: [string, string | number][] }[] = [
    {
      title: t("batting"),
      items: [
        [t("fig.matches"), f.matches],
        [t("fig.innings"), f.innings],
        [t("fig.runs"), f.runs],
        [t("fig.highest"), f.highest || "–"],
        [t("fig.average"), dash(f.average)],
        [t("fig.strike_rate"), dash(f.strike_rate, 1)],
        [t("fig.fifties"), f.fifties],
        [t("fig.hundreds"), f.hundreds],
        [t("fig.fours"), f.fours],
        [t("fig.sixes"), f.sixes],
      ],
    },
    {
      title: t("bowling"),
      items: [
        [t("fig.overs"), f.overs],
        [t("fig.wickets"), f.wickets],
        [t("fig.best_bowling"), f.best_bowling || "–"],
        [t("fig.economy"), dash(f.economy)],
        [t("fig.bowling_average"), dash(f.bowling_average)],
        [t("fig.maidens"), f.maidens],
      ],
    },
    {
      title: t("fielding"),
      items: [
        [t("fig.catches"), f.catches],
        [t("fig.stumpings"), f.stumpings],
        [t("fig.run_outs"), f.run_outs],
      ],
    },
  ];
  return (
    <section className="space-y-3" id="innings-figures">
      <h2 className="font-heading text-base font-bold">{t("figuresTitle")}</h2>
      {groups.map((g) => (
        <div key={g.title} className="space-y-1">
          <h3 className="text-base font-semibold text-muted-foreground">{g.title}</h3>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {g.items.map(([label, value]) => (
              <div key={label} className="rounded-lg bg-muted/50 px-3 py-2">
                <dt className="text-base text-muted-foreground">{label}</dt>
                <dd className="text-lg font-bold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      ))}
    </section>
  );
}
